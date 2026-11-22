"""Recovery policy base class and concrete policies.

A recovery policy decides which pending repair task to assign to an
available resource. Supported policies:

* FIFO: first failed, first repaired.
* Shortest-duration: shortest repair task first.
* Criticality-first: most critical asset first.
* Dependency-aware greedy: task that unblocks the most downstream
  dependent assets first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


from .repair_task import RepairTask


class PolicyType(str, Enum):
    """Recovery policy types."""

    FIFO = "fifo"
    SHORTEST_DURATION = "shortest_duration"
    CRITICALITY_FIRST = "criticality_first"
    DEPENDENCY_AWARE = "dependency_aware"


@dataclass
class RepairSchedule:
    """A single repair schedule entry.

    Attributes:
        task_id: task being repaired.
        resource_id: resource assigned.
        start_time_hours: when repair starts.
        completion_time_hours: when repair completes.
    """

    task_id: str
    resource_id: str
    start_time_hours: float
    completion_time_hours: float

    @property
    def duration_hours(self) -> float:
        return self.completion_time_hours - self.start_time_hours


@dataclass
class PolicyResult:
    """Result of applying a recovery policy.

    Attributes:
        policy_type: policy used.
        schedules: list of repair schedule entries.
        total_repair_time_hours: makespan (time to complete all tasks).
        total_downtime_hours: sum of downtime across all assets.
        tasks_completed: number of tasks completed.
        tasks_pending: number of tasks not completed.
    """

    policy_type: PolicyType
    schedules: list[RepairSchedule] = field(default_factory=list)
    total_repair_time_hours: float = 0.0
    total_downtime_hours: float = 0.0
    tasks_completed: int = 0
    tasks_pending: int = 0

    def add_schedule(self, schedule: RepairSchedule) -> None:
        self.schedules.append(schedule)
        self.total_repair_time_hours = max(
            self.total_repair_time_hours, schedule.completion_time_hours
        )


class RecoveryPolicy:
    """Base class for recovery policies.

    Subclasses implement `select_next_task()` to choose which pending
    task to assign to an available resource.
    """

    def __init__(self, policy_type: PolicyType) -> None:
        self.policy_type = policy_type

    def select_next_task(
        self,
        pending_tasks: list[RepairTask],
        available_resources: list,
        completed_task_ids: set[str],
        current_time_hours: float,
        dependencies: Optional[dict[str, list[str]]] = None,
    ) -> Optional[RepairTask]:
        """Select the next task to repair.

        Args:
            pending_tasks: tasks that are ready (precedence complete).
            available_resources: resources that are idle.
            completed_task_ids: IDs of completed tasks.
            current_time_hours: current simulation time.
            dependencies: mapping of asset_id -> list of dependent
                asset IDs (for dependency-aware policy).

        Returns:
            The selected task, or None if no task can be selected.
        """
        raise NotImplementedError

    def create_result(self) -> PolicyResult:
        """Create an empty result for this policy."""
        return PolicyResult(policy_type=self.policy_type)


class FIFOPolicy(RecoveryPolicy):
    """First-in, first-out: repair tasks in failure order."""

    def __init__(self) -> None:
        super().__init__(PolicyType.FIFO)

    def select_next_task(
        self,
        pending_tasks: list[RepairTask],
        available_resources: list,
        completed_task_ids: set[str],
        current_time_hours: float,
        dependencies: Optional[dict[str, list[str]]] = None,
    ) -> Optional[RepairTask]:
        ready = [t for t in pending_tasks if t.is_ready(completed_task_ids)]
        if not ready:
            return None
        # Stable tie-break: failure time, then task ID lexicographically.
        ready.sort(key=lambda t: (t.failure_time_hours, t.task_id))
        return ready[0]


class ShortestDurationPolicy(RecoveryPolicy):
    """Shortest repair task first."""

    def __init__(self) -> None:
        super().__init__(PolicyType.SHORTEST_DURATION)

    def select_next_task(
        self,
        pending_tasks: list[RepairTask],
        available_resources: list,
        completed_task_ids: set[str],
        current_time_hours: float,
        dependencies: Optional[dict[str, list[str]]] = None,
    ) -> Optional[RepairTask]:
        ready = [t for t in pending_tasks if t.is_ready(completed_task_ids)]
        if not ready:
            return None
        # Stable tie-break: duration, then task ID lexicographically.
        ready.sort(key=lambda t: (t.duration_hours, t.task_id))
        return ready[0]


class CriticalityFirstPolicy(RecoveryPolicy):
    """Most critical asset first."""

    def __init__(self) -> None:
        super().__init__(PolicyType.CRITICALITY_FIRST)

    def select_next_task(
        self,
        pending_tasks: list[RepairTask],
        available_resources: list,
        completed_task_ids: set[str],
        current_time_hours: float,
        dependencies: Optional[dict[str, list[str]]] = None,
    ) -> Optional[RepairTask]:
        ready = [t for t in pending_tasks if t.is_ready(completed_task_ids)]
        if not ready:
            return None
        # Descending criticality, then ascending task ID; negate the numeric
        # key so the secondary tie-break remains deterministic.
        ready.sort(key=lambda t: (-t.asset_criticality, t.task_id))
        return ready[0]


class DependencyAwarePolicy(RecoveryPolicy):
    """Repair task that unblocks the most downstream assets first.

    Uses the dependency graph to count how many assets depend (directly
    or transitively) on each task's target asset. Tasks with more
    downstream dependents are prioritised.
    """

    def __init__(self) -> None:
        super().__init__(PolicyType.DEPENDENCY_AWARE)

    def select_next_task(
        self,
        pending_tasks: list[RepairTask],
        available_resources: list,
        completed_task_ids: set[str],
        current_time_hours: float,
        dependencies: Optional[dict[str, list[str]]] = None,
    ) -> Optional[RepairTask]:
        ready = [t for t in pending_tasks if t.is_ready(completed_task_ids)]
        if not ready:
            return None

        dependencies = dependencies or {}

        def count_downstream(asset_id: str, visited: set[str]) -> int:
            count = 0
            for dep in dependencies.get(asset_id, []):
                if dep not in visited:
                    visited.add(dep)
                    count += 1 + count_downstream(dep, visited)
            return count

        # Descending downstream count, then descending criticality, then
        # ascending task ID. Negating numeric keys keeps the task-ID
        # tie-break in ascending order instead of reversing it.
        ready.sort(
            key=lambda t: (
                -count_downstream(str(t.asset_id.value), set()),
                -t.asset_criticality,
                t.task_id,
            )
        )
        return ready[0]
