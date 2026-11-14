"""Numerical regression tests for water hydraulic assessment.

These tests lock the audited WNTR Net3 hydraulic behaviour so that a
future solver/version change cannot silently reintroduce a mis-reading of
raw results:

* Negative pressure: 8 observations on one node (node 10), not 169 nodes;
  169 is the timestep count.
* Pressure is gauge head in metres; min -0.6587 m, max 93.3470 m.
* Node 10 is the zero-base-demand suction side of Pump 10 (structural,
  not a demand-driven deficit).
* Tank level is derived as head - elevation (WNTR reports head, not tank
  level directly).
* Pipe velocity max 2.856 m/s.

WNTR is an optional dependency: tests requiring a solved network skip when
WNTR is not installed. Dataclass flag tests run without WNTR.
"""

from __future__ import annotations

import pytest

try:  # optional solver dependency
    import wntr
    import wntr.network
    import wntr.sim
except ImportError:  # pragma: no cover - exercised only without WNTR
    wntr = None

from inframesh.adapters.water import WaterAdapter
from inframesh.adapters.water.hydraulic_assessment import (
    HydraulicAssessment,
)
from inframesh.adapters.water.water_adapter import WNTR_AVAILABLE


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def net3_assessment():
    """Solved Net3 hydraulic assessment (audited baseline)."""
    if wntr is None:
        pytest.skip("WNTR not installed")
    inp_file = os_path_net3()
    wn = wntr.network.WaterNetworkModel(inp_file)
    results = wntr.sim.WNTRSimulator(wn).run_sim()
    return wn, results, WaterAdapter().assess_hydraulics(wn, results)


def os_path_net3() -> str:
    """Resolve the bundled Net3.inp relative to the installed WNTR package."""
    import os

    return os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )


# ---------------------------------------------------------------------------
# Negative pressure scope (the audited finding)
# ---------------------------------------------------------------------------


def test_negative_pressure_scope(net3_assessment):
    """Eight negative-pressure observations on one node (node 10)."""
    _, _, a = net3_assessment
    assert a.has_negative_pressure is True
    assert a.negative_pressure_cells == 8
    assert a.negative_pressure_nodes == ["10"]
    assert a.negative_pressure_timesteps == [
        0.0,
        82800.0,
        169200.0,
        255600.0,
        342000.0,
        428400.0,
        514800.0,
        601200.0,
    ]


def test_pressure_extrema_match_audited_values(net3_assessment):
    """Min -0.6587 m, max 93.3470 m (gauge head)."""
    _, _, a = net3_assessment
    assert a.min_pressure_m == pytest.approx(-0.6587, abs=1e-3)
    assert a.max_pressure_m == pytest.approx(93.3470, abs=1e-3)
    assert a.min_pressure_node == "10"


def test_pressure_is_gauge_head_in_metres(net3_assessment):
    """Pressure equals head - elevation exactly (head in m, gauge)."""
    wn, results, _ = net3_assessment
    node = "10"
    elevation = float(wn.get_node(node).elevation)
    head = results.node["head"][node]
    pressure = results.node["pressure"][node]
    assert (head - (pressure + elevation)).abs().max() == pytest.approx(
        0.0, abs=1e-6
    )


def test_node10_below_required_pressure(net3_assessment):
    """Node 10 is below the default 20 m required pressure."""
    _, _, a = net3_assessment
    assert "10" in a.junctions_below_required
    assert a.pressure_meets_required is False


# ---------------------------------------------------------------------------
# Tank levels derived from head - elevation
# ---------------------------------------------------------------------------


def test_tank_levels_derived(net3_assessment):
    """Three tanks with levels derived as head - elevation."""
    _, _, a = net3_assessment
    assert len(a.tank_levels) == 3
    for tank_name, (level_min, level_max) in a.tank_levels.items():
        assert level_max >= level_min
        # Tank levels are positive water depths above the tank bottom.
        assert level_min >= 0.0


# ---------------------------------------------------------------------------
# Pump operating conditions
# ---------------------------------------------------------------------------


def test_pump_operating_conditions(net3_assessment):
    """Both pumps report a flow range."""
    _, _, a = net3_assessment
    assert len(a.pump_operating) == 2
    for pump_name, op in a.pump_operating.items():
        assert "min_flow_m3s" in op
        assert "max_flow_m3s" in op
        assert op["max_flow_m3s"] >= op["min_flow_m3s"]


# ---------------------------------------------------------------------------
# Pipe velocity constraints
# ---------------------------------------------------------------------------


def test_max_pipe_velocity_matches_audited_value(net3_assessment):
    """Maximum pipe velocity is 2.856 m/s."""
    _, _, a = net3_assessment
    assert a.pipe_velocity_max_mps == pytest.approx(2.856, abs=1e-2)
    assert a.velocities_within_limit is True  # default limit 3 m/s


# ---------------------------------------------------------------------------
# Power balance / simulation extent
# ---------------------------------------------------------------------------


def test_simulation_extent(net3_assessment):
    """169 timesteps (0-604800 s, 3600 s step) across 92 junctions."""
    _, _, a = net3_assessment
    assert a.simulation_timesteps == 169
    assert a.nodes_assessed == 92


# ---------------------------------------------------------------------------
# Dataclass flags (run without WNTR)
# ---------------------------------------------------------------------------


def test_pressure_flags_without_wntr():
    """Compliance flags reflect the assessment fields."""
    a = HydraulicAssessment(
        negative_pressure_cells=8,
        junctions_below_required=["10", "40"],
        pipes_above_velocity_limit=["pipe_x"],
    )
    assert a.has_negative_pressure is True
    assert a.pressure_meets_required is False
    assert a.velocities_within_limit is False

    a = HydraulicAssessment()
    assert a.has_negative_pressure is False
    assert a.pressure_meets_required is True
    assert a.velocities_within_limit is True


def test_adapter_exposes_assess_hydraulics():
    """WaterAdapter exposes assess_hydraulics delegating to the module."""
    assert WNTR_AVAILABLE is (wntr is not None)
    adapter = WaterAdapter()
    assert hasattr(adapter, "assess_hydraulics")
    assert callable(adapter.assess_hydraulics)


@pytest.fixture
def net3_path() -> str:
    """Resolve the bundled Net3.inp relative to the installed WNTR package."""
    import os

    return os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )


# ---------------------------------------------------------------------------
# WaterAdapter.run_hydraulics integration
# ---------------------------------------------------------------------------


@pytest.mark.skipif(wntr is None, reason="WNTR not installed")
def test_run_hydraulics_runs_simulator_and_stores_results(net3_path):
    """run_hydraulics runs WNTRSimulator and stores the results."""
    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(net3_path)

    assessment = adapter.run_hydraulics(wn)

    assert assessment is adapter.get_hydraulic_assessment()
    assert assessment.has_negative_pressure is True
    assert assessment.negative_pressure_cells == 8
    assert assessment.negative_pressure_nodes == ["10"]
    assert assessment.min_pressure_m == pytest.approx(-0.6587, abs=1e-3)
    assert assessment.max_pressure_m == pytest.approx(93.3470, abs=1e-3)
    assert assessment.simulation_timesteps == 169
    assert assessment.nodes_assessed == 92


@pytest.mark.skipif(wntr is None, reason="WNTR not installed")
def test_assess_hydraulics_uses_stored_results(net3_path):
    """assess_hydraulics() with no arguments uses the stored network/results."""
    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(net3_path)
    adapter.run_hydraulics(wn)

    assessment = adapter.assess_hydraulics()
    assert assessment.has_negative_pressure is True
    assert assessment.negative_pressure_nodes == ["10"]


@pytest.mark.skipif(wntr is None, reason="WNTR not installed")
def test_assess_hydraulics_raises_without_stored_results():
    """assess_hydraulics() raises when no simulation has been run."""
    adapter = WaterAdapter()
    with pytest.raises(Exception, match="No solved network available"):
        adapter.assess_hydraulics()


@pytest.mark.skipif(wntr is None, reason="WNTR not installed")
def test_get_hydraulic_assessment_returns_none_before_run():
    """get_hydraulic_assessment returns None before run_hydraulics."""
    adapter = WaterAdapter()
    assert adapter.get_hydraulic_assessment() is None


@pytest.mark.skipif(wntr is None, reason="WNTR not installed")
def test_run_hydraulics_stores_assessment_on_adapter(net3_path):
    """run_hydraulics stores the assessment accessible via the adapter."""
    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(net3_path)
    adapter.run_hydraulics(wn)

    assert adapter._last_wn is wn
    assert adapter._last_results is not None
    assert adapter._last_assessment is not None
    assert adapter._last_assessment.min_pressure_m == pytest.approx(
        -0.6587, abs=1e-3
    )
