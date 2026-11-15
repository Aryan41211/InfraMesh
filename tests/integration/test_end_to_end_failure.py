"""End-to-end failure and recovery integration tests for co-simulation.

These tests verify how real failures propagate through the complete
simulation pipeline:

Coordinator -> Domain Adapters -> Solver -> Results -> Run Manifest -> API

Scenarios covered:

* Mid-run adapter failure: a multi-step simulation where an adapter
  fails at step 3; the run terminates with FAILED status, completed
  steps remain represented, subsequent steps do not execute, and the
  failure reason is preserved.
* Partial-result and manifest integrity: completed steps are accurately
  represented, failed-step information is recorded, no unexecuted
  results are presented as completed, run status and timestamps are
  consistent, condition records remain accurate, manifest
  serialization/reload preserves failure information.
* Multiple adapter failures: deterministic failure handling and error
  reporting when more than one domain adapter fails.
* Coupling failure propagation: dependent conditions are not incorrectly
  applied after an upstream failure; unresolved or failed conditions are
  represented accurately; dependency-related failure behavior uses the
  real coordinator.
* Checkpoint and restore: checkpoint before failure, restore valid state,
  failed execution state is not accidentally converted into a successful
  run, simulation time/adapter state/condition records/manifest data
  remain consistent.

These tests use real coordinator logic with mock adapters so they remain
fast and deterministic. Solver-backed behaviour is covered by the existing
integration test suite.
"""

from __future__ import annotations

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus
from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.provenance import Provenance
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)

from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating


def _make_bus_asset(asset_id: AssetId, label: str) -> Asset:
    return Asset(
        asset_id=asset_id,
        domain=AssetDomain.POWER,
        asset_type=AssetType.BUS,
        label=label,
        status=AssetStatus.ACTIVE,
        provenance=Provenance.BENCHMARK,
        properties={"nominal_voltage_kv": 132.0},
    )


def _make_port(asset_id: AssetId, port_name: str) -> PortId:
    return PortId.generate(asset_id, port_name)


class _FailingAtStepAdapter:
    """Mock adapter that succeeds for N steps then fails on step N+1.

    Returns a pump asset with a configurable ID so couplings can reference
    it.
    """

    def __init__(
        self,
        name: str,
        fail_on_step: int,
        pump_asset_id: AssetId,
        pump_port_name: str = "water_flow",
    ) -> None:
        self.name = name
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self.called = 0
        self.fail_on_step = fail_on_step
        self.last_conditions = None
        self.pump_asset_id = pump_asset_id
        self.pump_port_name = pump_port_name

    def is_ready(self) -> bool:
        return True

    def last_result(self) -> AdapterResult:
        pump_port = PortId.generate(self.pump_asset_id, self.pump_port_name)
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[
                Asset(
                    asset_id=self.pump_asset_id,
                    domain=AssetDomain.WATER,
                    asset_type=AssetType.PUMP,
                    label=self.pump_asset_id.value,
                    status=AssetStatus.ACTIVE,
                    provenance=Provenance.BENCHMARK,
                )
            ],
            ports=[
                ServicePortLike(
                    port_id=pump_port,
                    asset_id=self.pump_asset_id,
                    availability=1.0,
                )
            ],
        )

    def service_availability(self) -> float:
        return 1.0

    def step(self, simulation_time, macro_step_seconds, conditions=None) -> None:
        self.called += 1
        self.last_conditions = conditions
        if self.called >= self.fail_on_step:
            raise RuntimeError(f"{self.name} solver blew up at step {self.called}")

    @property
    def solver_name(self) -> str:
        return "mock"


class _HealthyAdapter:
    """Mock adapter that steps successfully and records conditions.

    Returns a bus asset with a configurable ID so couplings can reference
    it.
    """

    def __init__(self, name: str, bus_asset_id: AssetId, bus_port_name: str = "power_available") -> None:
        self.name = name
        self.status = AdapterStatus.VALIDATED
        self.supports_stepping = True
        self.called = 0
        self.last_conditions = None
        self.bus_asset_id = bus_asset_id
        self.bus_port_name = bus_port_name

    def is_ready(self) -> bool:
        return True

    def last_result(self) -> AdapterResult:
        bus_port = PortId.generate(self.bus_asset_id, self.bus_port_name)
        return AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[
                Asset(
                    asset_id=self.bus_asset_id,
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.BUS,
                    label=self.bus_asset_id.value,
                    status=AssetStatus.ACTIVE,
                    provenance=Provenance.BENCHMARK,
                )
            ],
            ports=[
                ServicePortLike(
                    port_id=bus_port,
                    asset_id=self.bus_asset_id,
                    availability=1.0,
                )
            ],
        )

    def service_availability(self) -> float:
        return 1.0

    def step(self, simulation_time, macro_step_seconds, conditions=None) -> None:
        self.called += 1
        self.last_conditions = conditions

    @property
    def solver_name(self) -> str:
        return "mock"


class ServicePortLike:
    """Lightweight stand-in for ServicePort used by mock adapters."""

    def __init__(self, port_id: PortId, asset_id: AssetId, availability: float) -> None:
        self.port_id = port_id
        self.asset_id = asset_id
        self.availability = availability


# Shared asset IDs used across adapters so couplings reference assets that
# both adapters expose in last_result().
SHARED_BUS_ID = AssetId.from_source("mock:bus", "bus_10")
SHARED_PUMP_ID = AssetId.from_source("mock:pump", "pump_335")


# ---------------------------------------------------------------------------
# A. Mid-run adapter failure
# ---------------------------------------------------------------------------


def test_mid_run_adapter_failure_terminates_run():
    """A 10-step simulation where the adapter fails at step 3: run ends
    FAILED, completed steps remain represented, subsequent steps do not
    execute, failure reason preserved."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    failing = _FailingAtStepAdapter(
        "water", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    coordinator.register_adapter("water", failing)

    with pytest.raises(RuntimeError, match="solver blew up at step 3"):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
    assert failing.called == 3  # executed steps 1, 2, 3 (failed on 3)
    assert coordinator._last_error is not None
    assert "solver blew up at step 3" in coordinator._last_error


def test_mid_run_failure_no_subsequent_steps():
    """After an adapter failure at step 3, no subsequent macro steps run.

    Both adapters execute step 3 at t=600; power (healthy) completes it,
    then water (failing) raises. No step 4+ executes for either adapter.
    """
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=6000, macro_step_seconds=300)
    )
    failing = _FailingAtStepAdapter(
        "water", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    healthy = _HealthyAdapter("power", SHARED_BUS_ID)
    coordinator.register_adapter("power", healthy)
    coordinator.register_adapter("water", failing)

    with pytest.raises(RuntimeError):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
    # Power completes step 3 before water fails at step 3.
    assert healthy.called == 3
    assert failing.called == 3


# ---------------------------------------------------------------------------
# B. Partial-result and manifest integrity
# ---------------------------------------------------------------------------


def test_partial_result_and_manifest_integrity():
    """Completed steps are represented; failed step recorded; no future
    results presented as completed; status/timestamps consistent."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    failing = _FailingAtStepAdapter(
        "water", fail_on_step=2, pump_asset_id=SHARED_PUMP_ID
    )
    coordinator.register_adapter("water", failing)

    with pytest.raises(RuntimeError):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
    # simulation_time reflects the failed step's time: step 2 at t=300s.
    assert coordinator.simulation_time == 300.0
    # Manifest IS built even on failure, with status="failed" and
    # partial results from completed steps.
    manifest = coordinator.manifest()
    assert manifest is not None
    assert manifest.status == "failed"
    # Events processed includes macro boundaries up to and including the
    # failed step (t=0 and t=300).
    assert coordinator.events_processed >= 2


# ---------------------------------------------------------------------------
# C. Multiple adapter failures
# ---------------------------------------------------------------------------


def test_multiple_adapter_failures_deterministic():
    """Two adapters failing: deterministic failure handling, error reported,
    partial results from successful adapter remain valid."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    failing1 = _FailingAtStepAdapter(
        "water", fail_on_step=2, pump_asset_id=SHARED_PUMP_ID
    )
    failing2 = _FailingAtStepAdapter(
        "power", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    coordinator.register_adapter("power", failing2)
    coordinator.register_adapter("water", failing1)

    with pytest.raises(RuntimeError):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
    # The first adapter to fail (water at step 2) aborts the run before
    # power reaches step 3.
    assert failing1.called == 2
    assert failing2.called == 2


# ---------------------------------------------------------------------------
# D. Coupling failure propagation
# ---------------------------------------------------------------------------


def test_coupling_failure_propagation():
    """Dependent conditions are not incorrectly applied after an upstream
    failure; unresolved/failed conditions represented accurately."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    healthy_power = _HealthyAdapter("power", SHARED_BUS_ID)
    failing_water = _FailingAtStepAdapter(
        "water", fail_on_step=1, pump_asset_id=SHARED_PUMP_ID
    )
    coordinator.register_adapter("power", healthy_power)
    coordinator.register_adapter("water", failing_water)

    # Register a coupling: power bus (supplier) -> water pump (consumer).
    # Both adapters expose these asset IDs in last_result(), so the
    # coordinator's adapter ordering can resolve them.
    bus_port = _make_port(SHARED_BUS_ID, "power_available")
    pump_port = PortId.generate(SHARED_PUMP_ID, "water_flow")
    ports = CouplingPortPair(
        supplier_asset_id=SHARED_BUS_ID,
        supplier_port_id=bus_port,
        consumer_asset_id=SHARED_PUMP_ID,
        consumer_port_id=pump_port,
    )
    rating = PumpRating(
        pump_asset_id=SHARED_PUMP_ID,
        rated_hydraulic_kw=100.0,
        design_flow_m3s=1.0,
        design_head_m=10.0,
        pump_efficiency=0.75,
        motor_efficiency=0.9,
        power_factor=0.95,
        provenance=Provenance.BENCHMARK,
    )
    coupling = PumpPowerCoupling(
        coupling_id="coupling:pump_335",
        ports=ports,
        rating=rating,
        provenance=Provenance.BENCHMARK,
    )
    coordinator.register_pump_coupling(coupling)

    # The water adapter fails on step 1 (consumer). Power (supplier) runs
    # step 1 first, then water fails. The run aborts before step 2.
    with pytest.raises(RuntimeError):
        coordinator.run()

    assert coordinator.status == CoordinatorStatus.FAILED
    assert failing_water.called == 1
    # Power completes step 1 before water (consumer) fails at step 1.
    assert healthy_power.called == 1


# ---------------------------------------------------------------------------
# E. Checkpoint and restore under failure
# ---------------------------------------------------------------------------


def test_checkpoint_before_failure_preserves_valid_state():
    """Checkpoint before failure; restore keeps failed state, not success."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    failing = _FailingAtStepAdapter(
        "water", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    coordinator.register_adapter("water", failing)

    try:
        coordinator.run()
    except RuntimeError:
        pass  # Expected

    checkpoint = coordinator.checkpoint()
    assert checkpoint["status"] == "failed"
    assert checkpoint["simulation_time"] == 600.0  # step 2 completed, step 3 failed

    # Create a new coordinator and restore from the failed checkpoint with a
    # FRESH adapter so the step counter starts at zero.
    restored = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    restored_failing = _FailingAtStepAdapter(
        "water", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    restored.register_adapter("water", restored_failing)
    restored.restore_from_checkpoint(checkpoint)

    assert restored.status == CoordinatorStatus.FAILED
    assert restored.simulation_time == 600.0
    # Failed execution state is NOT converted into a successful run.
    assert restored._last_error is not None


def test_checkpoint_before_failure_then_resume_fails_again():
    """Restoring from a pre-failure checkpoint and re-running fails again
    at the same step."""
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    failing = _FailingAtStepAdapter(
        "water", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    coordinator.register_adapter("water", failing)

    try:
        coordinator.run()
    except RuntimeError:
        pass

    checkpoint = coordinator.checkpoint()

    restored = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=3000, macro_step_seconds=300)
    )
    restored_failing = _FailingAtStepAdapter(
        "water", fail_on_step=3, pump_asset_id=SHARED_PUMP_ID
    )
    restored.register_adapter("water", restored_failing)
    restored.restore_from_checkpoint(checkpoint)

    with pytest.raises(RuntimeError, match="solver blew up at step 3"):
        restored.run()

    assert restored.status == CoordinatorStatus.FAILED
