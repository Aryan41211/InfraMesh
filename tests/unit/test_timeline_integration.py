"""End-to-end timeline tests for disruption, delay, repair and recovery."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOWATT
from inframesh.scenarios.scenario import EventType, Scenario, ScenarioEvent
from inframesh.scenarios.scheduling import schedule_scenario_events
from inframesh.simulation.coordinator import CoordinatorConfig, SimulationCoordinator
from inframesh.simulation.event import EventStatus


class AvailabilityAdapter(BaseAdapter):
    """Adapter whose reported port availability changes through events."""

    def __init__(
        self,
        name: str,
        asset_id: str,
        port_id: str,
        direction: PortDirection,
    ) -> None:
        super().__init__()
        self.name = name
        self.asset_id = AssetId(asset_id)
        self.port_id = PortId(port_id)
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self.steps: list[float] = []
        self.events: list[tuple[str, float, str]] = []
        self._last_result = AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[
                Asset(
                    asset_id=self.asset_id,
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.LINE,
                    label=name,
                )
            ],
            ports=[
                ServicePort(
                    port_id=self.port_id,
                    asset_id=self.asset_id,
                    direction=direction,
                    service_type="power",
                    unit=KILOWATT,
                    availability=1.0,
                )
            ],
        )

    @property
    def solver_name(self) -> str:
        return f"{self.name}-solver"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return self._last_result

    def step(
        self,
        simulation_time: float,
        timestep: int,
        conditions: Optional[dict[Any, Any]] = None,
    ) -> AdapterResult:
        self.steps.append(simulation_time)
        return self._last_result

    def handle_event(self, event: Any) -> None:
        self.events.append(
            (event.event_id, event.simulation_time, event.event_type.value)
        )
        event_type = getattr(event.event_type, "value", event.event_type)
        if event_type not in ("power_disruption", "water_disruption"):
            event_type = "repair_complete"
        availability = 0.0 if event_type in ("power_disruption", "water_disruption") else 1.0
        self._last_result = replace(
            self._last_result,
            ports=[
                replace(port, availability=availability)
                for port in self._last_result.ports
            ],
        )

    def last_result(self) -> AdapterResult:
        return self._last_result


def _scenario() -> Scenario:
    return Scenario(
        scenario_id="scenario:timeline",
        version="1.0",
        title="Disruption and repair timeline",
        description="Verify delay is applied once in each direction",
        horizon_seconds=1200.0,
        macro_step_seconds=300.0,
        events=[
            ScenarioEvent(
                event_id="event:disruption",
                simulation_time=300.0,
                event_type=EventType.POWER_DISRUPTION,
                target_asset_id="asset:supplier",
                parameters={"element_type": "line", "element_key": "0"},
            ),
            ScenarioEvent(
                event_id="event:repair",
                simulation_time=900.0,
                event_type=EventType.REPAIR_COMPLETE,
                target_asset_id="asset:supplier",
                parameters={"element_type": "line", "element_key": "0"},
            ),
        ],
    )


def _build() -> tuple[
    SimulationCoordinator, AvailabilityAdapter, PortId, PortId
]:
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=1200, macro_step_seconds=300, seed=19)
    )
    supplier = AvailabilityAdapter(
        "power", "asset:supplier", "port:supply", PortDirection.PROVIDES
    )
    # Only the supplier adapter is stepped. The consumer port lives in the
    # coordinator's dependency registry, so a synthetic adapter result cannot
    # overwrite propagated availability between macro boundaries.
    coordinator.register_adapter("power", supplier)
    coordinator.add_dependency(
        Dependency(
            dependency_id=DependencyId("dep:1"),
            supplier_asset_id=AssetId("asset:supplier"),
            consumer_asset_id=AssetId("asset:consumer"),
            supplier_port_id=PortId("port:supply"),
            consumer_port_id=PortId("port:demand"),
            service_type="power",
            unit=KILOWATT,
            response_function=DependencyResponse.PROPORTIONAL,
            delay_seconds=300.0,
            provenance=Provenance.ASSUMED,
        )
    )
    schedule_scenario_events(_scenario(), coordinator)
    return coordinator, supplier, supplier.port_id, PortId("port:demand")


def test_disruption_delay_repair_and_recovery_use_one_clock() -> None:
    coordinator, supplier, supply_port, demand_port = _build()

    manifest = coordinator.run()

    assert manifest.status == "completed"
    assert supplier.events == [
        ("event:disruption", 300.0, "power_disruption"),
        ("event:repair", 900.0, "repair_complete"),
    ]
    assert supplier.steps == [0.0, 300.0, 600.0, 900.0]

    evaluations = [
        (
            item.simulation_time,
            item.supplier_availability,
            item.consumer_availability_before,
            item.consumer_availability_after,
            item.triggered,
        )
        for item in coordinator.dependency_evaluations
    ]
    assert evaluations == [
        (0.0, 1.0, 1.0, 1.0, False),
        (300.0, 0.0, 1.0, 0.0, True),
        (600.0, 0.0, 0.0, 0.0, False),
        (900.0, 1.0, 0.0, 1.0, True),
        (1200.0, 1.0, 1.0, 1.0, False),
    ]
    assert coordinator.port_availability[supply_port] == 1.0
    assert coordinator.port_availability[demand_port] == 1.0
    assert coordinator._pending_changes == []

    records = {
        record["event_id"]: record
        for record in coordinator.event_records
        if record["event_id"].startswith("event:")
    }
    assert records["event:disruption"]["status"] == EventStatus.APPLIED.value
    assert records["event:disruption"]["executed_time"] == 300.0
    assert records["event:repair"]["status"] == EventStatus.APPLIED.value
    assert records["event:repair"]["executed_time"] == 900.0


def test_timeline_is_reproducible() -> None:
    first, *_ = _build()
    second, *_ = _build()

    first_manifest = first.run()
    second_manifest = second.run()

    assert first_manifest.manifest_hash() == second_manifest.manifest_hash()
