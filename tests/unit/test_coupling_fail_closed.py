"""Fail-closed coupling diagnostics for the simulation coordinator.

These tests lock the five distinct coupling outcomes: not configured,
explicitly disabled, supplier missing, port unavailable and successfully
applied. In particular, a supplier port that no adapter reported must
never be treated as a healthy availability of 1.0.
"""

from __future__ import annotations

from typing import Any, Optional

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating
from inframesh.domain.asset import Asset, AssetDomain, AssetStatus, AssetType
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId, PortId
from inframesh.domain.port import (
    ConditionApplicationResult,
    ConditionLifecycleState,
    PortDirection,
    ServicePort,
)
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOWATT
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)


class _MockAdapter:
    """Minimal stepping adapter with explicit condition outcomes."""

    def __init__(
        self,
        name: str,
        ports: list[ServicePort],
        *,
        assets: Optional[list[Asset]] = None,
        consumed: Optional[set[Any]] = None,
        results: Optional[list[Any]] = None,
    ) -> None:
        self.name = name
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self._ports = ports
        self._assets = assets or []
        self._consumed = consumed or set()
        self._results = results or []
        self.called = 0
        self.received_conditions: Optional[dict[Any, Any]] = None

    def is_ready(self) -> bool:
        return True

    def last_result(self) -> AdapterResult:
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=self._assets,
            ports=self._ports,
        )

    def step(self, simulation_time, macro_step_seconds, conditions=None):
        self.called += 1
        self.received_conditions = conditions

    @property
    def consumed_condition_keys(self) -> set[Any]:
        return set(self._consumed)

    @property
    def applied_condition_results(self) -> list[Any]:
        return list(self._results)

    @property
    def solver_name(self) -> str:
        return "mock"

    def service_availability(self) -> float:
        return 1.0


def _port(
    asset_id: AssetId,
    name: str,
    direction: PortDirection,
    availability: float = 1.0,
) -> ServicePort:
    return ServicePort(
        port_id=PortId.generate(asset_id, name),
        asset_id=asset_id,
        direction=direction,
        service_type="power",
        unit=KILOWATT,
        availability=availability,
        provenance=Provenance.BENCHMARK,
    )


def _dependency(
    supplier_asset: AssetId,
    consumer_asset: AssetId,
    supplier_port: PortId,
    consumer_port: PortId,
    *,
    enabled: bool = True,
) -> Dependency:
    return Dependency(
        dependency_id=DependencyId("dep:test"),
        supplier_asset_id=supplier_asset,
        consumer_asset_id=consumer_asset,
        supplier_port_id=supplier_port,
        consumer_port_id=consumer_port,
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
        enabled=enabled,
    )


def _coupling_fixture(supplier_availability: float = 1.0):
    supplier_asset = AssetId.from_source("pandapower:bus", "bus_10")
    pump_asset = AssetId.from_source("wntr:pump", "335")
    supplier_port = _port(
        supplier_asset,
        "power_available",
        PortDirection.PROVIDES,
        supplier_availability,
    )
    pump_port = _port(
        pump_asset, "water_flow", PortDirection.PROVIDES
    )
    rating = PumpRating(
        pump_asset_id=pump_asset,
        rated_hydraulic_kw=329.13,
        design_flow_m3s=0.8832627496,
        design_head_m=26.2128,
        pump_efficiency=0.75,
        motor_efficiency=0.92,
        power_factor=0.95,
        provenance=Provenance.DERIVED,
    )
    ports = CouplingPortPair(
        supplier_asset_id=supplier_asset,
        supplier_port_id=supplier_port.port_id,
        consumer_asset_id=pump_asset,
        consumer_port_id=pump_port.port_id,
    )
    coupling = PumpPowerCoupling("coupling:pump_335", ports, rating)
    power = _MockAdapter("power", [supplier_port], assets=[_asset(supplier_asset)])
    water = _MockAdapter("water", [pump_port], assets=[_asset(pump_asset)])
    return coupling, power, water, supplier_port, pump_asset


def _asset(asset_id: AssetId, asset_type: AssetType = AssetType.BUS) -> Asset:
    return Asset(
        asset_id=asset_id,
        domain=AssetDomain.POWER,
        asset_type=asset_type,
        label=asset_id.value,
        status=AssetStatus.ACTIVE,
        provenance=Provenance.BENCHMARK,
    )


def _coordinator(*, enable_dependencies: bool = True) -> SimulationCoordinator:
    return SimulationCoordinator(
        CoordinatorConfig(
            horizon_seconds=600,
            macro_step_seconds=300,
            enable_dependencies=enable_dependencies,
        )
    )


def _records(manifest) -> list[dict[str, Any]]:
    return list(manifest.condition_summary["coupling_status_records"])


def _states(manifest, kind: str) -> list[str]:
    return [
        record["status"]
        for record in _records(manifest)
        if record["kind"] == kind
    ]


# ---------------------------------------------------------------------------
# Not configured / explicitly disabled
# ---------------------------------------------------------------------------


def test_no_dependencies_or_couplings_is_reported_not_configured():
    coordinator = _coordinator()

    manifest = coordinator.run(scenario_hash="not-configured")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert manifest.condition_summary["not_configured"] == 2
    assert set(_states(manifest, "dependency_layer")) == {"not_configured"}
    assert set(_states(manifest, "coupling_layer")) == {"not_configured"}


def test_explicitly_disabled_dependency_layer_is_distinct_from_unconfigured():
    supplier = AssetId("asset:supplier")
    consumer = AssetId("asset:consumer")
    supplier_port = _port(supplier, "supply", PortDirection.PROVIDES)
    consumer_port = _port(consumer, "demand", PortDirection.CONSUMES)
    coordinator = _coordinator(enable_dependencies=False)
    coordinator.register_adapter(
        "power", _MockAdapter("power", [supplier_port, consumer_port])
    )
    coordinator.add_dependency(
        _dependency(supplier, consumer, supplier_port.port_id, consumer_port.port_id)
    )

    manifest = coordinator.run(scenario_hash="disabled-layer")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert coordinator.dependency_evaluations == []
    assert _states(manifest, "dependency_layer") == ["explicitly_disabled"]
    assert "not_configured" not in _states(manifest, "dependency_layer")
    assert manifest.condition_summary["explicitly_disabled"] == 1


def test_explicitly_disabled_dependency_edge_is_skipped_and_recorded():
    supplier = AssetId("asset:supplier")
    consumer = AssetId("asset:consumer")
    supplier_port = _port(supplier, "supply", PortDirection.PROVIDES)
    consumer_port = _port(consumer, "demand", PortDirection.CONSUMES)
    coordinator = _coordinator()
    coordinator.register_adapter(
        "power", _MockAdapter("power", [supplier_port, consumer_port])
    )
    coordinator.add_dependency(
        _dependency(
            supplier,
            consumer,
            supplier_port.port_id,
            consumer_port.port_id,
            enabled=False,
        )
    )

    manifest = coordinator.run(scenario_hash="disabled-edge")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert coordinator.dependency_evaluations == []
    assert _states(manifest, "dependency") == ["explicitly_disabled"]


# ---------------------------------------------------------------------------
# Supplier missing / port unavailable
# ---------------------------------------------------------------------------


def test_missing_dependency_supplier_port_fails_closed():
    supplier = AssetId("asset:supplier")
    consumer = AssetId("asset:consumer")
    consumer_port = _port(consumer, "demand", PortDirection.CONSUMES)
    coordinator = _coordinator()
    coordinator.register_adapter(
        "power", _MockAdapter("power", [consumer_port])
    )
    coordinator.add_dependency(
        _dependency(
            supplier,
            consumer,
            PortId("port:never-reported"),
            consumer_port.port_id,
        )
    )

    with pytest.raises(RuntimeError, match="Supplier port port:never-reported"):
        coordinator.run(scenario_hash="missing-dependency-supplier")

    assert coordinator.status is CoordinatorStatus.FAILED
    manifest = coordinator.manifest()
    assert manifest is not None
    assert manifest.condition_summary["supplier_missing"] >= 1
    assert coordinator.dependency_evaluations == []


def test_missing_coupling_supplier_port_fails_closed():
    coupling, power, water, supplier_port, _ = _coupling_fixture()
    # The asset exists, but the coupling's supplier port is not the one
    # reported by the supplier adapter.
    power._ports = [_port(coupling.supplier_asset_id, "other", PortDirection.PROVIDES)]
    coordinator = _coordinator()
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    with pytest.raises(RuntimeError, match="Supplier port"):
        coordinator.run(scenario_hash="missing-coupling-supplier")

    assert coordinator.status is CoordinatorStatus.FAILED
    manifest = coordinator.manifest()
    assert manifest is not None
    assert _states(manifest, "coupling") == ["supplier_missing"]
    assert manifest.condition_summary["supplier_missing"] == 1


def test_unavailable_coupling_port_is_distinct_from_missing_supplier():
    coupling, power, water, supplier_port, _ = _coupling_fixture(
        supplier_availability=0.0
    )
    coordinator = _coordinator()
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="unavailable-port")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert all(not decision.enabled for decision in coordinator.coupling_evaluations)
    assert all(
        decision.reason == "insufficient_capacity"
        for decision in coordinator.coupling_evaluations
    )
    assert manifest.condition_summary["port_unavailable"] >= 1
    assert manifest.condition_summary["supplier_missing"] == 0
    assert "port_unavailable" in _states(manifest, "coupling")


# ---------------------------------------------------------------------------
# Successfully applied
# ---------------------------------------------------------------------------


def test_successfully_applied_requires_consumed_and_applied_condition():
    coupling, power, water, supplier_port, pump_asset = _coupling_fixture()
    water._consumed = {pump_asset}
    water._results = [
        ConditionApplicationResult(
            condition_key=str(pump_asset),
            condition_type="pump_power_enabled",
            lifecycle_state=ConditionLifecycleState.APPLIED,
            verification_level=2,
        )
    ]
    coordinator = _coordinator()
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="applied")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert manifest.condition_summary["successfully_applied"] >= 1
    assert "successfully_applied" in _states(manifest, "coupling")


def test_unconsumed_condition_is_not_successfully_applied():
    coupling, power, water, _, _ = _coupling_fixture()
    coordinator = _coordinator()
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)

    manifest = coordinator.run(scenario_hash="unconsumed")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert manifest.condition_summary["not_consumed"] >= 1
    assert manifest.condition_summary["successfully_applied"] == 0


# ---------------------------------------------------------------------------
# Checkpoint persistence
# ---------------------------------------------------------------------------


def test_coupling_status_records_survive_checkpoint_round_trip():
    supplier = AssetId("asset:supplier")
    consumer = AssetId("asset:consumer")
    supplier_port = _port(supplier, "supply", PortDirection.PROVIDES)
    consumer_port = _port(consumer, "demand", PortDirection.CONSUMES)
    coordinator = _coordinator()
    coordinator.register_adapter(
        "power", _MockAdapter("power", [supplier_port, consumer_port])
    )
    coordinator.add_dependency(
        _dependency(
            supplier,
            consumer,
            supplier_port.port_id,
            consumer_port.port_id,
            enabled=False,
        )
    )
    coordinator.run(scenario_hash="checkpoint-statuses")
    checkpoint = coordinator.checkpoint()

    restored = _coordinator()
    restored.register_adapter(
        "power", _MockAdapter("power", [supplier_port, consumer_port])
    )
    restored.restore_from_checkpoint(checkpoint)

    assert restored.coupling_status_records == coordinator.coupling_status_records
