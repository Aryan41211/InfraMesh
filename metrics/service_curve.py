"""Service curve: availability over time for an asset or service port.

A service curve records the availability fraction [0,1] of a service at
each simulation time. It is the basis for computing resilience metrics,
deficits, and T90 recovery time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from domain.units import Quantity, Unit


@dataclass(frozen=True)
class ServiceCurvePoint:
    """A single point on a service curve.

    Attributes:
        simulation_time: seconds since t0.
        availability: service availability fraction in [0, 1].
    """

    simulation_time: float
    availability: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.availability <= 1.0:
            raise ValueError(
                f"availability must be in [0, 1], got {self.availability}"
            )


@dataclass
class ServiceCurve:
    """A service availability curve over simulation time.

    Points must be sorted by simulation_time. The curve represents how
    service availability changes over the simulation horizon, including
    disruptions and recovery.

    Attributes:
        service_id: identifier of the service/port being measured.
        points: time-ordered list of (time, availability) points.
        baseline_availability: availability before disruption (typically 1.0).
    """

    service_id: str
    points: list[ServiceCurvePoint] = field(default_factory=list)
    baseline_availability: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.baseline_availability <= 1.0:
            raise ValueError(
                f"baseline_availability must be in [0, 1], "
                f"got {self.baseline_availability}"
            )
        # Verify points are sorted by time.
        times = [p.simulation_time for p in self.points]
        if times != sorted(times):
            raise ValueError("Service curve points must be sorted by time")

    def add_point(self, time: float, availability: float) -> None:
        """Add a point to the curve, maintaining time order."""
        point = ServiceCurvePoint(simulation_time=time, availability=availability)
        self.points.append(point)
        self.points.sort(key=lambda p: p.simulation_time)

    def availability_at(self, time: float) -> float:
        """Return availability at a given time via linear interpolation.

        If time is before the first point, returns baseline_availability.
        If time is after the last point, returns the last point's value.
        """
        if not self.points:
            return self.baseline_availability
        if time <= self.points[0].simulation_time:
            return self.points[0].availability
        if time >= self.points[-1].simulation_time:
            return self.points[-1].availability

        # Linear interpolation between surrounding points.
        for i in range(len(self.points) - 1):
            t0, a0 = (
                self.points[i].simulation_time,
                self.points[i].availability,
            )
            t1, a1 = (
                self.points[i + 1].simulation_time,
                self.points[i + 1].availability,
            )
            if t0 <= time <= t1:
                if t1 == t0:
                    return a0
                frac = (time - t0) / (t1 - t0)
                return a0 + frac * (a1 - a0)

        return self.points[-1].availability

    def min_availability(self) -> float:
        """Return the minimum availability on the curve."""
        if not self.points:
            return self.baseline_availability
        return min(p.availability for p in self.points)

    def duration_below_threshold(self, threshold: float) -> float:
        """Return total time (seconds) availability is below threshold."""
        if not self.points:
            return 0.0
        total = 0.0
        for i in range(len(self.points) - 1):
            t0, a0 = (
                self.points[i].simulation_time,
                self.points[i].availability,
            )
            t1, a1 = (
                self.points[i + 1].simulation_time,
                self.points[i + 1].availability,
            )
            # Linear segment: check if it crosses below threshold.
            below_0 = a0 < threshold
            below_1 = a1 < threshold
            if below_0 and below_1:
                total += t1 - t0
            elif below_0 and not below_1:
                # Crossing upward: fraction of segment below threshold.
                frac = (threshold - a0) / (a1 - a0)
                total += frac * (t1 - t0)
            elif not below_0 and below_1:
                # Crossing downward: fraction of segment below threshold.
                frac = (threshold - a0) / (a1 - a0)
                total += (1.0 - frac) * (t1 - t0)
        return total
