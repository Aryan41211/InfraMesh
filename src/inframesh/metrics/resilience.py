"""Resilience metrics: resilience integral and service loss.

Computes the resilience integral (area under the service curve relative
to baseline) and total service loss over the simulation horizon.
"""

from __future__ import annotations

from dataclasses import dataclass

from .service_curve import ServiceCurve


@dataclass
class ResilienceResult:
    """Result of resilience computation.

    Attributes:
        service_id: identifier of the service measured.
        resilience_integral: integral of availability over time
            (service-seconds), normalized by baseline availability and
            horizon to give a resilience score in [0, 1].
        total_service_loss: total service loss in service-seconds
            (baseline - actual availability integrated over time).
        average_availability: time-averaged availability fraction [0,1].
        min_availability: minimum availability observed [0,1].
        horizon_seconds: simulation horizon in seconds.
        baseline_availability: availability the loss is measured against
            [0,1]; the maximum possible loss over the horizon is
            ``baseline_availability * horizon_seconds``.
    """

    service_id: str
    resilience_integral: float
    total_service_loss: float
    average_availability: float
    min_availability: float
    horizon_seconds: float
    baseline_availability: float = 1.0

    @property
    def resilience_score(self) -> float:
        """Resilience score in [0, 1]: 1.0 = no loss, 0.0 = total loss.

        Computed as 1 - (total_service_loss / (baseline * horizon)).
        """
        if self.horizon_seconds <= 0:
            return 1.0
        max_loss = self.baseline_availability * self.horizon_seconds
        if max_loss <= 0:
            return 1.0
        return max(0.0, min(1.0, 1.0 - self.total_service_loss / max_loss))


class ResilienceMetrics:
    """Computes resilience metrics from a service curve."""

    def __init__(self, baseline_availability: float = 1.0) -> None:
        self.baseline_availability = baseline_availability

    def compute(self, curve: ServiceCurve, horizon_seconds: float) -> ResilienceResult:
        """Compute resilience metrics for a service curve.

        Uses trapezoidal integration of availability over time.

        Args:
            curve: service curve.
            horizon_seconds: simulation horizon in seconds.

        Returns:
            ResilienceResult with integral, loss, and score.
        """
        if horizon_seconds <= 0:
            return ResilienceResult(
                service_id=curve.service_id,
                resilience_integral=0.0,
                total_service_loss=0.0,
                average_availability=curve.baseline_availability,
                min_availability=curve.min_availability(),
                horizon_seconds=horizon_seconds,
                baseline_availability=self.baseline_availability,
            )

        points = curve.points
        if not points:
            # No disruptions: constant baseline availability.
            integral = self.baseline_availability * horizon_seconds
            loss = 0.0
            avg = self.baseline_availability
            return ResilienceResult(
                service_id=curve.service_id,
                resilience_integral=integral,
                total_service_loss=loss,
                average_availability=avg,
                min_availability=self.baseline_availability,
                horizon_seconds=horizon_seconds,
                baseline_availability=self.baseline_availability,
            )

        # Trapezoidal integration over the curve, extended to horizon.
        integral = 0.0
        loss = 0.0

        # Start from t=0 with baseline or first point.
        prev_t = 0.0
        prev_a = curve.baseline_availability

        for point in points:
            if point.simulation_time > horizon_seconds:
                break
            # Segment from prev_t to point time.
            dt = point.simulation_time - prev_t
            if dt > 0:
                avg_a = (prev_a + point.availability) / 2.0
                integral += avg_a * dt
                loss += (self.baseline_availability - avg_a) * dt
            prev_t = point.simulation_time
            prev_a = point.availability

        # Extend to horizon with last point's availability.
        if prev_t < horizon_seconds:
            dt = horizon_seconds - prev_t
            integral += prev_a * dt
            loss += (self.baseline_availability - prev_a) * dt

        # Clamp loss to non-negative.
        loss = max(0.0, loss)

        avg_availability = integral / horizon_seconds if horizon_seconds > 0 else 0.0

        return ResilienceResult(
            service_id=curve.service_id,
            resilience_integral=integral,
            total_service_loss=loss,
            average_availability=max(0.0, min(1.0, avg_availability)),
            min_availability=curve.min_availability(),
            horizon_seconds=horizon_seconds,
            baseline_availability=self.baseline_availability,
        )
