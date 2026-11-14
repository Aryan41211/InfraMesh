"""Numerical regression tests for the power and water solver baselines.

These tests encode the audited behaviour of the two feasibility fixtures so
that a future solver/version change cannot silently reintroduce the
mis-readings corrected in the post-release audit:

* IEEE 30-bus (pandapower): the 1.082 pu maximum voltage is the intentional
  generator set-point at bus 10, not a solver anomaly. Line current ratings
  are the literal placeholder ``99999.0`` kA, so ``loading_percent`` is not a
  physically meaningful utilisation figure and actual currents are asserted
  instead.
* WNTR Net3: the only sub-atmospheric pressures are 8 observations on the
  single zero-demand pump-suction node ``10``. This is structural, not a
  demand-driven deficit, and it survives a pressure-dependent-demand (PDD)
  re-run. Pressure is gauge head in metres (``head = pressure + elevation``).

The solvers are optional dependencies: each test skips when its solver is not
installed. The WNTR Net3 fixture path is resolved relative to the installed
package so the tests run on any OS.
"""

from __future__ import annotations

import os
import warnings

import pytest

try:  # optional solver dependency
    import pandapower as pp
    import pandapower.networks as pn
except ImportError:  # pragma: no cover - exercised only without pandapower
    pp = None
    pn = None

try:  # optional solver dependency
    import wntr
    import wntr.network
    import wntr.sim
except ImportError:  # pragma: no cover - exercised only without WNTR
    wntr = None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ieee30_net():
    """Solved IEEE 30-bus network (pandapower built-in feasibility fixture)."""
    if pn is None:
        pytest.skip("pandapower not installed")
    net = pn.case_ieee30()
    pp.runpp(net)
    return net


def _net3_path() -> str:
    return os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )


@pytest.fixture(scope="module")
def net3_run():
    """Solved Net3 model and results (WNTR bundled feasibility fixture)."""
    if wntr is None:
        pytest.skip("WNTR not installed")
    wn = wntr.network.WaterNetworkModel(_net3_path())
    return wn, wntr.sim.WNTRSimulator(wn).run_sim()


# ---------------------------------------------------------------------------
# IEEE 30-bus power flow
# ---------------------------------------------------------------------------


def test_ieee30_converges_with_30_buses(ieee30_net):
    assert bool(ieee30_net.converged)
    assert len(ieee30_net.bus) == 30


def test_ieee30_max_voltage_is_generator_setpoint(ieee30_net):
    """The 1.082 pu maximum is the bus-10 PV set-point, not an anomaly."""
    vm = ieee30_net.res_bus.vm_pu
    assert vm.max() == pytest.approx(1.082, abs=1e-6)
    assert int(vm.idxmax()) == 10

    setpoints = dict(zip(ieee30_net.gen.bus.astype(int), ieee30_net.gen.vm_pu))
    assert setpoints[10] == pytest.approx(1.082)
    # A PV bus holds its set-point exactly.
    assert vm.loc[10] == pytest.approx(setpoints[10], abs=1e-6)


def test_ieee30_voltage_bands(ieee30_net):
    """No bus violates the +/-10% band; five exceed 1.05 pu under +/-5%."""
    vm = ieee30_net.res_bus.vm_pu
    assert sorted(vm[vm > 1.05].index.tolist()) == [0, 8, 10, 11, 12]
    assert vm[vm < 0.95].empty
    assert vm.min() == pytest.approx(0.9922, abs=1e-3)
    assert vm.min() >= 0.9
    assert vm.max() <= 1.1


def test_ieee30_line_ratings_are_placeholders(ieee30_net):
    """Line loading is meaningless: every rating is a 99999.0 kA placeholder."""
    net = ieee30_net
    assert (net.line.max_i_ka == 99999.0).all()
    # Therefore loading_percent is vanishingly small rather than a real
    # utilisation figure; report actual current instead.
    assert net.res_line.loading_percent.max() < 0.01
    assert net.res_line.i_ka.max() == pytest.approx(0.7223, abs=1e-3)
    # Transformer loading is meaningful and remains under 50%.
    assert net.res_trafo.loading_percent.max() == pytest.approx(45.9189, abs=1e-2)


def test_ieee30_power_balance(ieee30_net):
    """Generation equals load plus line/transformer losses."""
    net = ieee30_net
    load = net.load.p_mw.sum()
    losses = net.res_line.pl_mw.sum() + net.res_trafo.pl_mw.sum()
    generation = net.res_gen.p_mw.sum() + net.res_ext_grid.p_mw.sum()
    assert load == pytest.approx(283.4)
    assert generation == pytest.approx(load + losses, abs=1e-3)


# ---------------------------------------------------------------------------
# WNTR Net3 extended-period hydraulics
# ---------------------------------------------------------------------------


def test_net3_topology(net3_run):
    wn, _ = net3_run
    assert len(wn.junction_name_list) == 92
    assert len(wn.pipe_name_list) == 117
    assert len(wn.pump_name_list) == 2
    assert len(wn.reservoir_name_list) == 2
    assert len(wn.tank_name_list) == 3


def test_net3_pressure_orientation(net3_run):
    """Pressure is indexed by time (rows) and node (columns)."""
    _, res = net3_run
    pressure = res.node["pressure"]
    assert pressure.shape == (169, 97)
    assert list(pressure.index[:3]) == [0, 3600, 7200]
    assert int(pressure.index[-1]) == 604800
    assert "10" in pressure.columns


def test_net3_negative_pressure_scope(net3_run):
    """Eight observations on one node, not 169 nodes."""
    _, res = net3_run
    pressure = res.node["pressure"]
    negative = pressure < 0

    assert int(negative.sum().sum()) == 8
    assert int(negative.any(axis=0).sum()) == 1  # unique nodes
    assert pressure.columns[negative.any(axis=0)].tolist() == ["10"]
    assert pressure.index[negative.any(axis=1)].tolist() == [
        0,
        82800,
        169200,
        255600,
        342000,
        428400,
        514800,
        601200,
    ]
    assert pressure.min().min() == pytest.approx(-0.6587, abs=1e-3)


def test_net3_pressure_is_gauge_head_in_metres(net3_run):
    """``head = pressure + elevation`` identifies pressure as gauge head (m)."""
    wn, res = net3_run
    node = "10"
    elevation = wn.get_node(node).elevation
    assert elevation == pytest.approx(44.806, abs=1e-3)

    head = res.node["head"][node]
    pressure = res.node["pressure"][node]
    assert (head - (pressure + elevation)).abs().max() == pytest.approx(0.0, abs=1e-6)


def test_net3_node10_is_zero_demand_pump_suction(net3_run):
    """Node 10 is the suction side of Pump 10 with zero base demand."""
    wn, res = net3_run
    node = wn.get_node("10")
    assert node.base_demand == pytest.approx(0.0)

    links = {name: (link.start_node_name, link.end_node_name) for name, link in wn.links()}
    assert links["10"] == ("Lake", "10")
    assert links["101"] == ("10", "101")

    pressure = res.node["pressure"]["10"]
    assert pressure.min() == pytest.approx(-0.6587, abs=1e-3)


def test_net3_pdd_does_not_remove_structural_anomaly(net3_run):
    """A PDD re-run leaves the node-10 suction anomaly unchanged."""
    wn_model, _ = net3_run
    wn = wntr.network.WaterNetworkModel(_net3_path())
    wn.options.hydraulic.demand_model = "PDD"
    wn.options.hydraulic.minimum_pressure = 0.0
    wn.options.hydraulic.required_pressure = 20.0
    wn.options.hydraulic.pressure_exponent = 0.5

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        results = wntr.sim.WNTRSimulator(wn).run_sim()

    pressure = results.node["pressure"]
    negative = pressure < 0
    assert int(negative.sum().sum()) == 8
    assert pressure.columns[negative.any(axis=0)].tolist() == ["10"]
