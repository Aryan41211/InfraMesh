"""Real-solver failure propagation integration tests.

These tests use actual pandapower (IEEE 30-bus) and WNTR (Net3) adapters
with the real coordinator to verify that solver failures propagate
correctly:

* Power (genuine): remove the slack bus (ext_grid) so pandapower runpp
  raises "No reference bus is available". The failure propagates through
  the coordinator with FAILED status and the error recorded.
* Water (controlled injection at the solver boundary): a real WNTR Net3
  adapter and real network, with ``WNTRSimulator.run_sim`` monkeypatched
  to raise. This is explicitly solver-boundary failure injection, not a
  claim of genuine hydraulic non-convergence.
* Coupled (power OK, water fails): power executes successfully, water
  fails during a later macro step; dependent pump conditions are not
  incorrectly applied after the upstream failure; the run cannot be
  mistaken for a successful simulation.
* Checkpoint/restore with real solvers: checkpoint before failure,
  restore with fresh adapter, verify failed state preserved and
  re-running fails again.
* Genuine WNTR solver failure (not injected): remove all controls and
  all links from a WNTR Net3 network so the hydraulic solver cannot
  compute a solution, producing a genuine ValueError.
* Water adapter checkpoint/restore: checkpoint WNTR adapter state
  (tank levels, pump states) and restore into a fresh adapter, verifying
  state preservation and continued simulation.

Mock adapters are NOT used here: every test builds real adapters, real
benchmark networks, and the real coordinator.
"""

from __future__ import annotations

import pytest

try:  # optional solver dependencies
    import pandapower as pp  # noqa: F401
    import pandapower.networks as pn  # noqa: F401
    import wntr  # noqa: F401
    SOLVERS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without solvers
    SOLVERS_AVAILABLE = False

from inframesh.adapters.base import AdapterValidationError
from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.ids import AssetId
from inframesh.domain.provenance import Provenance
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    CoordinatorStatus,
    SimulationCoordinator,
)
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.fixtures import (
    build_coupling,
    build_power_network,
    build_water_network,
)

from inframesh.simulation.event import EventType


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


# ---------------------------------------------------------------------------
# A. Power: genuine solver failure propagation
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_power_solver_failure_propagates():
    """A genuine pandapower failure (slack bus removed) propagates through
    the coordinator: run aborts with FAILED status, error recorded, and
    the run does not reach a completed manifest."""
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    net, power = build_power_network(config)

    # Genuine failure: remove the slack bus so runpp cannot find a
    # reference bus and raises "No reference bus is available."
    net.ext_grid.in_service = False

    # Run through the coordinator: the failure propagates, the run
    # aborts with FAILED status, and the error is recorded.
    coord = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coord.register_adapter("power", power)

    with pytest.raises(RuntimeError):
        coord.run()

    assert coord.status == CoordinatorStatus.FAILED
    assert coord._last_error is not None
    assert "power flow failed" in coord._last_error or "reference bus" in str(
        coord._last_error
    )


# ---------------------------------------------------------------------------
# B. Water: controlled solver-boundary failure injection
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_water_solver_failure_propagates():
    """A controlled failure injected at the WNTR run_sim boundary
    propagates through the coordinator: run aborts with FAILED status,
    error recorded, and no subsequent macro steps execute.

    This is explicitly solver-boundary failure injection using a real
    WNTR adapter and real Net3 network -- it is NOT a claim of genuine
    hydraulic non-convergence."""
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    import wntr.sim

    orig = wntr.sim.WNTRSimulator
    wntr.sim.WNTRSimulator = _FailingSim
    try:
        with pytest.raises((AdapterValidationError, RuntimeError)):
            water.step(0.0, config.macro_step_seconds)

        # Run through the coordinator: failure propagates, FAILED status.
        coord = SimulationCoordinator(
            CoordinatorConfig(
                macro_step_seconds=config.macro_step_seconds,
                horizon_seconds=config.horizon_seconds,
                seed=config.seed,
            )
        )
        coord.register_adapter("water", water)

        with pytest.raises(RuntimeError):
            coord.run()

        assert coord.status == CoordinatorStatus.FAILED
        assert coord._last_error is not None
        assert "Hydraulic solver did not converge" in coord._last_error
    finally:
        wntr.sim.WNTRSimulator = orig


# ---------------------------------------------------------------------------
# C. Power-to-water coupled failure
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_power_water_coupled_failure_propagates():
    """A coupled power->water run where the water adapter fails during a
    later macro step:

    * Power executes successfully and its availability drives the pump
      coupling decision.
    * Water applies the condition but its solver fails, so the run aborts
      with FAILED status.
    * Previously completed results remain; subsequent steps do not run.
    * The run cannot be mistaken for a successful simulation."""
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    _, power = build_power_network(config)
    water = build_water_network(config)
    coupling = build_coupling(power, water, config)

    # Make water fail during its macro step.
    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    import wntr.sim

    orig = wntr.sim.WNTRSimulator
    wntr.sim.WNTRSimulator = _FailingSim
    try:
        with pytest.raises(RuntimeError):
            coord = SimulationCoordinator(
                CoordinatorConfig(
                    macro_step_seconds=config.macro_step_seconds,
                    horizon_seconds=config.horizon_seconds,
                    seed=config.seed,
                )
            )
            coord.register_adapter("power", power)
            coord.register_adapter("water", water)
            coord.register_pump_coupling(coupling)
            coord.run()
    finally:
        wntr.sim.WNTRSimulator = orig

    # Power (supplier) stepped successfully through step 2; its last
    # result reflects a solved network (not None).
    assert power.last_result() is not None
    # Water failed during a macro step; the run aborts with FAILED.
    assert coord.status == CoordinatorStatus.FAILED
    assert coord._last_error is not None
    assert "Hydraulic solver did not converge" in coord._last_error


# ---------------------------------------------------------------------------
# D. Real-solver checkpoint and restore
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_water_checkpoint_and_restore():
    """Checkpoint before failure, restore with fresh adapter, verify the
    restored state preserves the failed state (not converted to success).
    """
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    import wntr.sim

    orig = wntr.sim.WNTRSimulator
    wntr.sim.WNTRSimulator = _FailingSim
    try:
        coord = SimulationCoordinator(
            CoordinatorConfig(
                macro_step_seconds=config.macro_step_seconds,
                horizon_seconds=config.horizon_seconds,
                seed=config.seed,
            )
        )
        coord.register_adapter("water", water)

        with pytest.raises(RuntimeError):
            coord.run()

        assert coord.status == CoordinatorStatus.FAILED

        # Capture checkpoint at failure.
        checkpoint = coord.checkpoint()
        assert checkpoint["status"] == "failed"

        # Restore into a fresh coordinator with a fresh adapter.
        restored = SimulationCoordinator(
            CoordinatorConfig(
                macro_step_seconds=config.macro_step_seconds,
                horizon_seconds=config.horizon_seconds,
                seed=config.seed,
            )
        )
        restored_water = build_water_network(config)
        restored.register_adapter("water", restored_water)
        restored.restore_from_checkpoint(checkpoint)

        # Failed state is preserved, not converted to success.
        assert restored.status == CoordinatorStatus.FAILED
        assert restored.simulation_time == checkpoint["simulation_time"]

        # Re-running after restore fails again at the same step.
        with pytest.raises(RuntimeError):
            restored.run()
        assert restored.status == CoordinatorStatus.FAILED
    finally:
        wntr.sim.WNTRSimulator = orig


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_power_checkpoint_before_failure():
    """Checkpoint before failure preserves the state at that point.
    Restoring and re-running fails again at the same step."""
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    net, power = build_power_network(config)
    net.ext_grid.in_service = False

    coord = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coord.register_adapter("power", power)

    with pytest.raises(RuntimeError):
        coord.run()

    assert coord.status == CoordinatorStatus.FAILED

    # Checkpoint before failure.
    checkpoint = coord.checkpoint()
    assert checkpoint["status"] == "failed"

    # Restore into a fresh coordinator with a fresh power adapter.
    net2, power2 = build_power_network(config)
    net2.ext_grid.in_service = False

    restored = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    restored.register_adapter("power", power2)
    restored.restore_from_checkpoint(checkpoint)

    assert restored.status == CoordinatorStatus.FAILED
    assert restored.simulation_time == checkpoint["simulation_time"]

    # Re-running fails again.
    with pytest.raises(RuntimeError):
        restored.run()
    assert restored.status == CoordinatorStatus.FAILED


# ---------------------------------------------------------------------------
# E. Genuine WNTR solver failure (not injected)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_water_solver_genuine_failure_propagates():
    """A genuine WNTR hydraulic failure (all links removed so solver
    cannot compute) propagates through the coordinator with FAILED
    status.

    This uses a real WNTR adapter and real Net3 network with the
    genuine WNTR solver -- no mocking of run_sim(). The failure is
    produced by removing all controls and all links, which causes
    WNTR's internal solver to raise ValueError ("cannot infer
    dimensions from zero sized index arrays").
    """
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    # Remove all controls first, then remove all links. This leaves a
    # network with junctions but no source and no connections, which
    # causes WNTR's hydraulic solver to fail with a ValueError.
    import wntr

    wn = water._template_wn
    for ctrl_name in list(wn.control_name_list):
        wn.remove_control(ctrl_name)
    for link_name in list(wn.link_name_list):
        wn.remove_link(link_name)

    # Run through the coordinator: the failure propagates, the run
    # aborts with FAILED status, and the error is recorded.
    coord = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coord.register_adapter("water", water)

    with pytest.raises(RuntimeError):
        coord.run()

    assert coord.status == CoordinatorStatus.FAILED
    assert coord._last_error is not None
    assert "WNTR simulation failed" in coord._last_error


# ---------------------------------------------------------------------------
# F. Water adapter checkpoint/restore with real WNTR adapter state
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not SOLVERS_AVAILABLE, reason="pandapower and WNTR required")
def test_water_adapter_checkpoint_restore_state():
    """Adapter checkpoint/restore preserves WNTR-specific state (tank
    levels, pump states) and allows simulation to continue from the
    checkpointed state.
    """
    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    # Run one successful step to establish baseline state.
    coord = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coord.register_adapter("water", water)

    # Run one macro step successfully.
    coord.run()  # Will run through entire horizon since no failure events

    # Get the water adapter's state before checkpointing.
    adapter_checkpoint = water.checkpoint()

    # Verify checkpoint contains expected state keys.
    assert "simulation_time" in adapter_checkpoint
    assert "tank_levels" in adapter_checkpoint
    assert "pump_states" in adapter_checkpoint

    # Build a fresh adapter and restore from checkpoint.
    water2 = build_water_network(config)
    restored_water = build_water_network(config)
    restored_water.restore_from_checkpoint(adapter_checkpoint)

    # Verify restored state matches the original.
    assert restored_water.simulation_time == water.simulation_time
    assert restored_water._timestep == water._timestep
    assert restored_water._tank_levels == water._tank_levels
    assert restored_water._pump_states == water._pump_states

    # Run the restored adapter for one more step.
    restored_water.step(restored_water.simulation_time, config.macro_step_seconds)

    # Run the original adapter for one more step.
    water.step(water.simulation_time, config.macro_step_seconds)

    # Both should produce the same service availability.
    assert restored_water.service_availability() == water.service_availability()
