"""Cross-domain coupling safety, persistence and checkpoint evidence.

These integration tests exercise the coordinator's fail-closed coupling
path with small deterministic adapters. They do not launch WNTR or
pandapower benchmarks and do not touch historical research outputs.
Persistence is written to a temporary SQLite database supplied by pytest.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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
from inframesh.persistence.database import Base
from inframesh.persistence.repository import create_run, get_run
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)


class _SteppingAdapter:
    """Deterministic solver-backed adapter stub for coordinator tests."""

    supports_stepping = True

    def __init__(
        self,
        name: str,
        ports: list[ServicePort],
        assets: list[Asset],
        *,
        consume: bool = True,
    ) -> None:
        self.name = name
        self.status = AdapterStatus.VALIDATED
        self._ports = ports
        self._assets = assets
        self._consume = consume
        self._consumed_condition_keys: set[Any] = set()
        self._applied_condition_results: list[ConditionApplicationResult] = []

    def is_ready(self) -> bool:
        return True

    def last_result(self) -> AdapterResult:
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=self._assets,
            ports=self._ports,
        )

    def step(self, simulation_time, macro_step_seconds, conditions=None):
        self._consumed_condition_keys = set()
        self._applied_condition_results = []
        if self._consume and conditions:
            for key, condition in conditions.items():
                self._consumed_condition_keys.add(key)
                self._applied_condition_results.append(
                    ConditionApplicationResult(
                        condition_key=str(key),
                        condition_type="pump_power_enabled",
                        expected_state=condition.enabled,
                        actual_state=condition.enabled,
                        lifecycle_state=ConditionLifecycleState.VERIFIED,
                        verification_level=4,
                        solver_executed=True,
                        simulation_time=simulation_time,
                        timestep=int(simulation_time / macro_step_seconds),
                    )
                )

    @property
    def consumed_condition_keys(self) -> set[Any]:
        return set(self._consumed_condition_keys)

    @property
    def applied_condition_results(self) -> list[ConditionApplicationResult]:
        return list(self._applied_condition_results)

    @property
    def solver_name(self) -> str:
        return "deterministic-stub"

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


def _asset(asset_id: AssetId, domain: AssetDomain, kind: AssetType) -> Asset:
    return Asset(
        asset_id=asset_id,
        domain=domain,
        asset_type=kind,
        label=asset_id.value,
        status=AssetStatus.ACTIVE,
        provenance=Provenance.BENCHMARK,
    )


def _scenario(
    *, supplier_availability: float = 1.0, include_supplier_port: bool = True
):
    supply_asset = AssetId.from_source("pandapower:bus", "bus_10")
    pump_asset = AssetId.from_source("wntr:pump", "335")
    supply_asset_obj = _asset(supply_asset, AssetDomain.POWER, AssetType.BUS)
    pump_asset_obj = _asset(pump_asset, AssetDomain.WATER, AssetType.PUMP)

    supply_port = _port(
        supply_asset,
        "power_available",
        PortDirection.PROVIDES,
        supplier_availability,
    )
    pump_port = _port(pump_asset, "water_flow", PortDirection.PROVIDES)
    consumer_port = _port(pump_asset, "power_demand", PortDirection.CONSUMES)
    power_ports = [supply_port] if include_supplier_port else []
    power = _SteppingAdapter(
        "power", power_ports, [supply_asset_obj]
    )
    water = _SteppingAdapter(
        "water", [pump_port, consumer_port], [pump_asset_obj]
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
    coupling = PumpPowerCoupling(
        "coupling:pump_335",
        CouplingPortPair(
            supplier_asset_id=supply_asset,
            supplier_port_id=supply_port.port_id,
            consumer_asset_id=pump_asset,
            consumer_port_id=pump_port.port_id,
        ),
        rating,
    )
    dependency = Dependency(
        dependency_id=DependencyId("dep:pump_power"),
        supplier_asset_id=supply_asset,
        consumer_asset_id=pump_asset,
        supplier_port_id=supply_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type="power",
        unit=KILOWATT,
        response_function=DependencyResponse.PROPORTIONAL,
    )
    coordinator = SimulationCoordinator(
        CoordinatorConfig(
            horizon_seconds=600,
            macro_step_seconds=300,
            enable_dependencies=True,
        )
    )
    coordinator.register_adapter("power", power)
    coordinator.register_adapter("water", water)
    coordinator.register_pump_coupling(coupling)
    coordinator.add_dependency(dependency)
    return coordinator, supply_port, pump_asset


def _coordinator() -> SimulationCoordinator:
    return SimulationCoordinator(
        CoordinatorConfig(
            horizon_seconds=600,
            macro_step_seconds=300,
            enable_dependencies=True,
        )
    )


def test_cross_domain_run_records_all_applied_statuses():
    """A healthy power-to-water run is recorded as successfully applied."""
    coordinator, supply_port, pump_asset = _scenario()

    manifest = coordinator.run(scenario_hash="p3-cross-domain-healthy")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert manifest.status == "completed"
    assert manifest.condition_summary["successfully_applied"] >= 1
    assert manifest.condition_summary["supplier_missing"] == 0
    assert len(coordinator.service_history) == 2
    assert all(
        point.services.get("power") == 1.0
        and point.services.get("water") == 1.0
        for point in coordinator.service_history
    )
    applied = [
        record
        for record in manifest.condition_summary["coupling_status_records"]
        if record["status"] == "successfully_applied"
    ]
    assert applied
    assert applied[0]["supplier_port_id"] == supply_port.port_id.value


def test_cross_domain_fail_closed_manifest_survives_isolated_persistence(tmp_path):
    """A missing supplier port yields a failed, persistable manifest."""
    coordinator, _, _ = _scenario(include_supplier_port=False)

    with pytest.raises(RuntimeError, match="Supplier port"):
        coordinator.run(scenario_hash="p3-cross-domain-missing-supplier")

    manifest = coordinator.manifest()
    assert manifest is not None
    assert manifest.status == "failed"
    assert manifest.condition_summary["supplier_missing"] >= 1

    database = tmp_path / "p3-coupling.db"
    engine = create_engine(f"sqlite:///{database.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as session:
        stored = create_run(session, manifest.to_dict())
        assert stored.run_id == manifest.run_id
        loaded = get_run(session, manifest.run_id)
        assert loaded is not None

    assert loaded.condition_summary["supplier_missing"] >= 1
    assert any(
        record["status"] == "supplier_missing"
        for record in loaded.condition_summary["coupling_status_records"]
    )
    engine.dispose()


def test_recovery_after_failed_coupling_run():
    """A later run with a real supplier port completes and is scored."""
    failed, _, _ = _scenario(include_supplier_port=False)
    with pytest.raises(RuntimeError, match="Supplier port"):
        failed.run(scenario_hash="p3-cross-domain-recovery-failed")
    failed_manifest = failed.manifest()
    assert failed_manifest is not None
    assert failed_manifest.condition_summary["supplier_missing"] >= 1

    recovered, _, _ = _scenario(supplier_availability=1.0)
    manifest = recovered.run(scenario_hash="p3-cross-domain-recovery-ok")

    assert recovered.status is CoordinatorStatus.COMPLETED
    assert manifest.condition_summary["supplier_missing"] == 0
    assert manifest.condition_summary["successfully_applied"] >= 1
    assert recovered.service_history


def test_cross_domain_checkpoint_round_trip_preserves_statuses():
    """Checkpoint/restore preserves coupling status evidence and history."""
    coordinator, _, _ = _scenario()
    coordinator.run(scenario_hash="p3-cross-domain-checkpoint")
    checkpoint = coordinator.checkpoint()

    restored = _coordinator()
    restored.restore_from_checkpoint(checkpoint)

    assert (
        restored.coupling_status_records
        == coordinator.coupling_status_records
    )
    assert restored.service_history == coordinator.service_history


def test_unavailable_port_is_distinct_from_missing_supplier():
    """Zero availability is a real port state, not a missing supplier."""
    coordinator, _, _ = _scenario(supplier_availability=0.0)

    manifest = coordinator.run(scenario_hash="p3-cross-domain-unavailable")

    assert coordinator.status is CoordinatorStatus.COMPLETED
    assert manifest.condition_summary["port_unavailable"] >= 1
    assert manifest.condition_summary["supplier_missing"] == 0
    assert all(not decision.enabled for decision in coordinator.coupling_evaluations)
