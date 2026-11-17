"""T90 recovery time with dwell.

T90 is the first time service reaches 90% of baseline and remains at or
above that level for a predeclared dwell period. If service never
recovers to 90% within the horizon, T90 is None and the run reports
"not recovered".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .service_curve import ServiceCurve


@dataclass
class T90Result:
    """T90 recovery time result.

    Attributes:
        service_id: identifier of the service measured.
        t90_seconds: time when service first reaches 90% of baseline
            and remains for the dwell period, or None if not recovered.
        threshold_fraction: recovery threshold (0.9 for 90%).
        dwell_seconds: required dwell time in seconds.
        recovered: True if T90 was found within the horizon.
        baseline_availability: baseline availability fraction.
    """

    service_id: str
    t90_seconds: Optional[float]
    threshold_fraction: float = 0.9
    dwell_seconds: float = 0.0
    recovered: bool = False
    baseline_availability: float = 1.0

    def __post_init__(self) -> None:
        self.recovered = self.t90_seconds is not None


def compute_t90(
    curve: ServiceCurve,
    threshold_fraction: float = 0.9,
    dwell_seconds: float = 0.0,
    horizon_seconds: Optional[float] = None,
) -> T90Result:
    """Compute T90 recovery time from a service curve.

    T90 is the first time service availability reaches
    threshold_fraction * baseline_availability AFTER having dropped
    below it, and remains at or above that level for dwell_seconds.
    If service never drops below threshold, T90 = 0.0 (already at
    baseline). If service drops below and never recovers, T90 = None.

    Args:
        curve: service curve.
        threshold_fraction: fraction of baseline that defines recovery
            (default 0.9 for 90%).
        dwell_seconds: required dwell time at/above threshold.
        horizon_seconds: simulation horizon; if None, uses the last
            point's time.

    Returns:
        T90Result with t90_seconds (None if not recovered).
    """
    threshold_value = curve.baseline_availability * threshold_fraction

    if horizon_seconds is None:
        horizon_seconds = curve.points[-1].simulation_time if curve.points else 0.0

    # Determine whether the service ever drops below threshold.
    dropped_below = any(
        p.availability < threshold_value for p in curve.points
    )

    if not dropped_below:
        # Never dropped below threshold: already at baseline.
        return T90Result(
            service_id=curve.service_id,
            t90_seconds=0.0,
            threshold_fraction=threshold_fraction,
            dwell_seconds=dwell_seconds,
            recovered=True,
            baseline_availability=curve.baseline_availability,
        )

    # Find the first upward crossing of the threshold AFTER the curve
    # has been below it. We scan for segments where availability goes
    # from below threshold to at/above threshold.
    reach_time: Optional[float] = None
    below_threshold = False  # have we seen the curve below threshold yet?

    for i in range(len(curve.points) - 1):
        t0, a0 = curve.points[i].simulation_time, curve.points[i].availability
        t1, a1 = (
            curve.points[i + 1].simulation_time,
            curve.points[i + 1].availability,
        )

        # Track whether we're currently below threshold.
        if a0 < threshold_value:
            below_threshold = True

        if below_threshold and a0 < threshold_value <= a1:
            # Crossing upward from below threshold within this segment.
            if t1 == t0:
                reach_time = t0
            else:
                frac = (threshold_value - a0) / (a1 - a0)
                reach_time = t0 + frac * (t1 - t0)
            break

    # Also check the last point.
    if reach_time is None and curve.points:
        last = curve.points[-1]
        if below_threshold and last.availability >= threshold_value:
            reach_time = last.simulation_time

    if reach_time is None:
        return T90Result(
            service_id=curve.service_id,
            t90_seconds=None,
            threshold_fraction=threshold_fraction,
            dwell_seconds=dwell_seconds,
            recovered=False,
            baseline_availability=curve.baseline_availability,
        )

    # Verify dwell: service must remain at/above threshold for
    # dwell_seconds after reach_time.
    dwell_end = reach_time + dwell_seconds
    if dwell_end > horizon_seconds:
        # Not enough horizon to satisfy dwell.
        return T90Result(
            service_id=curve.service_id,
            t90_seconds=None,
            threshold_fraction=threshold_fraction,
            dwell_seconds=dwell_seconds,
            recovered=False,
            baseline_availability=curve.baseline_availability,
        )

    # Check that availability stays at/above threshold from reach_time
    # to dwell_end.
    for i in range(len(curve.points) - 1):
        t0, a0 = curve.points[i].simulation_time, curve.points[i].availability
        t1, a1 = (
            curve.points[i + 1].simulation_time,
            curve.points[i + 1].availability,
        )
        # Check overlap with [reach_time, dwell_end].
        seg_start = max(t0, reach_time)
        seg_end = min(t1, dwell_end)
        if seg_start < seg_end:
            # Minimum availability on this sub-segment overlap.
            # For a linear segment, interpolate at the sub-segment
            # endpoints; the minimum is at one of them.
            if t1 == t0:
                seg_min = a0
            else:
                frac_start = (seg_start - t0) / (t1 - t0)
                frac_end = (seg_end - t0) / (t1 - t0)
                val_start = a0 + frac_start * (a1 - a0)
                val_end = a0 + frac_end * (a1 - a0)
                seg_min = min(val_start, val_end)
            if seg_min < threshold_value:
                return T90Result(
                    service_id=curve.service_id,
                    t90_seconds=None,
                    threshold_fraction=threshold_fraction,
                    dwell_seconds=dwell_seconds,
                    recovered=False,
                    baseline_availability=curve.baseline_availability,
                )

    return T90Result(
        service_id=curve.service_id,
        t90_seconds=reach_time,
        threshold_fraction=threshold_fraction,
        dwell_seconds=dwell_seconds,
        recovered=True,
        baseline_availability=curve.baseline_availability,
    )
