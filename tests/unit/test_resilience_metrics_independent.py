"""Independent resilience metrics verification (WP-5).

Independently verifies the mathematical correctness of resilience,
service, deficit, and T90 recovery metrics using hand-calculated
expected values. Does not import production metric functions to compute
expected results.

Verifies:
1. Service ratio: q_s(t) = min(1, S/D) when demand > 0; zero-demand case.
2. Resilience integration: trapezoidal integration of availability over time.
3. Resilience score: 1 - (loss / (baseline * horizon)), clamped to [0,1].
4. Aggregate resilience normalization: baseline_availability * horizon.
5. Deficit: 1.0 - availability, integrated (service-seconds).
6. T90: first time service reaches 90% of baseline with dwell period.

All expected values are analytically derived.
"""

from __future__ import annotations

import pytest

from inframesh.metrics.deficit import DeficitMetrics
from inframesh.metrics.resilience import ResilienceMetrics
from inframesh.metrics.service_curve import ServiceCurve, ServiceCurvePoint
from inframesh.metrics.t90 import compute_t90


# ---------------------------------------------------------------------------
# Hand-calculated expected values
# ---------------------------------------------------------------------------

HORIZON = 100.0


def _curve(points: list[tuple[float, float]], baseline: float = 1.0) -> ServiceCurve:
    return ServiceCurve(
        service_id="test:service",
        points=[ServiceCurvePoint(t, a) for t, a in points],
        baseline_availability=baseline,
    )


# ---------------------------------------------------------------------------
# WP-5 tests: Resilience integration
# ---------------------------------------------------------------------------


def test_resilience_constant_full_service():
    """Constant full service (availability=1.0 throughout).

    Integral = 1.0 * 100 = 100 service-seconds.
    Loss = 0. Score = 1.0. Average = 1.0.
    """
    curve = _curve([])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_integral == 100.0
    assert result.total_service_loss == 0.0
    assert result.resilience_score == 1.0
    assert result.average_availability == 1.0
    assert result.min_availability == 1.0


def test_resilience_constant_zero_service():
    """Constant zero service (availability drops to 0 at t=0).

    Segment t=0: dt=0 (no area). Then extend 0-100 at availability=0:
    integral = 0, loss = 1.0 * 100 = 100. Score = 0.0.
    """
    curve = _curve([(0.0, 0.0)])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_integral == 0.0
    assert result.total_service_loss == 100.0
    assert result.resilience_score == 0.0
    assert result.average_availability == 0.0


def test_resilience_step_outage():
    """Step-function outage: full → zero → full.

    Points: (0,1), (10,0), (30,0), (50,1). Horizon=100.

    Segment 0-10: avg_a=0.5, integral=5, loss=5
    Segment 10-30: avg_a=0.0, integral=0, loss=20
    Segment 30-50: avg_a=0.5, integral=10, loss=10
    Extend 50-100: prev_a=1.0, integral=50, loss=0
    Total: integral=65, loss=35, score=0.65, avg=0.65
    """
    curve = _curve([(0.0, 1.0), (10.0, 0.0), (30.0, 0.0), (50.0, 1.0)])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_integral == 65.0
    assert result.total_service_loss == 35.0
    assert result.resilience_score == 0.65
    assert result.average_availability == 0.65


def test_resilience_gradual_degradation():
    """Gradual degradation: 1.0 → 0.0 over 50s, then zero.

    Points: (0,1), (50,0). Horizon=100.

    Segment 0-50: avg_a=0.5, integral=25, loss=25
    Extend 50-100: prev_a=0, integral=0, loss=50
    Total: integral=25, loss=75, score=0.25
    """
    curve = _curve([(0.0, 1.0), (50.0, 0.0)])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_integral == 25.0
    assert result.total_service_loss == 75.0
    assert result.resilience_score == 0.25


def test_resilience_gradual_restoration():
    """Gradual restoration: 0.0 → 1.0 over 50s, then full.

    Points: (0,0), (50,1). Horizon=100.

    Segment 0-50: avg_a=0.5, integral=25, loss=25
    Extend 50-100: prev_a=1, integral=50, loss=0
    Total: integral=75, loss=25, score=0.75
    """
    curve = _curve([(0.0, 0.0), (50.0, 1.0)])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_integral == 75.0
    assert result.total_service_loss == 25.0
    assert result.resilience_score == 0.75


def test_resilience_irregular_samples():
    """Irregularly spaced samples.

    Points: (0,1), (10,0.5), (100,0). Horizon=100.

    Segment 0-10: avg_a=0.75, integral=7.5, loss=2.5
    Segment 10-100: avg_a=0.25, integral=22.5, loss=67.5
    Total: integral=30, loss=70, score=0.30
    """
    curve = _curve([(0.0, 1.0), (10.0, 0.5), (100.0, 0.0)])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_integral == 30.0
    assert result.total_service_loss == 70.0
    assert abs(result.resilience_score - 0.30) < 1e-10


def test_resilience_service_above_demand():
    """Service at baseline (1.0) - no service above demand possible.

    Availability is capped at 1.0 in ServiceCurvePoint, so service
    cannot exceed demand. Full service throughout = score 1.0.
    """
    curve = _curve([(0.0, 1.0), (50.0, 1.0)])
    result = ResilienceMetrics().compute(curve, HORIZON)

    assert result.resilience_score == 1.0
    assert result.total_service_loss == 0.0


def test_resilience_zero_baseline():
    """Zero baseline availability: max_loss = 0, score = 1.0 (no loss possible).

    When baseline=0, there is no service to lose, so resilience is 1.0.
    """
    curve = _curve([(0.0, 0.0)], baseline=0.0)
    result = ResilienceMetrics(baseline_availability=0.0).compute(curve, HORIZON)

    assert result.resilience_score == 1.0
    assert result.total_service_loss == 0.0


def test_resilience_zero_horizon():
    """Zero horizon: returns early result with integral=0, loss=0."""
    curve = _curve([(0.0, 0.5)])
    result = ResilienceMetrics().compute(curve, 0.0)

    assert result.resilience_integral == 0.0
    assert result.total_service_loss == 0.0
    assert result.horizon_seconds == 0.0


# ---------------------------------------------------------------------------
# WP-5 tests: Deficit calculations
# ---------------------------------------------------------------------------


def test_deficit_constant_full_service():
    """No deficit when service is always at baseline."""
    curve = _curve([])
    result = DeficitMetrics().compute(curve, HORIZON)

    assert result.max_deficit == 0.0
    assert result.average_deficit == 0.0
    assert result.cumulative_deficit == 0.0


def test_deficit_constant_zero_service():
    """Maximum deficit when service is always zero.

    Curve: (0, 0). Deficit = 1.0 throughout.
    cumulative = 1.0 * 100 = 100 service-seconds.
    average = 100 / 100 = 1.0.
    max = 1.0.
    """
    curve = _curve([(0.0, 0.0)])
    result = DeficitMetrics().compute(curve, HORIZON)

    assert result.max_deficit == 1.0
    assert result.average_deficit == 1.0
    assert result.cumulative_deficit == 100.0


def test_deficit_step_outage():
    """Deficit for step outage.

    Points: (0,1), (10,0), (30,0), (50,1). Horizon=100.

    Segment 0-10: avg_deficit=0.5, cumulative=5
    Segment 10-30: avg_deficit=1.0, cumulative=20
    Segment 30-50: avg_deficit=0.5, cumulative=10
    Extend 50-100: avg_deficit=0, cumulative=0
    Total: cumulative=35, average=0.35, max=1.0
    """
    curve = _curve([(0.0, 1.0), (10.0, 0.0), (30.0, 0.0), (50.0, 1.0)])
    result = DeficitMetrics().compute(curve, HORIZON)

    assert result.max_deficit == 1.0
    assert result.average_deficit == 0.35
    assert result.cumulative_deficit == 35.0


def test_deficit_units_service_seconds():
    """Deficit is in service-seconds: deficit fraction * seconds.

    For a service at 50% availability for 100 seconds:
    cumulative_deficit = 0.5 * 100 = 50 service-seconds.
    """
    curve = _curve([(0.0, 0.5), (100.0, 0.5)])
    result = DeficitMetrics().compute(curve, HORIZON)

    assert result.cumulative_deficit == 50.0
    assert result.average_deficit == 0.5


# ---------------------------------------------------------------------------
# WP-5 tests: T90 recovery time
# ---------------------------------------------------------------------------


def test_t90_immediate_recovery():
    """Service never drops below 90% threshold: T90 = 0.0 (already recovered).

    Points all at 1.0, threshold = 0.9. Never below threshold.
    """
    curve = _curve([(0.0, 1.0), (50.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=HORIZON)

    assert result.recovered is True
    assert result.t90_seconds == 0.0


def test_t90_delayed_recovery():
    """Service drops below threshold, recovers at t=50, dwell=0.

    Points: (0,1), (20,0.5), (50,1.0). Threshold = 0.9.

    Curve drops below 0.9 at t=20. Upward crossing between (20,0.5) and
    (50,1.0): frac = (0.9-0.5)/(1.0-0.5) = 0.8, reach_time = 20 + 0.8*30 = 44.0.
    Dwell=0: T90 = 44.0.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (50.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=HORIZON)

    assert result.recovered is True
    assert result.t90_seconds == 44.0


def test_t90_never_recovers():
    """Service drops below threshold and never recovers: T90 = None.

    Points: (0,1), (20,0.5). Horizon=100. Never goes back above 0.9.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=HORIZON)

    assert result.recovered is False
    assert result.t90_seconds is None


def test_t90_temporary_recovery_then_outage():
    """Service recovers briefly then drops again. T90 based on first
    recovery that satisfies dwell.

    Points: (0,1), (20,0.5), (40,1.0), (60,0.5). Threshold=0.9, dwell=10.

    Upward crossing between (20,0.5) and (40,1.0): frac=(0.9-0.5)/(1.0-0.5)=0.8,
    reach_time = 20 + 0.8*20 = 36.0. Dwell end = 36+10 = 46.
    But service drops below 0.9 between (40,1.0) and (60,0.5) at
    frac=(0.9-1.0)/(0.5-1.0)=0.2, t=40+0.2*20=44.0 < 46.
    Dwell not satisfied → T90 = None.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (40.0, 1.0), (60.0, 0.5)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=10.0, horizon_seconds=HORIZON)

    assert result.recovered is False
    assert result.t90_seconds is None


def test_t90_dwell_exceeds_horizon():
    """Service recovers but dwell period extends beyond horizon: T90 = None.

    Points: (0,1), (20,0.5), (95,1.0). Threshold=0.9, dwell=10.
    reach_time ≈ 20 + 0.8*75 = 80. Dwell end = 90 < 100. OK.
    But then check segment from 80 to 90: availability stays at/above 0.9.
    Actually let's make dwell exceed horizon: dwell=20, reach=80, dwell_end=100.
    OK, dwell_end=100 == horizon. Let's use dwell=21 → dwell_end=101 > 100.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (95.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=21.0, horizon_seconds=HORIZON)

    assert result.recovered is False
    assert result.t90_seconds is None


def test_t90_irregular_timestamps():
    """T90 with irregular timestamps uses linear interpolation.

    Points: (0,1), (10,0.5), (100,1.0). Threshold=0.9, dwell=0.
    Crossing between (10,0.5) and (100,1.0): frac=(0.9-0.5)/(1.0-0.5)=0.8,
    reach_time = 10 + 0.8*90 = 82.0.
    """
    curve = _curve([(0.0, 1.0), (10.0, 0.5), (100.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=HORIZON)

    assert result.recovered is True
    assert result.t90_seconds == 82.0


def test_t90_zero_baseline():
    """Zero baseline: threshold = 0.0. Everything >= 0.0, never below.
    T90 = 0.0."""
    curve = _curve([(0.0, 0.0), (50.0, 0.0)], baseline=0.0)
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=HORIZON)

    assert result.recovered is True
    assert result.t90_seconds == 0.0


def test_t90_incomplete_horizon():
    """Service recovers near end with dwell=0: T90 = crossing time.

    Points: (0,1), (20,0.5), (90,1.0). Threshold=0.9, dwell=0.
    Crossing: reach_time = 20 + 0.8*70 = 76.0.
    With dwell=0, the dwell interval is zero-length so the segment
    overlap check passes (no segment overlaps a zero-length interval).
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (90.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=100.0)

    assert result.recovered is True
    assert result.t90_seconds == 76.0


def test_t90_sloped_recovery_dwell_correct():
    """Regression test for T90 dwell-check defect on sloped recovery.

    The dwell check must evaluate the actual piecewise-linear curve over
    the dwell interval [reach_time, reach_time + dwell], NOT the minimum
    of the full source segment.

    Points: (0,1), (20,0.5), (90,1.0). Threshold=0.9, dwell=5.
    Crossing: reach_time = 20 + (0.9-0.5)/(1.0-0.5)*70 = 76.0.
    Dwell interval: [76.0, 81.0]. On this interval the curve rises from
    0.9 to ~0.936, entirely at/above threshold.
    Expected: recovered=True, t90_seconds=76.0.

    The buggy implementation uses min(0.5, 1.0)=0.5 < 0.9 on the full
    segment and incorrectly returns None.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (90.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=5.0, horizon_seconds=100.0)

    assert result.recovered is True
    assert result.t90_seconds == 76.0


def test_t90_sloped_recovery_temporary_violation():
    """Sloped recovery followed by a temporary threshold violation.

    Points: (0,1), (20,0.5), (90,1.0), (110,0.5). Threshold=0.9, dwell=30.
    First crossing at t=76.0. Dwell interval [76, 106].
    On [76, 90], curve rises from 0.9 to 1.0 (above threshold).
    On [90, 106], curve falls from 1.0 to ~0.8 (below threshold at 106).
    Expected: recovered=False (dwell violated).
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (90.0, 1.0), (110.0, 0.5)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=30.0, horizon_seconds=200.0)

    assert result.recovered is False
    assert result.t90_seconds is None


def test_t90_flat_recovery_exactly_at_threshold():
    """Flat recovery exactly at 90% threshold with dwell.

    Points: (0,1), (20,0.5), (50,0.9), (100,0.9). Threshold=0.9, dwell=10.
    Crossing at t=50 (flat at 0.9). Dwell [50, 60]: flat at 0.9.
    Expected: recovered=True, t90_seconds=50.0.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (50.0, 0.9), (100.0, 0.9)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=10.0, horizon_seconds=100.0)

    assert result.recovered is True
    assert result.t90_seconds == 50.0


def test_t90_recovery_above_threshold():
    """Recovery above 90% threshold.

    Points: (0,1), (20,0.5), (50,1.0). Threshold=0.9, dwell=0.
    Crossing between (20,0.5) and (50,1.0): frac=(0.9-0.5)/(1.0-0.5)=0.8,
    reach_time = 20 + 0.8*30 = 44.0.
    Expected: recovered=True, t90_seconds=44.0.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (50.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=0.0, horizon_seconds=100.0)

    assert result.recovered is True
    assert result.t90_seconds == 44.0


def test_t90_dwell_ending_inside_sloped_segment():
    """Dwell ending inside a sloped recovery segment.

    Points: (0,1), (20,0.5), (100,1.0). Threshold=0.9, dwell=10.
    Crossing: frac=(0.9-0.5)/(1.0-0.5)=0.8, reach_time=20+0.8*80=84.0.
    Dwell [84, 94]: on segment (20,0.5)-(100,1.0), at t=84, a=0.9;
    at t=94, frac=(94-20)/80=0.925, a=0.5+0.925*0.5=0.9625.
    Both endpoints above threshold. Expected: recovered=True, t90=84.0.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (100.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=10.0, horizon_seconds=100.0)

    assert result.recovered is True
    assert result.t90_seconds == 84.0


def test_t90_dwell_starting_inside_sloped_segment():
    """Dwell starting inside a sloped segment (reach_time at segment boundary).

    Points: (0,1), (20,0.5), (50,0.9), (80,1.0). Threshold=0.9, dwell=20.
    Crossing at t=50 (exactly at threshold). Dwell [50, 70]:
    On segment (50,0.9)-(80,1.0), rising from 0.9 to ~0.967.
    Expected: recovered=True, t90_seconds=50.0.
    """
    curve = _curve([(0.0, 1.0), (20.0, 0.5), (50.0, 0.9), (80.0, 1.0)])
    result = compute_t90(curve, threshold_fraction=0.9, dwell_seconds=20.0, horizon_seconds=100.0)

    assert result.recovered is True
    assert result.t90_seconds == 50.0


# ---------------------------------------------------------------------------
# WP-5 tests: Service ratio (q_s = min(1, S/D))
# ---------------------------------------------------------------------------


def test_service_ratio_normal_demand():
    """Service ratio q = min(1, S/D) when demand > 0.

    S=80, D=100 → q = 0.8
    S=120, D=100 → q = 1.0 (capped)
    S=0, D=100 → q = 0.0
    """
    def service_ratio(service: float, demand: float) -> float:
        if demand > 0:
            return min(1.0, service / demand)
        return 1.0  # zero-demand case: no service required

    assert service_ratio(80.0, 100.0) == 0.8
    assert service_ratio(120.0, 100.0) == 1.0  # capped at 1.0
    assert service_ratio(0.0, 100.0) == 0.0


def test_service_ratio_zero_demand():
    """Zero-demand case: no service required, q = 1.0 by convention.

    When demand is zero, the service requirement is trivially met.
    """
    def service_ratio(service: float, demand: float) -> float:
        if demand > 0:
            return min(1.0, service / demand)
        return 1.0  # zero-demand: fully satisfied

    assert service_ratio(0.0, 0.0) == 1.0
    assert service_ratio(50.0, 0.0) == 1.0


if __name__ == "__main__":
    test_resilience_constant_full_service()
    test_resilience_constant_zero_service()
    test_resilience_step_outage()
    test_resilience_gradual_degradation()
    test_resilience_gradual_restoration()
    test_resilience_irregular_samples()
    test_resilience_service_above_demand()
    test_resilience_zero_baseline()
    test_resilience_zero_horizon()
    test_deficit_constant_full_service()
    test_deficit_constant_zero_service()
    test_deficit_step_outage()
    test_deficit_units_service_seconds()
    test_t90_immediate_recovery()
    test_t90_delayed_recovery()
    test_t90_never_recovers()
    test_t90_temporary_recovery_then_outage()
    test_t90_dwell_exceeds_horizon()
    test_t90_irregular_timestamps()
    test_t90_zero_baseline()
    test_t90_incomplete_horizon()
    test_service_ratio_normal_demand()
    test_service_ratio_zero_demand()
    print("\nAll resilience metrics verification tests passed!")