"""Recovery metrics with a single simulation-time unit.

All durations in this module are seconds of simulation time. Wall-clock
time is never observed. Physical repair completion is recorded separately
from verified service restoration so a completed job is not silently
counted as restored service.
"""

from __future__ import annotations

from dataclasses import dataclass

from inframesh.simulation.clock import hours_to_seconds


@dataclass(frozen=True)
class RecoveryMeasurement:
    """One task's recovery timeline in simulation seconds.

    ``service_restoration_seconds`` is only meaningful when
    ``service_restored`` is True; otherwise the physical repair is known to
    be complete but service restoration is unverified.
    """

    task_id: str
    failure_time_seconds: float
    physical_completion_seconds: float
    service_restoration_seconds: float | None = None
    service_restored: bool = False

    def __post_init__(self) -> None:
        if self.failure_time_seconds < 0:
            raise ValueError("failure_time_seconds must be non-negative")
        if self.physical_completion_seconds < self.failure_time_seconds:
            raise ValueError(
                "physical completion must not precede failure time"
            )
        if self.service_restored and self.service_restoration_seconds is None:
            raise ValueError(
                "service restoration requires an explicit timestamp"
            )
        if (
            self.service_restored
            and self.service_restoration_seconds is not None
            and self.service_restoration_seconds
            < self.physical_completion_seconds
        ):
            raise ValueError(
                "service restoration must not precede physical completion"
            )


@dataclass(frozen=True)
class RecoveryMetrics:
    """Aggregated recovery metrics in simulation seconds.

    Downtime is measured once per task from failure to verified service
    restoration, or to physical completion when restoration is unverified.
    The alternative is never added, preventing double counting.
    """

    horizon_seconds: float
    physical_repair_seconds: float
    service_restoration_seconds: float
    total_downtime_seconds: float
    verified_restorations: int
    unverified_restorations: list[str]
    double_counted_tasks: list[str]


def repair_hours_to_seconds(hours: float) -> float:
    """Convert a non-negative repair duration from hours to seconds."""
    if hours < 0:
        raise ValueError("repair hours must be non-negative")
    return hours_to_seconds(hours, field="repair_hours")


def _round(value: float) -> float:
    """Normalize binary floating-point noise to microsecond precision."""
    return round(value, 6)


def compute_recovery_metrics(
    measurements: list[RecoveryMeasurement],
    horizon_seconds: float,
) -> RecoveryMetrics:
    """Compute deterministic recovery metrics from task timelines.

    Sorting by task ID makes the aggregate independent of caller ordering.
    A task with ``service_restored=False`` contributes physical repair time
    and is reported as unverified rather than assumed restored.
    """
    if horizon_seconds < 0:
        raise ValueError("horizon_seconds must be non-negative")

    physical_total = 0.0
    service_total = 0.0
    downtime_total = 0.0
    verified = 0
    unverified: list[str] = []

    for item in sorted(measurements, key=lambda value: value.task_id):
        physical = item.physical_completion_seconds - item.failure_time_seconds
        physical_total += physical
        if item.service_restored:
            assert item.service_restoration_seconds is not None
            service = (
                item.service_restoration_seconds - item.failure_time_seconds
            )
            service_total += service
            downtime_total += service
            verified += 1
        else:
            # No verified restoration timestamp: do not claim any service
            # restoration time, but still count the physical outage once.
            downtime_total += physical
            unverified.append(item.task_id)

    return RecoveryMetrics(
        horizon_seconds=_round(horizon_seconds),
        physical_repair_seconds=_round(physical_total),
        service_restoration_seconds=_round(service_total),
        total_downtime_seconds=_round(downtime_total),
        verified_restorations=verified,
        unverified_restorations=sorted(unverified),
        double_counted_tasks=[],
    )
