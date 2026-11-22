"""Tests for repair events driving the existing pump override lifecycle."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.adapters.water.pump_overrides import (
    PumpOverrideRegistry,
    PumpOverrideSource,
)
from inframesh.coupling.contracts import CouplingPortPair, PumpRating
from inframesh.coupling.pump_power import PumpPowerCoupling
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import CUBIC_METER_PER_HOUR, KILOWATT
from inframesh.scenarios.scenario import EventType, Scenario, ScenarioEvent
from inframesh.scenarios.scheduling import schedule_scenario_events
from inframesh.simulation.coordinator import CoordinatorConfig, SimulationCoordinator
from inframesh.simulation.event import EventStatus
from inframesh.simulation.event import EventType as SimEventType

PUMP_ONE = "pump:1"
PUMP_TWO = "pump:2"


class PowerAdapter(BaseAdapter):
    """Power adapter with an unavailable supplier port."""

    def __init__(self) -> None:
        super().__init__()
        self.status = AdapterStatus.VALIDATED
        self._last_result = AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[
                Asset(
                    asset_id=AssetId("asset:grid"),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.BUS,
                    label="grid",
                )
            ],
            ports=[
                ServicePort(
                    port_id=PortId("port:grid"),
                    asset_id=AssetId("asset:grid"),
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=KILOWATT,
                    availability=0.0,
                )
            ],
        )

    @property
    def solver_name(self) -> str:
        return "unavailable-power-solver"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return self._last_result

    def last_result(self) -> AdapterResult:
        return self._last_result


class PumpAdapter(BaseAdapter):
    """Synthetic water adapter that reuses PumpOverrideRegistry directly."""

    def __init__(self) -> None:
        super().__init__()
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self.overrides = PumpOverrideRegistry()
        self.snapshots: list[
            tuple[float, tuple[tuple[str, bool, str], ...]]
        ] = []
        assets = [
            Asset(
                asset_id=AssetId(f"asset:{name}"),
                domain=AssetDomain.WATER,
                asset_type=AssetType.PUMP,
                label=name,
            )
            for name in (PUMP_ONE, PUMP_TWO)
        ]
        ports = [
            ServicePort(
                port_id=PortId(f"port:{name}"),
                asset_id=AssetId(f"asset:{name}"),
                direction=PortDirection.PROVIDES,
                service_type="water_flow",
                unit=CUBIC_METER_PER_HOUR,
            )
            for name in (PUMP_ONE, PUMP_TWO)
        ]
        self._last_result = AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=assets,
            ports=ports,
        )

    @property
    def solver_name(self) -> str:
        return "pump-override-solver"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.WATER

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return self._last_result

    def handle_event(self, event: Any) -> None:
        event_type = getattr(getattr(event, "event_type", None), "value", None)
        if event_type not in ("water_disruption", "repair_complete"):
            return
        parameters = getattr(event, "parameters", None) or {}
        link_name = parameters.get("element_key")
        if link_name not in (PUMP_ONE, PUMP_TWO):
            raise ValueError(f"unknown pump link: {link_name!r}")
        event_time = float(getattr(event, "simulation_time", 0.0))
        if event_type == "water_disruption":
            self.overrides.set_disruption(
                link_name, event_time, event_id=event.event_id
            )
        else:
            self.overrides.set_repair(
                link_name,
                event_time,
                macro_step_seconds=300,
                event_id=event.event_id,
            )
        self._sync_ports()

    def step(
        self,
        simulation_time: float,
        timestep: int,
        conditions: Optional[dict[Any, Any]] = None,
    ) -> AdapterResult:
        super().step(simulation_time, timestep, conditions=conditions)
        self._consumed_condition_keys = set((conditions or {}).keys())
        self._sync_ports(conditions or {})
        states = []
        for name in (PUMP_ONE, PUMP_TWO):
            decision = (conditions or {}).get(AssetId(f"asset:{name}"))
            coupling_enabled = (
                bool(getattr(decision, "enabled", False))
                if decision is not None
                else False
            )
            state = self.overrides.effective_state(
                name,
                simulation_time,
                coupling_enabled=coupling_enabled,
                configured_enabled=True,
            )
            states.append((name, state.enabled, state.source.value))
        self.snapshots.append((simulation_time, tuple(states)))
        return self._last_result

    def _sync_ports(
        self, conditions: Optional[dict[Any, Any]] = None
    ) -> None:
        current_time = float(getattr(self, "simulation_time", 0.0))
        ports = []
        for port in self._last_result.ports:
            name = str(port.port_id.value).removeprefix("port:")
            decision = (conditions or {}).get(
                AssetId(f"asset:{name}")
            )
            coupling_enabled = (
                bool(getattr(decision, "enabled", False))
                if decision is not None
                else False
            )
            state = self.overrides.effective_state(
                name,
                current_time,
                coupling_enabled=coupling_enabled,
                configured_enabled=True,
            )
            ports.append(replace(port, availability=1.0 if state.enabled else 0.0))
        self._last_result = replace(self._last_result, ports=ports)

    def last_result(self) -> AdapterResult:
        return self._last_result


def _scenario(*, broken_repair: bool = False) -> Scenario:
    events = [
        ScenarioEvent(
            event_id="event:disrupt-one",
            simulation_time=0.0,
            event_type=EventType.WATER_DISRUPTION,
            target_asset_id=f"asset:{PUMP_ONE}",
            parameters={"element_type": "pump", "element_key": PUMP_ONE},
        ),
        ScenarioEvent(
            event_id="event:disrupt-two",
            simulation_time=0.0,
            event_type=EventType.WATER_DISRUPTION,
            target_asset_id=f"asset:{PUMP_TWO}",
            parameters={"element_type": "pump", "element_key": PUMP_TWO},
        ),
        ScenarioEvent(
            event_id="event:repair-one",
            simulation_time=300.0,
            event_type=EventType.REPAIR_COMPLETE,
            target_asset_id=f"asset:{PUMP_ONE}",
            parameters={"element_type": "pump", "element_key": PUMP_ONE},
        ),
    ]
    if broken_repair:
        events.append(
            ScenarioEvent(
                event_id="event:repair-missing",
                simulation_time=600.0,
                event_type=EventType.REPAIR_COMPLETE,
                target_asset_id="asset:pump-missing",
                parameters={"element_type": "pump", "element_key": "pump:missing"},
            )
        )
    return Scenario(
        scenario_id="scenario:pump-repair",
        version="1.0",
        title="Pump repair lifecycle",
        description="Repairs release only their own disruption override",
        horizon_seconds=900.0,
        macro_step_seconds=300.0,
        events=events,
    )


def _build(
    *, broken_repair: bool = False
) -> tuple[
    SimulationCoordinator, PowerAdapter, PumpAdapter, PumpPowerCoupling
]:
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=900, macro_step_seconds=300, seed=23)
    )
    power = PowerAdapter()
    water = PumpAdapter()
    coupling = PumpPowerCoupling(
        coupling_id="coupling:grid-pump-one",
        ports=CouplingPortPair(
            supplier_asset_id=AssetId("asset:grid"),
            supplier_port_id=PortId("port:grid"),
            consumer_asset_id=AssetId(f"asset:{PUMP_ONE}"),
            consumer_port_id=PortId(f"port:{PUMP_ONE}"),
        ),
        rating=PumpRating(
            pump_asset_id=AssetId(f"asset:{PUMP_ONE}"),
            rated_hydraulic_kw=10.0,
            design_flow_m3s=0.01,
            design_head_m=10.0,
            pump_efficiency=1.0,
            motor_efficiency=1.0,
            power_factor=1.0,
        ),
        provenance=Provenance.DERIVED,
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)
    schedule_scenario_events(_scenario(broken_repair=broken_repair), coordinator)
    return coordinator, power, water, coupling


def test_repair_releases_only_its_own_disruption_override() -> None:
    coordinator, _, water, _ = _build()

    manifest = coordinator.run()

    assert manifest.status == "completed"
    assert water.snapshots == [
        (
            0.0,
            (
                (PUMP_ONE, False, PumpOverrideSource.DISRUPTION.value),
                (PUMP_TWO, False, PumpOverrideSource.DISRUPTION.value),
            ),
        ),
        (
            300.0,
            (
                (PUMP_ONE, True, PumpOverrideSource.REPAIR.value),
                (PUMP_TWO, False, PumpOverrideSource.DISRUPTION.value),
            ),
        ),
        (
            600.0,
            (
                (PUMP_ONE, False, PumpOverrideSource.COUPLING.value),
                (PUMP_TWO, False, PumpOverrideSource.DISRUPTION.value),
            ),
        ),
    ]
    assert all(
        not decision.enabled and decision.reason == "insufficient_capacity"
        for decision in coordinator.coupling_evaluations
    )
    repair = next(
        record
        for record in coordinator.event_records
        if record["event_id"] == "event:repair-one"
    )
    assert repair["status"] == EventStatus.APPLIED.value
    assert repair["executed_time"] == 300.0


def test_failed_repair_is_observable_and_does_not_abort_run() -> None:
    coordinator, _, water, _ = _build(broken_repair=True)

    manifest = coordinator.run()

    assert manifest.status == "completed"
    failed = next(
        record
        for record in coordinator.event_records
        if record["event_id"] == "event:repair-missing"
    )
    assert failed["status"] == EventStatus.FAILED.value
    assert failed["failure"]["error_class"] == "RuntimeError"
    assert "unknown pump link" in failed["failure"]["message"]
    assert len(water.snapshots) == 3


def test_duplicate_repair_event_ids_are_rejected() -> None:
    coordinator, _, _, _ = _build()

    with pytest.raises(ValueError, match="already scheduled"):
        coordinator.schedule_event(
            simulation_time=300.0,
            event_type=SimEventType.REPAIR_COMPLETE,
            event_id="event:repair-one",
            target_adapter="water",
        )
