"""Independent power-flow verification for IEEE 30-bus.

This test verifies the pandapower IEEE 30-bus power-flow results through:

1. Power flow convergence check.
2. Voltage magnitude bounds (0.90-1.10 pu).
3. Reproducibility across independent runs.
4. Line ratings not being placeholder values.
5. Power balance: total generation = load + losses (computed independently
   from raw solver results).
"""

from __future__ import annotations

import pandapower as pp
import pandapower.networks as pn
import pytest


def test_ieee30_power_flow_converges():
    """Verify the IEEE 30-bus power flow converges."""
    net = pn.case30()
    pp.runpp(net)
    assert net.converged, "Power flow did not converge"


def test_ieee30_voltage_limits():
    """Verify all bus voltages are within 0.90-1.10 pu band."""
    net = pn.case30()
    pp.runpp(net)
    assert net.converged

    vm_pu = net.res_bus["vm_pu"]
    min_v = float(vm_pu.min())
    max_v = float(vm_pu.max())

    assert min_v >= 0.90, f"Minimum voltage {min_v:.4f} pu below 0.90"
    assert max_v <= 1.10, f"Maximum voltage {max_v:.4f} pu above 1.10"
    print(f"  Voltage range: {min_v:.4f} - {max_v:.4f} pu")


def test_ieee30_power_flow_reproducible():
    """Verify power flow is reproducible across independent runs.

    Two independent runs of pp.runpp() on the same case30() network
    should produce identical results.
    """
    results = []
    for _ in range(2):
        net = pn.case30()
        pp.runpp(net)
        assert net.converged
        results.append({
            "vm": net.res_bus["vm_pu"].to_numpy().copy(),
            "p_from": net.res_line["p_from_mw"].to_numpy().copy(),
            "p_to": net.res_line["p_to_mw"].to_numpy().copy(),
        })

    vm_match = all(abs(a - b) < 1e-10
                   for a, b in zip(results[0]["vm"], results[1]["vm"]))
    p_from_match = all(abs(a - b) < 1e-10
                       for a, b in zip(results[0]["p_from"], results[1]["p_from"]))
    p_to_match = all(abs(a - b) < 1e-10
                     for a, b in zip(results[0]["p_to"], results[1]["p_to"]))
    assert vm_match, "Voltage magnitudes not reproducible across runs"
    assert p_from_match, "Line from-power not reproducible across runs"
    assert p_to_match, "Line to-power not reproducible across runs"


def test_ieee30_line_ratings_not_placeholder():
    """Verify line ratings are not placeholder 99999.0 kA values.

    Previous versions of pandapower used 99999.0 as a placeholder for
    max_i_ka, making thermal loading assessment meaningless. Verify
    that the installed pandapower version uses realistic ratings.
    """
    net = pn.case30()
    max_i_ka = net.line["max_i_ka"].to_numpy()
    all_placeholder = all(abs(v - 99999.0) < 1.0 for v in max_i_ka)
    assert not all_placeholder, (
        "All line ratings are 99999.0 kA placeholder - "
        "thermal loading assessment is not physically meaningful"
    )
    realistic_count = sum(1 for v in max_i_ka if abs(v - 99999.0) > 1.0)
    assert realistic_count > 0, "No lines have realistic current ratings"
    print(f"  Lines with realistic ratings: {realistic_count}/{len(max_i_ka)}")
    print(f"  Rating range: {max_i_ka.min():.4f} - {max_i_ka.max():.4f} kA")


def test_ieee30_power_balance():
    """Verify power balance: total generation = total load + losses.

    Uses raw solver outputs to independently compute the balance:
    - Generation: sum of gen p_mw + ext_grid p_mw
    - Load: sum of load p_mw
    - Losses: sum of line pl_mw + trafo pl_mw
    """
    net = pn.case30()
    pp.runpp(net)
    assert net.converged

    gen_mw = float(net.res_gen["p_mw"].to_numpy().sum())
    slack_mw = float(net.res_ext_grid["p_mw"].to_numpy().sum())
    total_gen_mw = gen_mw + slack_mw
    load_mw = float(net.load["p_mw"].to_numpy().sum())
    line_losses_mw = float(net.res_line["pl_mw"].to_numpy().sum())
    trafo_losses_mw = float(net.res_trafo["pl_mw"].to_numpy().sum())
    total_losses_mw = line_losses_mw + trafo_losses_mw

    imbalance = total_gen_mw - load_mw - total_losses_mw
    assert abs(imbalance) < 0.01, (
        f"Power balance error {imbalance:.4f} MW exceeds tolerance. "
        f"Generation={total_gen_mw:.4f}, Load={load_mw:.4f}, Losses={total_losses_mw:.4f}"
    )


if __name__ == "__main__":
    test_ieee30_power_flow_converges()
    test_ieee30_voltage_limits()
    test_ieee30_power_flow_reproducible()
    test_ieee30_line_ratings_not_placeholder()
    test_ieee30_power_balance()
    print("\nAll power flow verification tests passed!")
