"""Numerical validation tests for Phase 11 metrics (P11-E).

Tests mathematical properties, edge cases, zero-denominator handling,
and missing-value handling for resilience, deficit, T90, and service
curve metrics. No hypothesis is assumed true; these verify the metric
implementations behave per their documented definitions.
"""

from __future__ import annotations

import pytest

from inframesh.metrics.deficit import DeficitMetrics, DeficitResult
from inframesh.metrics.resilience import ResilienceMetrics, ResilienceResult
from inframesh.metrics.service_curve import ServiceCurve, ServiceCurvePoint
from inframesh.metrics.t90 import T90Result, compute_t90


# ---------------------------------------------------------------------------
# ServiceCurve
# ---------------------------------------------------------------------------


def test_service_curve_point_clamps_and_validates() -> None:
    """ServiceCurvePoint validates availability in [0, 1]."""
    p = ServiceCurvePoint(simulation_time=0.0, availability=0.5)
    assert p.availability == 0.5

    with pytest.raises(ValueError):
        ServiceCurvePoint(simulation_time=0.0, availability=-0.1)
    with pytest.raises(ValueError):
        ServiceCurvePoint(simulation_time=0.0, availability=1.1)


def test_service_curve_requires_sorted_points() -> None:
    """ServiceCurve requires points sorted by time."""
    with pytest.raises(ValueError):
        ServiceCurve(
            service_id="s",
            points=[
                ServiceCurvePoint(simulation_time=10.0, availability=1.0),
                ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ],
        )


def test_service_curve_baseline_validation() -> None:
    """ServiceCurve validates baseline_availability in [0, 1]."""
    with pytest.raises(ValueError):
        ServiceCurve(service_id="s", baseline_availability=1.5)


def test_service_curve_availability_at_bounds() -> None:
    """availability_at returns baseline before first point and last after last."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=100.0, availability=0.5),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    assert curve.availability_at(0.0) == 0.5  # before first point -> first point value
    assert curve.availability_at(300.0) == 1.0  # after last -> last point value
    assert curve.availability_at(150.0) == 0.75  # linear interpolation


def test_service_curve_min_availability() -> None:
    """min_availability returns the minimum point availability."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.2),
            ServiceCurvePoint(simulation_time=200.0, availability=0.8),
        ],
    )
    assert curve.min_availability() == 0.2


def test_service_curve_duration_below_threshold() -> None:
    """duration_below_threshold integrates time below a threshold."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.0),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
    )
    # Below 0.5 from t=100 to t=200 (crossing up at 150).
    # Segment 0->100: 1.0 to 0.0, crosses below at 50, so 50s below.
    # Segment 100->200: 0.0 to 1.0, below until 150, so 50s below.
    # Total = 100s below threshold 0.5.
    below = curve.duration_below_threshold(0.5)
    assert below == pytest.approx(100.0)


# ---------------------------------------------------------------------------
# Resilience
# ---------------------------------------------------------------------------


def test_resilience_no_points_is_baseline() -> None:
    """No points: constant baseline, zero loss, score 1.0."""
    curve = ServiceCurve(service_id="s", points=[], baseline_availability=1.0)
    result = ResilienceMetrics().compute(curve, horizon_seconds=3600.0)
    assert result.resilience_score == 1.0
    assert result.total_service_loss == 0.0
    assert result.average_availability == 1.0


def test_resilience_full_loss_is_zero() -> None:
    """Availability 0 throughout: score 0.0, loss = baseline * horizon."""
    curve = ServiceCurve(
        service_id="s",
        points=[ServiceCurvePoint(simulation_time=0.0, availability=0.0)],
        baseline_availability=1.0,
    )
    result = ResilienceMetrics().compute(curve, horizon_seconds=3600.0)
    assert result.resilience_score == 0.0
    assert result.total_service_loss == pytest.approx(3600.0)
    assert result.average_availability == 0.0


def test_resilience_no_loss_is_one() -> None:
    """Availability 1 throughout: score 1.0, zero loss."""
    curve = ServiceCurve(
        service_id="s",
        points=[ServiceCurvePoint(simulation_time=0.0, availability=1.0)],
        baseline_availability=1.0,
    )
    result = ResilienceMetrics().compute(curve, horizon_seconds=3600.0)
    assert result.resilience_score == 1.0
    assert result.total_service_loss == 0.0


def test_resilience_clamped_to_unit_interval() -> None:
    """Resilience score is clamped to [0, 1]."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.5),
        ],
        baseline_availability=1.0,
    )
    result = ResilienceMetrics().compute(curve, horizon_seconds=200.0)
    assert 0.0 <= result.resilience_score <= 1.0


def test_resilience_zero_horizon_returns_one() -> None:
    """Non-positive horizon: score 1.0 (no meaningful loss)."""
    curve = ServiceCurve(
        service_id="s",
        points=[ServiceCurvePoint(simulation_time=0.0, availability=0.0)],
        baseline_availability=1.0,
    )
    result = ResilienceMetrics().compute(curve, horizon_seconds=0.0)
    assert result.resilience_score == 1.0


def test_resilience_trapezoidal_integration() -> None:
    """Trapezoidal integration matches hand calculation."""
    # Availability: 1.0 at t=0, 0.5 at t=100, 1.0 at t=200. Horizon 200.
    # Integral = (1+0.5)/2*100 + (0.5+1)/2*100 = 75 + 75 = 150
    # Loss = 1*200 - 150 = 50; score = 1 - 50/200 = 0.75
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.5),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    result = ResilienceMetrics().compute(curve, horizon_seconds=200.0)
    assert result.resilience_integral == pytest.approx(150.0)
    assert result.total_service_loss == pytest.approx(50.0)
    assert result.resilience_score == pytest.approx(0.75)


def test_resilience_baseline_less_than_one() -> None:
    """Baseline availability < 1.0 scales max loss."""
    curve = ServiceCurve(
        service_id="s",
        points=[ServiceCurvePoint(simulation_time=0.0, availability=0.5)],
        baseline_availability=0.5,
    )
    result = ResilienceMetrics(baseline_availability=0.5).compute(
        curve, horizon_seconds=100.0
    )
    assert result.resilience_score == 1.0  # no loss vs baseline 0.5


# ---------------------------------------------------------------------------
# Deficit
# ---------------------------------------------------------------------------


def test_deficit_no_points_is_zero() -> None:
    """No points: all deficit metrics zero."""
    curve = ServiceCurve(service_id="s", points=[], baseline_availability=1.0)
    result = DeficitMetrics().compute(curve, horizon_seconds=3600.0)
    assert result.max_deficit == 0.0
    assert result.average_deficit == 0.0
    assert result.cumulative_deficit == 0.0


def test_deficit_full_loss() -> None:
    """Availability 0: max deficit 1.0, cumulative deficit = horizon."""
    curve = ServiceCurve(
        service_id="s",
        points=[ServiceCurvePoint(simulation_time=0.0, availability=0.0)],
        baseline_availability=1.0,
    )
    result = DeficitMetrics().compute(curve, horizon_seconds=3600.0)
    assert result.max_deficit == 1.0
    assert result.cumulative_deficit == pytest.approx(3600.0)
    assert result.average_deficit == pytest.approx(1.0)


def test_deficit_zero_horizon() -> None:
    """Zero horizon: all deficit metrics zero."""
    curve = ServiceCurve(
        service_id="s",
        points=[ServiceCurvePoint(simulation_time=0.0, availability=0.0)],
        baseline_availability=1.0,
    )
    result = DeficitMetrics().compute(curve, horizon_seconds=0.0)
    assert result.max_deficit == 1.0
    assert result.average_deficit == 0.0
    assert result.cumulative_deficit == 0.0


def test_deficit_trapezoidal() -> None:
    """Cumulative deficit by trapezoidal integration matches hand calc."""
    # Availability: 1.0 at t=0, 0.0 at t=100, 1.0 at t=200. Horizon 200.
    # Deficit: 0 at t=0, 1 at t=100, 0 at t=200.
    # Cumulative = (0+1)/2*100 + (1+0)/2*100 = 50 + 50 = 100
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.0),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    result = DeficitMetrics().compute(curve, horizon_seconds=200.0)
    assert result.cumulative_deficit == pytest.approx(100.0)
    assert result.average_deficit == pytest.approx(0.5)
    assert result.max_deficit == 1.0


# ---------------------------------------------------------------------------
# T90
# ---------------------------------------------------------------------------


def test_t90_never_dropped_below_is_zero() -> None:
    """Never dropped below threshold: T90 = 0.0, recovered True."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    result = compute_t90(curve, horizon_seconds=200.0)
    assert result.t90_seconds == 0.0
    assert result.recovered is True


def test_t90_never_recovers_is_none() -> None:
    """Dropped below and never recovers: T90 = None, recovered False."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.0),
            ServiceCurvePoint(simulation_time=200.0, availability=0.0),
        ],
        baseline_availability=1.0,
    )
    result = compute_t90(curve, horizon_seconds=200.0)
    assert result.t90_seconds is None
    assert result.recovered is False


def test_t90_recovers_within_horizon() -> None:
    """Recovers to 0.9 within horizon: T90 is the crossing time."""
    # Availability: 1.0 at t=0, 0.0 at t=100, 1.0 at t=200.
    # Crosses 0.9 upward on segment 100->200 at t = 100 + (0.9-0)/(1-0)*100 = 190
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.0),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=200.0)
    assert result.t90_seconds == pytest.approx(190.0)
    assert result.recovered is True


def test_t90_dwell_beyond_horizon_is_none() -> None:
    """Dwell cannot be satisfied within horizon: T90 = None, recovered False."""
    # Recovers at t=190 but dwell=50s needs horizon >= 240; horizon=200.
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.0),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=50.0, horizon_seconds=200.0)
    assert result.t90_seconds is None
    assert result.recovered is False


def test_t90_zero_duration_segment() -> None:
    """Zero-duration segment (t1 == t0) does not divide by zero."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.0),
            ServiceCurvePoint(simulation_time=100.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=200.0)
    # Crosses at t=100 (zero-duration segment from 0 to 1).
    assert result.t90_seconds == pytest.approx(100.0)
    assert result.recovered is True


def test_t90_result_boolean_properties() -> None:
    """T90Result.recovered reflects t90_seconds is not None."""
    recovered = T90Result(service_id="s", t90_seconds=100.0)
    assert recovered.recovered is True

    not_recovered = T90Result(service_id="s", t90_seconds=None)
    assert not_recovered.recovered is False


# ---------------------------------------------------------------------------
# Metric consistency: resilience + deficit relationship
# ---------------------------------------------------------------------------


def test_resilience_and_deficit_consistency() -> None:
    """resilience_score == 1 - cumulative_deficit / (baseline * horizon)."""
    curve = ServiceCurve(
        service_id="s",
        points=[
            ServiceCurvePoint(simulation_time=0.0, availability=1.0),
            ServiceCurvePoint(simulation_time=100.0, availability=0.5),
            ServiceCurvePoint(simulation_time=200.0, availability=1.0),
        ],
        baseline_availability=1.0,
    )
    horizon = 200.0
    res = ResilienceMetrics().compute(curve, horizon)
    deficit = DeficitMetrics().compute(curve, horizon)
    expected_score = 1.0 - deficit.cumulative_deficit / (1.0 * horizon)
    assert res.resilience_score == pytest.approx(expected_score)
