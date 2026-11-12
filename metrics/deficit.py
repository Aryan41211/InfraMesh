"""Deficit metrics: service deficit and cumulative deficit.

Deficit is the shortfall of availability from baseline (1.0 - availability).
Cumulative deficit is the time integral of deficit over the horizon.
"""

from __future__ import annotations

from dataclasses import dataclass

from .service_curve import ServiceCurve


@dataclass
class DeficitResult:
    """Result of deficit computation.

    Attributes:
        service_id: identifier of the service measured.
        max_deficit: maximum deficit observed (1.0 - min availability).
        average_deficit: time-averaged deficit fraction [0,1].
        cumulative_deficit: time integral of deficit in service-seconds.
        horizon_seconds: simulation horizon in seconds.
    """

    service_id: str
    max_deficit: float
    average_deficit: float
    cumulative_deficit: float
    horizon_seconds: float


class DeficitMetrics:
    """Computes deficit metrics from a service curve."""

    def __init__(self, baseline_availability: float = 1.0) -> None:
        self.baseline_availability = baseline_availability

    def compute(self, curve: ServiceCurve, horizon_seconds: float) -> DeficitResult:
        """Compute deficit metrics for a service curve.

        Args:
            curve: service curve.
            horizon_seconds: simulation horizon in seconds.

        Returns:
            DeficitResult with max, average, and cumulative deficit.
        """
        if horizon_seconds <= 0:
            return DeficitResult(
                service_id=curve.service_id,
                max_deficit=max(0.0, self.baseline_availability - curve.min_availability()),
                average_deficit=0.0,
                cumulative_deficit=0.0,
                horizon_seconds=0.0,
            )

        points = curve.points
        if not points:
            max_deficit = max(0.0, self.baseline_availability - curve.baseline_availability)
            return DeficitResult(
                service_id=curve.service_id,
                max_deficit=max_deficit,
                average_deficit=0.0,
                cumulative_deficit=0.0,
                horizon_seconds=horizon_seconds,
            )

        # Trapezoidal integration of deficit over time.
        cumulative = 0.0
        max_deficit = max(
            0.0, self.baseline_availability - min(p.availability for p in points)
        )

        prev_t = 0.0
        prev_a = curve.baseline_availability

        for point in points:
            if point.simulation_time > horizon_seconds:
                break
            dt = point.simulation_time - prev_t
            if dt > 0:
                avg_a = (prev_a + point.availability) / 2.0
                avg_deficit = max(0.0, self.baseline_availability - avg_a)
                cumulative += avg_deficit * dt
            prev_t = point.simulation_time
            prev_a = point.availability

        # Extend to horizon.
        if prev_t < horizon_seconds:
            dt = horizon_seconds - prev_t
            avg_deficit = max(0.0, self.baseline_availability - prev_a)
            cumulative += avg_deficit * dt

        average_deficit = cumulative / horizon_seconds if horizon_seconds > 0 else 0.0

        return DeficitResult(
            service_id=curve.service_id,
            max_deficit=max_deficit,
            average_deficit=max(0.0, min(1.0, average_deficit)),
            cumulative_deficit=max(0.0, cumulative),
            horizon_seconds=horizon_seconds,
        )
