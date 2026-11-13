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

from adapters.water import WaterAdapter
from adapters.water.hydraulic_assessment import (
    HydraulicAssessment,
)
from adapters.water.water_adapter import WNTR_AVAILABLE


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
