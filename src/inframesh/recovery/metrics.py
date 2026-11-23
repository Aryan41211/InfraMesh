"""Recovery metrics with a single simulation-time unit.

All durations in this module are seconds of simulation time. Wall-clock
time is never observed. Physical repair completion is recorded separately
from verified service restoration (5C-3).

Definitions (explicit):
- Failure timestamp: when the asset/service entered failed state (simulation seconds).
- Physical repair completion timestamp: when repair work completed (simulation seconds).
- Verified service restoration timestamp: when service was verified restored (simulation seconds),
  only when evidence exists.
- Observation horizon: analysis window end (simulation seconds). No restoration invented.

Units: seconds (simulation time). Horizon provided by caller.
"""

from __future__ import annotations

from dataclasses import dataclass

from inframesh.simulation.clock import hours_to_seconds


@dataclass(frozen=True)
class RecoveryMeasurement:
    """One task's recovery timeline in simulation seconds.

    ``service_restoration_seconds`` is only meaningful when
    ``service_restored`` is True (verified evidence). Physical completion
    does not imply service restoration.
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
    """Aggregated recovery metrics in simulation seconds (5C-3 semantics)."""

    horizon_seconds: float
    physical_repair_seconds: float
    verified_service_restoration_seconds: float
    total_service_downtime_seconds: float
    unresolved_downtime_seconds: float
    verified_restorations: int
    unresolved_restorations: list[str]
    censored_task_count: int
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

    Verified restorations: downtime = service_restoration - failure.
    Unverified/censored by horizon: downtime += max(0, horizon - failure); no timestamp invented.
    """
    if horizon_seconds < 0:
        raise ValueError("horizon_seconds must be non-negative")

    physical_total = 0.0
    verified_service_total = 0.0
    verified_downtime = 0.0
    unresolved_downtime = 0.0
    verified = 0
    unresolved: list[str] = []

    for item in sorted(measurements, key=lambda value: value.task_id):
        physical = item.physical_completion_seconds - item.failure_time_seconds
        physical_total += physical

        if item.service_restored:
            assert item.service_restoration_seconds is not None
            if item.service_restoration_seconds > horizon_seconds + 1e-9:
                unresolved.append(item.task_id)
                unresolved_downtime += max(0.0, horizon_seconds - item.failure_time_seconds)
            else:
                service = item.service_restoration_seconds - item.failure_time_seconds
                verified_service_total += service
                verified_downtime += service
                verified += 1
        else:
            unresolved.append(item.task_id)
            unresolved_downtime += max(0.0, horizon_seconds - item.failure_time_seconds)

    total_downtime = verified_downtime + unresolved_downtime
    return RecoveryMetrics(
        horizon_seconds=_round(horizon_seconds),
        physical_repair_seconds=_round(physical_total),
        verified_service_restoration_seconds=_round(verified_service_total),
        total_service_downtime_seconds=_round(total_downtime),
        unresolved_downtime_seconds=_round(unresolved_downtime),
        verified_restorations=verified,
        unresolved_restorations=sorted(unresolved),
        censored_task_count=len(unresolved),
        double_counted_tasks=[],
    )
