"""Repair task model.

A repair task represents work needed to restore a failed or degraded
infrastructure asset to service. The task model separates the physical
repair lifecycle from service restoration: a repair may complete while the
asset remains unavailable because a supplier, coupling condition or input
port is still missing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional, Sequence

from inframesh.domain.ids import AssetId


class RepairStatus(str, Enum):
    """Physical repair-job lifecycle.

    These states are repair-specific and deliberately distinct from the
    simulation event states in Prompt 4B.
    """

    PENDING = "pending"
    ELIGIBLE = "eligible"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ServiceRestorationStatus(str, Enum):
    """Whether an asset's service is actually restored.

    Physical repair completion is tracked by :class:`RepairStatus`.
    Restoration is only true after the solver/dependency layers confirm
    the asset is available.
    """

    NOT_RESTORED = "not_restored"
    RESTORED = "restored"
    BLOCKED_BY_DEPENDENCY = "blocked_by_dependency"
    BLOCKED_BY_COUPLING = "blocked_by_coupling"


@dataclass
class RepairTask:
    """A repair job for restoring a failed asset.

    Existing positional arguments are preserved. Fields added after
    ``completion_time_hours`` are explicit job semantics required for
    resource-aware, reproducible recovery.
    """

    task_id: str
    asset_id: AssetId
    required_skill: str
    duration_hours: float
    precedence_tasks: list[str] = field(default_factory=list)
    asset_criticality: float = 0.5
    failure_time_hours: float = 0.0
    status: RepairStatus = RepairStatus.PENDING
    assigned_resource_id: Optional[str] = None
    start_time_hours: Optional[float] = None
    completion_time_hours: Optional[float] = None
    # Explicit recovery-job semantics.
    disruption_id: Optional[str] = None
    earliest_start_time_hours: Optional[float] = None
    required_units: int = 1
    scheduled_start_time_hours: Optional[float] = None
    scheduled_completion_time_hours: Optional[float] = None
    failure_info: Optional[dict[str, Any]] = None
    service_status: ServiceRestorationStatus = ServiceRestorationStatus.NOT_RESTORED
    unresolved_dependencies: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not 0.0 <= self.asset_criticality <= 1.0:
            raise ValueError(
                f"asset_criticality must be in [0, 1], got {self.asset_criticality}"
            )
        if self.duration_hours < 0:
            raise ValueError(
                f"duration_hours must be non-negative, got {self.duration_hours}"
            )
        if self.required_units < 1:
            raise ValueError(
                f"required_units must be >= 1, got {self.required_units}"
            )
        for name, value in (
            ("failure_time_hours", self.failure_time_hours),
            ("earliest_start_time_hours", self.earliest_start_time_hours),
        ):
            if value is None:
                continue
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite non-negative number")
        if not isinstance(self.status, RepairStatus):
            self.status = RepairStatus(self.status)
        if not isinstance(self.service_status, ServiceRestorationStatus):
            self.service_status = ServiceRestorationStatus(self.service_status)

    @property
    def effective_earliest_start_hours(self) -> float:
        """Earliest simulation time at which this job may start."""
        return max(
            float(self.failure_time_hours),
            float(self.earliest_start_time_hours or 0.0),
        )

    @property
    def is_terminal(self) -> bool:
        """True when no further work should be scheduled for this job."""
        return self.status in (
            RepairStatus.COMPLETED,
            RepairStatus.FAILED,
            RepairStatus.CANCELLED,
        )

    def is_ready(self, completed_task_ids: set[str]) -> bool:
        """True if all precedence tasks are complete and the job is active."""
        if self.is_terminal:
            return False
        return all(tid in completed_task_ids for tid in self.precedence_tasks)

    def mark_eligible(self) -> None:
        """Mark the job as eligible for scheduling."""
        if self.is_terminal:
            raise ValueError(f"Cannot mark terminal job {self.task_id} as eligible")
        self.status = RepairStatus.ELIGIBLE

    def mark_scheduled(
        self,
        scheduled_start_hours: float,
        scheduled_completion_hours: float,
        *,
        resource_id: Optional[str] = None,
    ) -> None:
        """Record a planned start and completion on the coordinator clock."""
        if scheduled_completion_hours < scheduled_start_hours:
            raise ValueError("scheduled completion must not precede scheduled start")
        if self.is_terminal:
            raise ValueError(f"Cannot schedule terminal job {self.task_id}")
        self.status = RepairStatus.SCHEDULED
        self.scheduled_start_time_hours = scheduled_start_hours
        self.scheduled_completion_time_hours = scheduled_completion_hours
        if resource_id is not None:
            self.assigned_resource_id = resource_id

    def mark_started(self, actual_start_hours: float) -> None:
        """Record that execution began at a simulation time."""
        if self.status not in (RepairStatus.SCHEDULED, RepairStatus.ELIGIBLE):
            raise ValueError(
                f"Job {self.task_id} must be scheduled or eligible before starting"
            )
        self.status = RepairStatus.IN_PROGRESS
        self.start_time_hours = actual_start_hours

    def mark_completed(
        self,
        actual_completion_hours: float,
        *,
        service_restored: bool = False,
        service_status: Optional[ServiceRestorationStatus] = None,
    ) -> None:
        """Record physical completion separately from service restoration."""
        self.status = RepairStatus.COMPLETED
        self.completion_time_hours = actual_completion_hours
        if service_status is not None:
            self.service_status = service_status
        elif service_restored:
            self.service_status = ServiceRestorationStatus.RESTORED
        else:
            self.service_status = ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY
        self.unresolved_dependencies = []

    def mark_service_blocked(
        self,
        service_status: ServiceRestorationStatus,
        unresolved_dependencies: Sequence[str] = (),
    ) -> None:
        """Record why a physically repaired asset is not yet serviceable."""
        if self.status is not RepairStatus.COMPLETED:
            raise ValueError("Only a completed repair can be service-blocked")
        if service_status is ServiceRestorationStatus.RESTORED:
            raise ValueError("Use mark_service_restored for restored assets")
        self.service_status = service_status
        self.unresolved_dependencies = list(unresolved_dependencies)

    def mark_service_restored(self) -> None:
        """Record verified service restoration."""
        if self.status is not RepairStatus.COMPLETED:
            raise ValueError("Only a completed repair can be service-restored")
        self.service_status = ServiceRestorationStatus.RESTORED
        self.unresolved_dependencies = []

    def mark_failed(self, failure_info: dict[str, Any]) -> None:
        """Record a failed repair without marking it completed."""
        self.status = RepairStatus.FAILED
        self.failure_info = dict(failure_info)
        self.completion_time_hours = None
        self.service_status = ServiceRestorationStatus.NOT_RESTORED

    def cancel(self) -> None:
        """Cancel a job while preserving it in the recovery record."""
        if self.is_terminal:
            return
        self.status = RepairStatus.CANCELLED

    def reset_for_reschedule(self) -> None:
        """Clear runtime state so this job can be scheduled again."""
        self.status = RepairStatus.PENDING
        self.assigned_resource_id = None
        self.start_time_hours = None
        self.completion_time_hours = None
        self.scheduled_start_time_hours = None
        self.scheduled_completion_time_hours = None
        self.failure_info = None
        self.service_status = ServiceRestorationStatus.NOT_RESTORED
        self.unresolved_dependencies = []

    @property
    def downtime_hours(self) -> Optional[float]:
        """Hours from failure to completion (None if not complete)."""
        if self.completion_time_hours is None:
            return None
        return max(0.0, self.completion_time_hours - self.failure_time_hours)

    def to_dict(self) -> dict[str, Any]:
        """Return a checkpointable representation of this job."""
        return {
            "task_id": self.task_id,
            "asset_id": self.asset_id.value,
            "required_skill": self.required_skill,
            "duration_hours": self.duration_hours,
            "precedence_tasks": list(self.precedence_tasks),
            "asset_criticality": self.asset_criticality,
            "failure_time_hours": self.failure_time_hours,
            "status": self.status.value,
            "assigned_resource_id": self.assigned_resource_id,
            "start_time_hours": self.start_time_hours,
            "completion_time_hours": self.completion_time_hours,
            "disruption_id": self.disruption_id,
            "earliest_start_time_hours": self.earliest_start_time_hours,
            "required_units": self.required_units,
            "scheduled_start_time_hours": self.scheduled_start_time_hours,
            "scheduled_completion_time_hours": self.scheduled_completion_time_hours,
            "failure_info": dict(self.failure_info) if self.failure_info else None,
            "service_status": self.service_status.value,
            "unresolved_dependencies": list(self.unresolved_dependencies),
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> RepairTask:
        """Restore a job from a checkpoint record."""
        return cls(
            task_id=str(record["task_id"]),
            asset_id=AssetId(str(record["asset_id"])),
            required_skill=str(record["required_skill"]),
            duration_hours=float(record["duration_hours"]),
            precedence_tasks=list(record.get("precedence_tasks") or []),
            asset_criticality=float(record.get("asset_criticality", 0.5)),
            failure_time_hours=float(record.get("failure_time_hours", 0.0)),
            status=RepairStatus(record.get("status", RepairStatus.PENDING.value)),
            assigned_resource_id=record.get("assigned_resource_id"),
            start_time_hours=record.get("start_time_hours"),
            completion_time_hours=record.get("completion_time_hours"),
            disruption_id=record.get("disruption_id"),
            earliest_start_time_hours=record.get("earliest_start_time_hours"),
            required_units=int(record.get("required_units", 1)),
            scheduled_start_time_hours=record.get("scheduled_start_time_hours"),
            scheduled_completion_time_hours=record.get(
                "scheduled_completion_time_hours"
            ),
            failure_info=(
                dict(record["failure_info"]) if record.get("failure_info") else None
            ),
            service_status=ServiceRestorationStatus(
                record.get(
                    "service_status", ServiceRestorationStatus.NOT_RESTORED.value
                )
            ),
            unresolved_dependencies=list(
                record.get("unresolved_dependencies") or []
            ),
        )
