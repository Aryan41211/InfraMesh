"""Repair task model.

A repair task represents work needed to restore a failed or degraded
infrastructure asset to service. Each task has a target asset, a
required skill, a duration estimate, and precedence constraints.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from inframesh.domain.ids import AssetId


class RepairStatus(str, Enum):
    """Repair task lifecycle status."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class RepairTask:
    """A repair task for restoring a failed asset.

    Attributes:
        task_id: stable task identifier.
        asset_id: asset being repaired.
        required_skill: skill class needed (e.g. "electrical", "water", "civil").
        duration_hours: estimated repair duration in hours.
        precedence_tasks: task IDs that must complete before this one.
        asset_criticality: criticality score [0,1] for priority ordering.
        failure_time_hours: simulation time when the asset failed.
        status: current task status.
        assigned_resource_id: resource assigned to this task (if any).
        start_time_hours: when repair started (None if not started).
        completion_time_hours: when repair completed (None if not complete).
    """

    task_id: str
    asset_id: AssetId
    required_skill: str
    duration_hours: float
    precedence_tasks: list[str] = None  # type: ignore[assignment]
    asset_criticality: float = 0.5
    failure_time_hours: float = 0.0
    status: RepairStatus = RepairStatus.PENDING
    assigned_resource_id: Optional[str] = None
    start_time_hours: Optional[float] = None
    completion_time_hours: Optional[float] = None

    def __post_init__(self) -> None:
        if self.precedence_tasks is None:
            object.__setattr__(self, "precedence_tasks", [])
        if not 0.0 <= self.asset_criticality <= 1.0:
            raise ValueError(
                f"asset_criticality must be in [0, 1], got {self.asset_criticality}"
            )
        if self.duration_hours < 0:
            raise ValueError(
                f"duration_hours must be non-negative, got {self.duration_hours}"
            )

    def is_ready(self, completed_task_ids: set[str]) -> bool:
        """True if all precedence tasks are complete."""
        return all(tid in completed_task_ids for tid in self.precedence_tasks)

    @property
    def downtime_hours(self) -> Optional[float]:
        """Hours from failure to completion (None if not complete)."""
        if self.completion_time_hours is None:
            return None
        return self.completion_time_hours - self.failure_time_hours
