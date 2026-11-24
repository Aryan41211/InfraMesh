"""Solver-backed integration tests for experiments/power_water/uncertainty.py.

These tests run the actual power->water experiment with Monte Carlo
sampling to validate uncertainty quantification end to end. They are slow
because each trial requires a full solver-backed experiment run.
"""

from __future__ import annotations

import math

import pytest

from inframesh.experiments.power_water.uncertainty import run_uncertainty_quantification

pytestmark = [
    pytest.mark.subprocess_isolated(timeout=120),
    pytest.mark.slow,
]


def test_uncertainty_quantification_solver_backed():
    """Monte Carlo uncertainty quantification runs end to end with actual
    solvers.

    Runs 3 trials (each a full solver-backed experiment) and verifies
    that statistical outputs are well-formed and within [0, 1].
    """
    result = run_uncertainty_quantification(n_trials=3, master_seed=42)

    # Well-formed outputs.
    assert result.n_trials == 3
    assert result.master_seed == 42
    assert len(result.per_trial_resilience) == 3
    assert len(result.per_trial_parameters) == 3

    # All resilience scores in [0, 1].
    for r in result.per_trial_resilience:
        assert 0.0 <= r <= 1.0

    # Summary statistics in [0, 1].
    assert 0.0 <= result.mean_water_resilience <= 1.0
    assert 0.0 <= result.median_water_resilience <= 1.0
    assert 0.0 <= result.min_water_resilience <= 1.0
    assert 0.0 <= result.max_water_resilience <= 1.0
    assert result.min_water_resilience <= result.mean_water_resilience <= result.max_water_resilience
    assert result.min_water_resilience <= result.median_water_resilience <= result.max_water_resilience

    # Standard deviation non-negative and finite.
    assert result.std_water_resilience >= 0.0
    assert math.isfinite(result.std_water_resilience)

    # Quantiles ordered.
    assert (
        result.q5_water_resilience
        <= result.q25_water_resilience
        <= result.q75_water_resilience
        <= result.q95_water_resilience
    )

    # CI contains mean.
    lo, hi = result.ci_95_water_resilience
    assert lo <= result.mean_water_resilience <= hi

    # Probabilities in [0, 1].
    assert 0.0 <= result.probability_below_0_5 <= 1.0
    assert 0.0 <= result.probability_below_0_9 <= 1.0

    # Reproducibility: same seed produces same results (within float64
    # epsilon due to WNTR solver accumulation).
    result2 = run_uncertainty_quantification(n_trials=3, master_seed=42)
    for r1, r2 in zip(result.per_trial_resilience, result2.per_trial_resilience):
        assert r1 == pytest.approx(r2, abs=1e-12)
    assert result.mean_water_resilience == pytest.approx(
        result2.mean_water_resilience, abs=1e-12
    )
