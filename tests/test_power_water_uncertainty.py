"""Fast unit tests for experiments/power_water/uncertainty.py.

These tests do not run the full solver-backed experiment. They verify
the structure, parameter sampling, and statistical calculations of the
uncertainty quantification module.
"""

from __future__ import annotations

from experiments.power_water.uncertainty import (
    UNCERTAIN_PARAMETERS,
    _quantile,
    _sample_parameters,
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
