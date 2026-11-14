"""Tests for metrics/monte_carlo.py.

Deterministic (fixed seed). Verifies reproducibility, confidence-interval
properties, standard-deviation behaviour, input validation and the
constant-availability known-answer case.
"""

from __future__ import annotations

import pytest

from inframesh.metrics.monte_carlo import MonteCarloResilience, MonteCarloResilienceResult, Z_95
from inframesh.metrics.service_curve import ServiceCurve


def _constant_curve(seed: int, availability: float = 1.0) -> ServiceCurve:
    """Deterministic curve ignoring the seed: constant availability."""
    curve = ServiceCurve(service_id="s:const", baseline_availability=availability)
    curve.add_point(0.0, availability)
    curve.add_point(1000.0, availability)
    return curve


def _step_drop_curve(seed: int) -> ServiceCurve:
    """Deterministic curve using the seed to vary the disruption depth."""
    depth = 0.2 + (seed % 5) * 0.1  # 0.2, 0.3, 0.4, 0.5, 0.6 repeating
    curve = ServiceCurve(service_id="s:step", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(100.0, 1.0 - depth)
    curve.add_point(200.0, 1.0 - depth)
    curve.add_point(1000.0, 1.0)
    return curve


# ---------------------------------------------------------------------------
# Known-answer: constant full availability
# ---------------------------------------------------------------------------


def test_constant_full_availability():
    """Availability 1.0 throughout: score 1.0, loss 0, zero std, point CI."""
    mc = MonteCarloResilience(
        curve_factory=lambda s: _constant_curve(s, 1.0),
        n_trials=20,
        seed=7,
        horizon_seconds=1000.0,
    )
    result = mc.run()

    assert result.n_trials == 20
    assert result.seed == 7
    assert result.mean_resilience_score == pytest.approx(1.0)
    assert result.std_resilience_score == pytest.approx(0.0)
    assert result.mean_total_service_loss == pytest.approx(0.0)
    assert result.std_total_service_loss == pytest.approx(0.0)
    assert result.mean_resilience_integral == pytest.approx(1000.0)
    assert result.std_resilience_integral == pytest.approx(0.0)
    # 95% CI collapses to a point when std is 0.
    assert result.ci_95_resilience_score == pytest.approx((1.0, 1.0))
    assert result.ci_95_total_service_loss == pytest.approx((0.0, 0.0))
    assert len(result.per_trial_scores) == 20


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


def test_same_seed_reproduces_exact_results():
    """Two runs with the same seed produce identical aggregates."""
    r1 = MonteCarloResilience(
        curve_factory=_step_drop_curve, n_trials=10, seed=123
    ).run()
    r2 = MonteCarloResilience(
        curve_factory=_step_drop_curve, n_trials=10, seed=123
    ).run()

    assert r1.mean_resilience_score == r2.mean_resilience_score
    assert r1.std_resilience_score == r2.std_resilience_score
    assert r1.per_trial_scores == r2.per_trial_scores
    assert r1.ci_95_resilience_score == r2.ci_95_resilience_score


def test_different_seed_may_change_results():
    """A different seed is allowed to change the per-trial sequence."""
    r1 = MonteCarloResilience(
        curve_factory=_step_drop_curve, n_trials=10, seed=1
    ).run()
    r2 = MonteCarloResilience(
        curve_factory=_step_drop_curve, n_trials=10, seed=2
    ).run()

    # The per-trial sequences are derived from different seeds; they need
    # not be equal (and typically differ). Only assert they are well-formed.
    assert len(r1.per_trial_scores) == 10
    assert len(r2.per_trial_scores) == 10


# ---------------------------------------------------------------------------
# Confidence interval properties
# ---------------------------------------------------------------------------


def test_ci_contains_mean():
    """The 95% CI lower <= mean <= upper for score, loss and integral."""
    mc = MonteCarloResilience(
        curve_factory=_step_drop_curve, n_trials=30, seed=5
    )
    result = mc.run()

    lo, hi = result.ci_95_resilience_score
    assert lo <= result.mean_resilience_score <= hi
    lo, hi = result.ci_95_total_service_loss
    assert lo <= result.mean_total_service_loss <= hi
    lo, hi = result.ci_95_resilience_integral
    assert lo <= result.mean_resilience_integral <= hi


def test_ci_width_shrinks_with_more_trials():
    """CI width decreases as the number of trials increases (same curve)."""
    def wide_curve(seed: int) -> ServiceCurve:
        # Two alternating depths so std > 0.
        depth = 0.5 if seed % 2 == 0 else 0.1
        curve = ServiceCurve(service_id="s:wide", baseline_availability=1.0)
        curve.add_point(0.0, 1.0)
        curve.add_point(100.0, 1.0 - depth)
        curve.add_point(1000.0, 1.0)
        return curve

    small = MonteCarloResilience(wide_curve, n_trials=5, seed=9).run()
    large = MonteCarloResilience(wide_curve, n_trials=200, seed=9).run()

    small_width = small.ci_95_resilience_score[1] - small.ci_95_resilience_score[0]
    large_width = large.ci_95_resilience_score[1] - large.ci_95_resilience_score[0]
    assert large_width < small_width


# ---------------------------------------------------------------------------
# Standard deviation for single trial
# ---------------------------------------------------------------------------


def test_single_trial_zero_std():
    """With one trial, std is 0 and CI is a point at the trial value."""
    mc = MonteCarloResilience(
        curve_factory=lambda s: _step_drop_curve(s), n_trials=1, seed=3
    )
    result = mc.run()

    assert result.n_trials == 1
    assert result.std_resilience_score == pytest.approx(0.0)
    assert result.std_total_service_loss == pytest.approx(0.0)
    assert result.std_resilience_integral == pytest.approx(0.0)
    assert result.ci_95_resilience_score == pytest.approx(
        (result.mean_resilience_score, result.mean_resilience_score)
    )


# ---------------------------------------------------------------------------
# Score bounds
# ---------------------------------------------------------------------------


def test_all_scores_in_unit_interval():
    """Every per-trial resilience score lies in [0, 1]."""
    mc = MonteCarloResilience(
        curve_factory=_step_drop_curve, n_trials=25, seed=11
    )
    result = mc.run()

    assert all(0.0 <= s <= 1.0 for s in result.per_trial_scores)
    assert 0.0 <= result.mean_resilience_score <= 1.0


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


def test_n_trials_must_be_positive():
    with pytest.raises(ValueError, match="n_trials must be positive"):
        MonteCarloResilience(_constant_curve, n_trials=0, seed=1)
    with pytest.raises(ValueError, match="n_trials must be positive"):
        MonteCarloResilience(_constant_curve, n_trials=-3, seed=1)


def test_horizon_must_be_positive():
    with pytest.raises(ValueError, match="horizon_seconds must be positive"):
        MonteCarloResilience(
            _constant_curve, n_trials=5, horizon_seconds=0, seed=1
        )


def test_baseline_availability_in_unit_interval():
    with pytest.raises(
        ValueError, match=r"baseline_availability must be in \[0, 1\]"
    ):
        MonteCarloResilience(
            _constant_curve, n_trials=5, baseline_availability=1.5, seed=1
        )


# ---------------------------------------------------------------------------
# Module constant
# ---------------------------------------------------------------------------


def test_z_95_value():
    """The 95% critical value is the standard normal approximation."""
    assert Z_95 == pytest.approx(1.959963984540054)


def test_result_is_dataclass():
    """MonteCarloResilienceResult is a dataclass with the expected fields."""
    result = MonteCarloResilienceResult(
        n_trials=3,
        seed=1,
        mean_resilience_score=0.8,
        std_resilience_score=0.1,
        mean_total_service_loss=50.0,
        std_total_service_loss=10.0,
        mean_resilience_integral=950.0,
        std_resilience_integral=20.0,
        ci_95_resilience_score=(0.6, 1.0),
        ci_95_total_service_loss=(30.0, 70.0),
        ci_95_resilience_integral=(910.0, 990.0),
    )
    assert result.n_trials == 3
    assert result.mean_resilience_score == pytest.approx(0.8)
