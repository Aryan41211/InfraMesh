"""Solver-backed integration tests for experiments/power_water/sensitivity.py.

These tests run the actual power->water experiment with varied parameters
to validate the sensitivity analysis end to end. They are slow because
each parameter variation requires a full solver-backed experiment run
(pandapower + WNTR through the coordinator).
"""

from __future__ import annotations

import pytest

from inframesh.experiments.power_water.sensitivity import run_oat_sensitivity_analysis

pytestmark = [
    pytest.mark.subprocess_isolated(timeout=600),
    pytest.mark.slow,
]


def test_oat_sensitivity_solver_backed():
    """OAT sensitivity analysis runs end to end with the actual solvers.

    Runs the coupled experiment for the baseline and each parameter test
    value, computing sensitivity metrics. Verifies that:

    * Results are produced for all parameters.
    * Sensitivity values are finite.
    * Baseline water resilience is in [0, 1].
    * Ranking functions produce ordered output.
    """
    analysis = run_oat_sensitivity_analysis()

    # Results for all parameters.
    tested_params = {r.parameter_name for r in analysis.results}
    for param_name in analysis.baseline_config.__dataclass_fields__:
        if param_name in {
            "outage_time_seconds",
            "repair_time_seconds",
            "pump_efficiency",
            "motor_efficiency",
            "power_factor",
        }:
            assert param_name in tested_params, f"Missing results for {param_name}"

    # All sensitivities finite.
    import math

    for result in analysis.results:
        if result.sensitivity is not None:
            assert math.isfinite(result.sensitivity)
        if result.normalized_sensitivity is not None:
            assert math.isfinite(result.normalized_sensitivity)

    # Baseline water resilience in [0, 1].
    assert 0.0 <= analysis.results[0].base_water_resilience <= 1.0

    # Ranking produces ordered output.
    ranked_abs = analysis.rank_by_absolute_sensitivity()
    assert len(ranked_abs) == len(analysis.results)
    sens_values = [
        abs(r.sensitivity) if r.sensitivity is not None else 0.0
        for r in ranked_abs
    ]
    assert sens_values == sorted(sens_values, reverse=True)

    ranked_norm = analysis.rank_by_normalized_sensitivity()
    assert len(ranked_norm) == len(analysis.results)
    seen_none = False
    for result in ranked_norm:
        if result.normalized_sensitivity is None:
            seen_none = True
        else:
            assert not seen_none
