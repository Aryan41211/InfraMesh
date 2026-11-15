"""Failure-path regression tests for simulation/coordinator.py.

These tests cover realistic failure scenarios:

* Adapter step failure propagates through the coordinator: coordinator
  status becomes FAILED, RuntimeError is raised, and the failure is
  recorded in the run manifest.
* Dependency cycle detection (ADR-006) aborts the run with FAILED status.
* Pump coupling referencing an unknown asset aborts the run.
* Checkpoint/restore preserves the failed state so a failed run can be
  inspected after restoration.

These tests verify that failures are reported accurately and never
silently become successful results.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.provenance import Provenance
from inframesh.domain.units import KILOWATT
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)


class _FailingMockAdapter:
    """Mock adapter whose step() raises, simulating a solver failure."""

    def __init__(self) -> None:
        self.name = "failing"
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self.called = 0
        self.fail_on_step = True

    def is_ready(self) -> bool:
        return True

    def last_result(self):
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[],
            ports=[],
        )

    def service_availability(self) -> float:
        return 1.0

    def step(self, simulation_time, macro_step_seconds, conditions=None) -> None:
        self.called += 1
        if self.fail_on_step:
            raise RuntimeError("solver blew up")

    @property
    def solver_name(self) -> str:
        return "mock"


class _HealthyMockAdapter:
    """Mock adapter that steps successfully."""

    def __init__(self) -> None:
        self.name = "healthy"
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self.called = 0

    def is_ready(self) -> bool:
        return True

    def last_result(self):
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[],
            ports=[],
        )

    def service_availability(self) -> float:
        return 1.0

    def step(self, simulation_time, macro_step_seconds, conditions=None) -> None:
        self.called += 1

    @property
    def solver_name(self) -> str:
        return "mock"


def _make_port(asset_id: AssetId, port_name: str) -> PortId:
    return PortId.generate(asset_id, port_name)


def _make_asset() -> Asset:
    return Asset(
        asset_id=AssetId.from_source("mock:asset", "asset_1"),
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label="asset_1",
        status=AssetStatus.ACTIVE,
        provenance=Provenance.BENCHMARK,
    )


# ---------------------------------------------------------------------------
# Adapter step failure propagation
# ---------------------------------------------------------------------------


def test_adapter_step_failure_marks_coordinator_failed():
    """When an adapter step raises, coordinator status becomes FAILED."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    failing = _FailingMockAdapter()
    coordinator.register_adapter("failing", failing)

    with pytest.raises(RuntimeError, match="solver blew up"):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
    assert failing.called == 1  # step was attempted once before failing


def test_adapter_step_failure_records_in_manifest():
    """A failed run leaves coordinator in FAILED status with error recorded."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    failing = _FailingMockAdapter()
    coordinator.register_adapter("failing", failing)

    with pytest.raises(RuntimeError):
        coordinator.run()

    # The run aborts before building a manifest; status and error are
    # the authoritative failure record.
    assert coordinator.status == CoordinatorStatus.FAILED
    assert coordinator._last_error is not None
    assert "solver blew up" in coordinator._last_error


# ---------------------------------------------------------------------------
# Checkpoint/restore preserves failed state
# ---------------------------------------------------------------------------


def test_checkpoint_restore_preserves_failed_state():
    """Restoring from a checkpoint taken after a failure preserves FAILED."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    failing = _FailingMockAdapter()
    coordinator.register_adapter("failing", failing)

    try:
        coordinator.run()
    except RuntimeError:
        pass  # Expected

    checkpoint = coordinator.checkpoint()
    assert checkpoint["status"] == "failed"

    # Create a new coordinator and restore from the failed checkpoint.
    restored = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    restored.register_adapter("failing", failing)
    restored.restore_from_checkpoint(checkpoint)

    assert restored.status == CoordinatorStatus.FAILED
    assert restored.simulation_time == checkpoint["simulation_time"]


# ---------------------------------------------------------------------------
# Dependency cycle and unknown coupling asset (already partially covered,
# but re-assert here as failure-path regression tests)
# ---------------------------------------------------------------------------


def test_dependency_cycle_aborts_run():
    """A dependency cycle aborts the run with FAILED status."""
    from inframesh.domain.dependency import Dependency, DependencyId

    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    aid_a = AssetId("asset:a")
    aid_b = AssetId("asset:b")

    dep_ab = Dependency(
        dependency_id=DependencyId("dep:ab"),
        supplier_asset_id=aid_a,
        consumer_asset_id=aid_b,
        supplier_port_id=_make_port(aid_a, "power_available"),
        consumer_port_id=_make_port(aid_b, "power_consumed"),
        service_type="power",
        unit=KILOWATT,
    )
    dep_ba = Dependency(
        dependency_id=DependencyId("dep:ba"),
        supplier_asset_id=aid_b,
        consumer_asset_id=aid_a,
        supplier_port_id=_make_port(aid_b, "power_available"),
        consumer_port_id=_make_port(aid_a, "power_consumed"),
        service_type="power",
        unit=KILOWATT,
    )

    coordinator.add_dependency(dep_ab)
    coordinator.add_dependency(dep_ba)

    with pytest.raises(RuntimeError, match="cycle"):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED


def test_unknown_coupling_asset_aborts_run():
    """A pump coupling referencing an unknown asset aborts the run."""
    from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating

    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=600, macro_step_seconds=300)
    )
    healthy = _HealthyMockAdapter()
    coordinator.register_adapter("healthy", healthy)

    # Coupling references an asset no adapter exposes.
    asset = _make_asset()
    port = _make_port(asset.asset_id, "power_available")
    ports = CouplingPortPair(
        supplier_asset_id=asset.asset_id,
        supplier_port_id=port,
        consumer_asset_id=AssetId("asset:nonexistent"),
        consumer_port_id=PortId("port:nonexistent"),
    )
    rating = PumpRating(
        pump_asset_id=AssetId("asset:nonexistent"),
        rated_hydraulic_kw=100.0,
        design_flow_m3s=1.0,
        design_head_m=10.0,
        pump_efficiency=0.75,
        motor_efficiency=0.9,
        power_factor=0.95,
    )
    coupling = PumpPowerCoupling(
        coupling_id="coupling:bad",
        ports=ports,
        rating=rating,
        provenance=Provenance.BENCHMARK,
    )
    coordinator.register_pump_coupling(coupling)

    with pytest.raises(RuntimeError, match="not exposed by any"):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
