"""Fast unit tests for experiments/power_water/uncertainty.py.

These tests do not run the full solver-backed experiment. They verify
the structure, parameter sampling, and statistical calculations of the
uncertainty quantification module.
"""

from __future__ import annotations

import pytest

from inframesh.experiments.power_water.uncertainty import (
    UNCERTAIN_PARAMETERS,
    _binom_cf_95_lower,
    _binom_cf_95_upper,
    _ci_95_student_t,
    _quantile,
    _sample_parameters,
    _t_95_critical,
    assess_convergence,
)


# ---------------------------------------------------------------------------
# Uncertain parameter specification tests
# ---------------------------------------------------------------------------


def test_uncertain_parameters_have_required_fields():
    """Every uncertain parameter spec has all required fields."""
    for name, spec in UNCERTAIN_PARAMETERS.items():
        assert spec.name
        assert spec.unit
        assert spec.baseline > 0 or spec.baseline == 0.0
        assert spec.min_value < spec.max_value
        assert spec.distribution == "uniform"
        assert spec.provenance
        assert spec.meaning


def test_uncertain_parameters_include_baseline_in_range():
    """The baseline value lies within [min_value, max_value] for each parameter."""
    for name, spec in UNCERTAIN_PARAMETERS.items():
        assert spec.min_value <= spec.baseline <= spec.max_value, (
            f"Baseline {spec.baseline} outside [{spec.min_value}, {spec.max_value}] "
            f"for {name}"
        )


def test_uncertain_parameters_provenance_documented():
    """Every uncertain parameter documents its provenance."""
    for name, spec in UNCERTAIN_PARAMETERS.items():
        assert spec.provenance


def test_uncertain_parameters_exclude_zero_sensitivity_params():
    """Pump efficiency, motor efficiency and power factor are NOT included
    as uncertain parameters because sensitivity analysis showed zero
    influence on water resilience."""
    assert "pump_efficiency" not in UNCERTAIN_PARAMETERS
    assert "motor_efficiency" not in UNCERTAIN_PARAMETERS
    assert "power_factor" not in UNCERTAIN_PARAMETERS


# ---------------------------------------------------------------------------
# Parameter sampling tests
# ---------------------------------------------------------------------------


def test_sample_parameters_in_range():
    """Sampled parameters fall within [min_value, max_value]."""
    rng = __import__("random").Random(42)
    for _ in range(20):
        sampled = _sample_parameters(rng)
        for name, value in sampled.items():
            spec = UNCERTAIN_PARAMETERS[name]
            assert spec.min_value <= value <= spec.max_value, (
                f"Sampled {name}={value} outside [{spec.min_value}, {spec.max_value}]"
            )


def test_sample_parameters_reproducible():
    """Same seed produces same samples."""
    rng1 = __import__("random").Random(123)
    rng2 = __import__("random").Random(123)
    s1 = _sample_parameters(rng1)
    s2 = _sample_parameters(rng2)
    assert s1 == s2


# ---------------------------------------------------------------------------
# Quantile calculation tests
# ---------------------------------------------------------------------------


def test_quantile_single_value():
    """Quantile of a single value returns that value."""
    assert _quantile([0.5], 0.5) == 0.5
    assert _quantile([0.5], 0.0) == 0.5
    assert _quantile([0.5], 1.0) == 0.5


def test_quantile_known_values():
    """Quantile calculation matches linear interpolation."""
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert _quantile(values, 0.0) == 1.0
    assert _quantile(values, 1.0) == 5.0
    assert _quantile(values, 0.5) == 3.0  # median
    assert _quantile(values, 0.25) == 2.0  # q1
    assert _quantile(values, 0.75) == 4.0  # q3


def test_quantile_even_count():
    """Quantile with even number of values."""
    values = [1.0, 2.0, 3.0, 4.0]
    assert _quantile(values, 0.5) == 2.5  # average of 2 and 3


def test_quantile_empty():
    """Quantile of empty list returns 0.0."""
    assert _quantile([], 0.5) == 0.0


# ---------------------------------------------------------------------------
# Student-t critical value tests
# ---------------------------------------------------------------------------


def test_t_95_critical_known_values():
    """Student-t critical values match published table entries."""
    assert _t_95_critical(1) == 12.706
    assert _t_95_critical(5) == 2.571
    assert _t_95_critical(10) == 2.228
    assert _t_95_critical(30) == 2.042
    assert _t_95_critical(100) == 1.984


def test_t_95_critical_converges_to_normal():
    """For large df, Student-t critical value approaches 1.960."""
    assert _t_95_critical(1000) == 1.962
    assert _t_95_critical(10000) == 1.959963984540054


# ---------------------------------------------------------------------------
# Binomial confidence interval tests
# ---------------------------------------------------------------------------


def test_binom_ci_zero_successes():
    """Zero successes gives lower bound 0 and upper bound > 0."""
    lo, hi = _binom_cf_95_lower(0, 10), _binom_cf_95_upper(0, 10)
    assert lo == 0.0
    # Upper bound = 1 - 0.05^(1/10) ≈ 0.259
    assert 0.0 < hi <= 1.0
    assert hi == pytest.approx(1.0 - 0.05 ** (1.0 / 10), rel=1e-6)


def test_binom_ci_all_successes():
    """All successes gives upper bound 1 and lower bound < 1."""
    lo, hi = _binom_cf_95_lower(10, 10), _binom_cf_95_upper(10, 10)
    assert hi == 1.0
    # Lower bound = 0.05^(1/10) ≈ 0.741
    assert 0.0 <= lo < 1.0
    assert lo == pytest.approx(0.05 ** (1.0 / 10), rel=1e-6)


def test_binom_ci_contains_proportion():
    """The Clopper-Pearson CI contains the observed proportion."""
    for successes in range(1, 10):
        n = 10
        phat = successes / n
        lo = _binom_cf_95_lower(successes, n)
        hi = _binom_cf_95_upper(successes, n)
        assert lo <= phat <= hi, (
            f"CI [{lo}, {hi}] does not contain {phat}"
        )


# ---------------------------------------------------------------------------
# Student-t confidence interval tests
# ---------------------------------------------------------------------------


def test_student_t_ci_contains_mean():
    """The Student-t CI contains the sample mean."""
    values = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    lo, hi = _ci_95_student_t(values)
    mean = sum(values) / len(values)
    assert lo <= mean <= hi


def test_student_t_ci_single_value():
    """Single value CI collapses to the value itself."""
    lo, hi = _ci_95_student_t([0.5])
    assert lo == 0.5 and hi == 0.5


def test_student_t_ci_empty():
    """Empty CI returns (0, 0)."""
    lo, hi = _ci_95_student_t([])
    assert lo == 0.0 and hi == 0.0


# ---------------------------------------------------------------------------
# Convergence assessment tests
# ---------------------------------------------------------------------------


def test_convergence_nested_subset():
    """Convergence points use nested subsets of trials."""
    resiliences = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    points = assess_convergence(resiliences, sample_sizes=[2, 5, 10])
    assert len(points) == 3
    assert points[0].n_trials == 2
    assert points[1].n_trials == 5
    assert points[2].n_trials == 10


def test_convergence_values_well_formed():
    """Convergence points have well-formed statistics."""
    resiliences = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    points = assess_convergence(resiliences, sample_sizes=[5, 10])
    for p in points:
        assert 0.0 <= p.mean <= 1.0
        assert p.std >= 0.0
        assert 0.0 <= p.q5 <= p.q95 <= 1.0
        assert 0.0 <= p.prob_below_0_9 <= 1.0


def test_convergence_skips_invalid_sizes():
    """Sample sizes larger than data or < 2 are skipped."""
    resiliences = [0.1, 0.2, 0.3]
    points = assess_convergence(resiliences, sample_sizes=[2, 5, 10])
    assert len(points) == 1
    assert points[0].n_trials == 2


# ---------------------------------------------------------------------------
# UncertaintyResult structure tests
# ---------------------------------------------------------------------------


def test_uncertainty_result_has_new_fields():
    """UncertaintyResult includes new statistical fields."""
    from inframesh.experiments.power_water.uncertainty import UncertaintyResult

    r = UncertaintyResult(
        n_trials=10,
        n_successful=10,
        n_failed=0,
        master_seed=42,
        mean_water_resilience=0.7,
        median_water_resilience=0.7,
        std_water_resilience=0.1,
        var_water_resilience=0.01,
        se_water_resilience=0.0316,
        min_water_resilience=0.5,
        max_water_resilience=0.9,
        q5_water_resilience=0.55,
        q25_water_resilience=0.65,
        q75_water_resilience=0.75,
        q95_water_resilience=0.85,
        iqr_water_resilience=0.1,
        ci_95_water_resilience=(0.6, 0.8),
        probability_below_0_5=0.0,
        probability_below_0_7=0.2,
        probability_below_0_9=0.8,
        ci_95_prob_below_0_5=(0.0, 0.0),
        ci_95_prob_below_0_7=(0.1, 0.4),
        ci_95_prob_below_0_9=(0.7, 0.9),
        baseline_resilience=0.6656,
        baseline_mean_service=0.6656,
        per_trial_resilience=[0.7] * 10,
        per_trial_parameters=[{"outage_time_seconds": 21600.0}] * 10,
        per_trial_success=[True] * 10,
    )
    assert r.n_trials == 10
    assert r.n_successful == 10
    assert r.n_failed == 0
    assert r.baseline_resilience == 0.6656
    assert r.baseline_mean_service == 0.6656
    assert r.var_water_resilience == 0.01
    assert r.iqr_water_resilience == 0.1

