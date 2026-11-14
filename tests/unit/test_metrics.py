"""Tests for metrics/ module: service curves, resilience, T90, deficit,
and sensitivity.

Tests verify:
* Service curve construction, interpolation, and threshold duration
* Resilience integral and score computation
* T90 recovery time with dwell
* Deficit computation (max, average, cumulative)
* One-at-a-time sensitivity analysis
* Determinism and reproducibility
"""

from __future__ import annotations

import pytest

from inframesh.metrics.service_curve import ServiceCurve, ServiceCurvePoint
from inframesh.metrics.resilience import ResilienceMetrics, ResilienceResult
from inframesh.metrics.t90 import compute_t90
from inframesh.metrics.deficit import DeficitMetrics
from inframesh.metrics.sensitivity import (
    SensitivityAnalysis,
    SensitivityResult,
    SensitivityAnalyzer,
)


# ---------------------------------------------------------------------------
# Service curve tests
# ---------------------------------------------------------------------------


def test_service_curve_creation():
    """Create a service curve with points."""
    curve = ServiceCurve(
        service_id="service:p1",
        baseline_availability=1.0,
    )
    curve.add_point(0.0, 1.0)
    curve.add_point(300.0, 0.3)
    curve.add_point(600.0, 1.0)

    assert curve.service_id == "service:p1"
    assert len(curve.points) == 3
    assert curve.baseline_availability == 1.0


def test_service_curve_availability_at():
    """Interpolate availability at arbitrary times."""
    curve = ServiceCurve(service_id="s:1")
    curve.add_point(0.0, 1.0)
    curve.add_point(100.0, 0.5)
    curve.add_point(200.0, 1.0)

    assert curve.availability_at(0.0) == 1.0
    assert curve.availability_at(50.0) == pytest.approx(0.75)  # midpoint
    assert curve.availability_at(100.0) == 0.5
    assert curve.availability_at(150.0) == pytest.approx(0.75)
    assert curve.availability_at(200.0) == 1.0
    assert curve.availability_at(300.0) == 1.0  # after last point


def test_service_curve_min_availability():
    """Minimum availability on the curve."""
    curve = ServiceCurve(service_id="s:1")
    curve.add_point(0.0, 1.0)
    curve.add_point(100.0, 0.2)
    curve.add_point(200.0, 0.8)

    assert curve.min_availability() == 0.2


def test_service_curve_duration_below_threshold():
    """Total time below a threshold."""
    curve = ServiceCurve(service_id="s:1")
    curve.add_point(0.0, 1.0)
    curve.add_point(100.0, 0.3)  # below 0.5
    curve.add_point(200.0, 0.8)  # above 0.5

    # Segment 0-100: 1.0 to 0.3, crosses 0.5 at t = 0 + (1-0.5)/(1-0.3)*100 = 71.43
    # Below from 71.43 to 100 = 28.57
    # Segment 100-200: 0.3 to 0.8, crosses 0.5 at t = 100 + (0.5-0.3)/(0.8-0.3)*100 = 140
    # Below from 100 to 140 = 40
    # Total: 28.57 + 40 = 68.57
    duration = curve.duration_below_threshold(0.5)
    assert duration == pytest.approx(68.57, rel=0.01)


def test_service_curve_unsorted_points_raises():
    """Unsorted points raise ValueError."""
    with pytest.raises(ValueError, match="sorted by time"):
        ServiceCurve(
            service_id="s:1",
            points=[
                ServiceCurvePoint(simulation_time=100.0, availability=0.5),
                ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ],
        )


def test_service_curve_invalid_availability_raises():
    """Availability outside [0,1] raises ValueError."""
    with pytest.raises(ValueError, match="availability must be in"):
        ServiceCurvePoint(simulation_time=0.0, availability=1.5)


# ---------------------------------------------------------------------------
# Resilience metrics tests
# ---------------------------------------------------------------------------


def test_resilience_constant_availability():
    """Constant availability at baseline: no loss, score = 1.0."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(1000.0, 1.0)

    metrics = ResilienceMetrics()
    result = metrics.compute(curve, horizon_seconds=1000.0)

    assert result.resilience_integral == 1000.0
    assert result.total_service_loss == 0.0
    assert result.average_availability == 1.0
    assert result.resilience_score == 1.0


def test_resilience_full_loss():
    """Availability at 0 for whole horizon: score = 0.0."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 0.0)
    curve.add_point(1000.0, 0.0)

    metrics = ResilienceMetrics()
    result = metrics.compute(curve, horizon_seconds=1000.0)

    assert result.resilience_integral == 0.0
    assert result.total_service_loss == 1000.0
    assert result.average_availability == 0.0
    assert result.resilience_score == 0.0


def test_resilience_partial_loss():
    """Partial loss: score between 0 and 1."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(500.0, 0.5)
    curve.add_point(1000.0, 1.0)

    metrics = ResilienceMetrics()
    result = metrics.compute(curve, horizon_seconds=1000.0)

    # Integral: 0-500: avg(1, 0.5)*500 = 375; 500-1000: avg(0.5, 1)*500 = 375; total = 750
    assert result.resilience_integral == pytest.approx(750.0)
    # Loss: baseline(1.0)*horizon(1000) - integral(750) = 250
    assert result.total_service_loss == pytest.approx(250.0)
    assert result.resilience_score == pytest.approx(0.75)


def test_resilience_score_normalises_by_baseline():
    """Score uses baseline*horizon as max loss, not horizon alone."""
    curve = ServiceCurve(service_id="s:baseline", baseline_availability=0.8)
    curve.add_point(0.0, 0.0)
    curve.add_point(1000.0, 0.0)

    result = ResilienceMetrics(baseline_availability=0.8).compute(
        curve, horizon_seconds=1000.0
    )

    # Total loss relative to a 0.8 baseline is 800 service-seconds.
    assert result.total_service_loss == pytest.approx(800.0)
    assert result.baseline_availability == 0.8
    assert result.resilience_score == pytest.approx(0.0)


def test_resilience_score_half_loss_with_non_unit_baseline():
    """Half of a non-unit baseline lost yields a score of 0.5."""
    curve = ServiceCurve(service_id="s:baseline", baseline_availability=0.8)
    curve.add_point(0.0, 0.4)
    curve.add_point(1000.0, 0.4)

    result = ResilienceMetrics(baseline_availability=0.8).compute(
        curve, horizon_seconds=1000.0
    )

    assert result.total_service_loss == pytest.approx(400.0)
    assert result.resilience_score == pytest.approx(0.5)


def test_resilience_result_hashable():
    """ResilienceResult can be model-hashed."""
    from inframesh.domain.serialization import model_hash

    result = ResilienceResult(
        service_id="s:1",
        resilience_integral=750.0,
        total_service_loss=500.0,
        average_availability=0.75,
        min_availability=0.5,
        horizon_seconds=1000.0,
    )
    h = model_hash(result)
    assert len(h) == 64


# ---------------------------------------------------------------------------
# T90 tests
# ---------------------------------------------------------------------------


def test_t90_simple_recovery():
    """T90 when service crosses 90% threshold."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(100.0, 0.3)  # disruption
    curve.add_point(500.0, 1.0)  # recovers

    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0)

    # Crosses 0.9 on the way up from 0.3 to 1.0 between t=100 and t=500
    # Linear: 0.3 + frac * 0.7 = 0.9 => frac = 0.857 => t = 100 + 0.857*400 = 442.86
    assert result.recovered is True
    assert result.t90_seconds == pytest.approx(442.86, rel=0.01)


def test_t90_with_dwell():
    """T90 requires service to remain at threshold for dwell period."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(100.0, 0.3)
    curve.add_point(500.0, 1.0)
    curve.add_point(600.0, 0.3)  # drops again

    # Without dwell: T90 = 442.86
    result_no_dwell = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0)
    assert result_no_dwell.recovered is True

    # With dwell of 200s: need to stay >= 0.9 from T90 to T90+200
    # But service drops at t=600, so if T90 = 442.86, dwell_end = 642.86 > 600
    # Service drops below 0.9 at t=600, so T90 with dwell should be None
    result_with_dwell = compute_t90(
        curve, threshold_fraction=0.9, dwell_seconds=200.0
    )
    assert result_with_dwell.recovered is False


def test_t90_not_recovered():
    """T90 is None when service never reaches threshold."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(1000.0, 0.5)  # never reaches 0.9

    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0)
    assert result.recovered is False
    assert result.t90_seconds is None


# ---------------------------------------------------------------------------
# Deficit metrics tests
# ---------------------------------------------------------------------------


def test_deficit_no_loss():
    """No deficit when availability stays at baseline."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(1000.0, 1.0)

    metrics = DeficitMetrics()
    result = metrics.compute(curve, horizon_seconds=1000.0)

    assert result.max_deficit == 0.0
    assert result.average_deficit == 0.0
    assert result.cumulative_deficit == 0.0


def test_deficit_with_loss():
    """Deficit computation with partial loss."""
    curve = ServiceCurve(service_id="s:1", baseline_availability=1.0)
    curve.add_point(0.0, 1.0)
    curve.add_point(500.0, 0.5)
    curve.add_point(1000.0, 1.0)

    metrics = DeficitMetrics()
    result = metrics.compute(curve, horizon_seconds=1000.0)

    assert result.max_deficit == 0.5
    # Cumulative: 0-500: avg(0, 0.5)*500 = 125; 500-1000: avg(0.5, 0)*500 = 125; total = 250
    assert result.cumulative_deficit == pytest.approx(250.0)
    assert result.average_deficit == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# Sensitivity analysis tests
# ---------------------------------------------------------------------------


def test_sensitivity_analyzer_linear():
    """Sensitivity analysis on a linear metric function."""
    def metric_fn(params):
        return params["a"] * 2.0 + params["b"]

    analyzer = SensitivityAnalyzer(
        metric_fn=metric_fn,
        base_params={"a": 10.0, "b": 5.0},
        perturbation=0.1,
    )
    analysis = analyzer.analyze(metric_name="test_metric")

    assert analysis.metric_name == "test_metric"
    assert len(analysis.results) == 2

    # Base metric: 10*2 + 5 = 25
    assert analysis.results[0].base_metric == 25.0

    # Parameter 'a': test_value = 11, metric = 11*2 + 5 = 27
    # Sensitivity = (27-25)/(11-10) = 2.0
    a_result = [r for r in analysis.results if r.parameter_name == "a"][0]
    assert a_result.test_value == 11.0
    assert a_result.test_metric == 27.0
    assert a_result.sensitivity == 2.0


def test_sensitivity_most_sensitive_parameter():
    """Most sensitive parameter has largest normalized sensitivity."""
    def metric_fn(params):
        return params["a"] * 10.0 + params["b"] * 0.1

    analyzer = SensitivityAnalyzer(
        metric_fn=metric_fn,
        base_params={"a": 1.0, "b": 100.0},
        perturbation=0.1,
    )
    analysis = analyzer.analyze()

    # 'a' has much larger impact (10x multiplier) than 'b' (0.1x)
    assert analysis.most_sensitive_parameter == "a"


def test_sensitivity_result_hashable():
    """SensitivityResult can be model-hashed."""
    from inframesh.domain.serialization import model_hash

    result = SensitivityResult(
        parameter_name="a",
        base_value=10.0,
        test_value=11.0,
        base_metric=25.0,
        test_metric=27.0,
    )
    h = model_hash(result)
    assert len(h) == 64


def test_sensitivity_analysis_hash():
    """SensitivityAnalysis can be model-hashed."""

    analysis = SensitivityAnalysis(metric_name="test")
    h = analysis.sensitivity_hash()
    assert len(h) == 64
