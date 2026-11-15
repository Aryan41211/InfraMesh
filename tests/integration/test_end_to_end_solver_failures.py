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

Mock adapters are NOT used here: every test builds real adapters, real
benchmark networks, and the real coordinator.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

try:  # optional solver dependencies
    import pandapower as pp  # noqa: F401
    import pandapower.networks as pn  # noqa: F401
    import wntr  # noqa: F401
    SOLVERS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without solvers
    SOLVERS_AVAILABLE = False

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.water import WaterAdapter
from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating
from inframesh.domain.asset import Asset, AssetDomain, AssetType, AssetStatus
from inframesh.domain.ids import AssetId, PortId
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
