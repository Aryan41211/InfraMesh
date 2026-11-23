"""Recovery scheduler.

Assigns repair resources to repair tasks according to a selected policy,
producing a feasible repair schedule. Travel time between depots is
approximated using a distance/speed model.

The scheduler is a planning component: it emits deterministic
:class:`RepairSchedule` records using simulation time (hours since t0).
Runtime execution is driven by the Prompt 4B coordinator clock and event
queue; this class never reads wall-clock time.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from .eligibility import (
    ServiceRestorationCheck,
    apply_service_restoration,
)
from .policy import (
    CriticalityFirstPolicy,
    DependencyAwarePolicy,
    FIFOPolicy,
    PolicyResult,
    PolicyType,
    RecoveryPolicy,
    RepairSchedule,
    ShortestDurationPolicy,
)
from .repair_resource import RepairResource, travel_time_hours
from .repair_task import RepairTask, RepairStatus


@dataclass
class ScheduleResult:
    """Result of scheduling repair tasks.

    Attributes:
        policy_type: policy used.
        policy_result: detailed policy result with schedules.
        makespan_hours: simulation time to complete all tasks.
        total_downtime_hours: sum of asset downtime in asset-hours.
        resource_utilization: fraction of time each resource was busy.
        all_tasks_completed: True if all tasks were scheduled and completed.
    """

    policy_type: PolicyType
    policy_result: PolicyResult
    makespan_hours: float
    total_downtime_hours: float
    resource_utilization: dict[str, float]
    all_tasks_completed: bool


_POLICY_FACTORIES: dict[PolicyType, type[RecoveryPolicy]] = {
    PolicyType.FIFO: FIFOPolicy,
    PolicyType.SHORTEST_DURATION: ShortestDurationPolicy,
    PolicyType.CRITICALITY_FIRST: CriticalityFirstPolicy,
    PolicyType.DEPENDENCY_AWARE: DependencyAwarePolicy,
}

RestorationChecker = Callable[
    [RepairTask, float],
    ServiceRestorationCheck,
]


class Scheduler:
    """Schedules repair tasks onto resources using a recovery policy.

    The scheduler advances simulation time in event-driven steps. At each
    step, it completes finished assignments, identifies ready tasks, and
    assigns them to resources whose skill and capacity can serve them.
    Assignments are recorded on both the resource and the task, so the
    resulting state is checkpointable.
    """

    def __init__(
        self,
        policy: RecoveryPolicy,
        resources: list[RepairResource],
        depot_distances_km: Optional[dict[str, dict[str, float]]] = None,
        restoration_checker: Optional[RestorationChecker] = None,
    ) -> None:
        self.policy = policy
        self.resources = sorted(list(resources), key=lambda r: r.resource_id)
        self.depot_distances_km = dict(depot_distances_km or {})
        self.restoration_checker = restoration_checker
        self.tasks: dict[str, RepairTask] = {}
        self.completed_task_ids: set[str] = set()
        self.failed_task_ids: set[str] = set()
        self.current_time_hours: float = 0.0
        self._failing_task_ids: set[str] = set()
        self._initial_availability = {
            resource.resource_id: resource.available_from_hours
            for resource in self.resources
        }

    def add_task(self, task: RepairTask) -> None:
        """Add a repair task to be scheduled."""
        if task.task_id in self.tasks:
            raise ValueError(f"Duplicate repair task: {task.task_id}")
        self.tasks[task.task_id] = task

    def schedule(
        self,
        max_steps: int = 10000,
        failing_task_ids: Optional[set[str]] = None,
    ) -> ScheduleResult:
        """Produce a complete repair schedule.

        Assignments are created before execution begins, completion is
        processed at the assignment's simulation-time completion, and
        capacity is released on both completion and failure.

        Raises:
            RuntimeError: if no progress can be made (deadlock).
        """
        self._failing_task_ids = set(failing_task_ids or ())
        self._reset_inputs()
        result = self.policy.create_result()

        steps = 0
        while steps < max_steps:
            steps += 1

            self._complete_due_assignments()

            pending = [
                t
                for t in self._sorted_tasks()
                if not t.is_terminal and t.task_id not in self.failed_task_ids
            ]
            if not pending:
                break

            assigned_task_ids = self._assigned_task_ids()
            ready_tasks = [
                t
                for t in pending
                if t.task_id not in assigned_task_ids
                and t.is_ready(self.completed_task_ids)
            ]

            if not ready_tasks:
                next_completion = self._next_completion()
                if next_completion is None:
                    unresolved = [
                        t
                        for t in pending
                        if not t.is_ready(self.completed_task_ids)
                    ]
                    if unresolved and all(
                        any(p in self.failed_task_ids for p in t.precedence_tasks)
                        for t in unresolved
                    ):
                        # Dependants of failed tasks stay pending; this is a
                        # legitimate unresolved dependency, not a cycle.
                        break
                    raise RuntimeError(
                        "deadlock: no ready repair tasks and no running "
                        "repairs; unresolved: "
                        f"{sorted(t.task_id for t in unresolved)}"
                    )
                self.current_time_hours = next_completion
                continue

            dependencies = self._dependency_map()
            for resource in self.resources:
                available = [
                    t
                    for t in ready_tasks
                    if resource.can_assign(
                        t.required_skill,
                        t.required_units,
                        self.current_time_hours,
                    )
                ]
                if not available:
                    continue
                next_task = self.policy.select_next_task(
                    pending_tasks=available,
                    available_resources=[resource],
                    completed_task_ids=self.completed_task_ids,
                    current_time_hours=self.current_time_hours,
                    dependencies=dependencies,
                )
                if next_task is None or next_task.task_id in assigned_task_ids:
                    continue

                travel_time = self._travel_time_to_task(resource, next_task)
                start_time = max(
                    self.current_time_hours,
                    resource.available_from_hours,
                    next_task.effective_earliest_start_hours,
                ) + travel_time
                completion_time = start_time + next_task.duration_hours

                resource.assign(
                    next_task.task_id,
                    start_time,
                    completion_time,
                    units=next_task.required_units,
                )
                next_task.mark_scheduled(
                    start_time,
                    completion_time,
                    resource_id=resource.resource_id,
                )
                next_task.mark_started(start_time)
                assigned_task_ids.add(next_task.task_id)
                ready_tasks = [
                    t for t in ready_tasks if t.task_id != next_task.task_id
                ]

                result.add_schedule(
                    RepairSchedule(
                        task_id=next_task.task_id,
                        resource_id=resource.resource_id,
                        start_time_hours=start_time,
                        completion_time_hours=completion_time,
                    )
                )

            next_completion = self._next_completion()
            if next_completion is None:
                break
            self.current_time_hours = next_completion
        else:
            raise RuntimeError(
                f"deadlock: scheduling did not converge in {max_steps} steps"
            )

        for task in self._sorted_tasks():
            if task.status in (RepairStatus.SCHEDULED, RepairStatus.IN_PROGRESS):
                self._fail_assignment(task, "scheduler step limit reached")

        result.tasks_completed = len(self.completed_task_ids)
        result.tasks_pending = len(self.tasks) - result.tasks_completed
        result.total_downtime_hours = sum(
            task.downtime_hours or 0.0
            for task in self._sorted_tasks()
            if task.status is RepairStatus.COMPLETED
        )

        return ScheduleResult(
            policy_type=self.policy.policy_type,
            policy_result=result,
            makespan_hours=self.current_time_hours,
            total_downtime_hours=result.total_downtime_hours,
            resource_utilization=self._resource_utilization(result),
            all_tasks_completed=all(
                t.status is RepairStatus.COMPLETED
                for t in self._sorted_tasks()
            ),
        )

    def schedule_with_failures(
        self,
        failing_task_ids: set[str],
        max_steps: int = 10000,
    ) -> ScheduleResult:
        """Schedule while forcing the named assignments to fail."""
        return self.schedule(
            max_steps=max_steps, failing_task_ids=failing_task_ids
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a checkpointable representation of scheduler state."""
        return {
            "policy_type": self.policy.policy_type.value,
            "resources": [r.to_dict() for r in self.resources],
            "tasks": [t.to_dict() for t in self._sorted_tasks()],
            "completed_task_ids": sorted(self.completed_task_ids),
            "failed_task_ids": sorted(self.failed_task_ids),
            "current_time_hours": self.current_time_hours,
            "depot_distances_km": {
                depot: dict(distances)
                for depot, distances in sorted(self.depot_distances_km.items())
            },
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> Scheduler:
        """Restore a scheduler from a checkpoint record."""
        policy_type = PolicyType(record["policy_type"])
        scheduler = cls(
            policy=_POLICY_FACTORIES[policy_type](),
            resources=[
                RepairResource.from_dict(item)
                for item in record.get("resources", [])
            ],
            depot_distances_km=record.get("depot_distances_km"),
        )
        for item in record.get("tasks", []):
            scheduler.add_task(RepairTask.from_dict(item))
        scheduler.completed_task_ids = set(record.get("completed_task_ids", []))
        scheduler.failed_task_ids = set(record.get("failed_task_ids", []))
        scheduler.current_time_hours = float(
            record.get("current_time_hours", 0.0)
        )
        return scheduler

    def _reset_inputs(self) -> None:
        """Reset shared task/resource objects before a planning run."""
        self.completed_task_ids.clear()
        self.failed_task_ids.clear()
        self.current_time_hours = 0.0
        for task in self._sorted_tasks():
            task.reset_for_reschedule()
        for resource in self.resources:
            resource.reset_for_reschedule(
                self._initial_availability[resource.resource_id]
            )

    def _sorted_tasks(self) -> list[RepairTask]:
        """Return tasks in stable task-ID order."""
        return [self.tasks[task_id] for task_id in sorted(self.tasks)]

    def _assigned_task_ids(self) -> set[str]:
        return {
            assignment.task_id
            for resource in self.resources
            for assignment in resource.assignments
        }

    def _next_completion(self) -> Optional[float]:
        times = [
            assignment.completion_time_hours
            for resource in self.resources
            for assignment in resource.assignments
        ]
        times.extend(
            resource.available_from_hours
            for resource in self.resources
            if resource.is_idle
            and resource.available_from_hours > self.current_time_hours
        )
        return min(times) if times else None

    def _complete_due_assignments(self) -> None:
        for resource in self.resources:
            for assignment in list(resource.assignments):
                if assignment.completion_time_hours > self.current_time_hours:
                    continue
                task = self.tasks[assignment.task_id]
                if task.task_id in self._failing_task_ids:
                    self._fail_assignment(task, "injected repair failure")
                else:
                    task.mark_completed(
                        assignment.completion_time_hours,
                        service_restored=False,
                    )
                    if self.restoration_checker is not None:
                        check = self.restoration_checker(
                            task,
                            assignment.completion_time_hours,
                        )
                        apply_service_restoration(task, check)
                    self.completed_task_ids.add(task.task_id)
                    resource.release(
                        task.task_id,
                        completion_time_hours=assignment.completion_time_hours,
                    )

    def _fail_assignment(self, task: RepairTask, reason: str) -> None:
        task.mark_failed({"error_class": "RepairFailure", "message": reason})
        self.failed_task_ids.add(task.task_id)
        for resource in self.resources:
            for assignment in list(resource.assignments):
                if assignment.task_id == task.task_id:
                    resource.release(
                        task.task_id,
                        completion_time_hours=self.current_time_hours,
                    )

    def _dependency_map(self) -> dict[str, list[str]]:
        """Build asset_id -> downstream asset IDs from task precedence."""
        task_to_asset = {
            task_id: str(task.asset_id.value)
            for task_id, task in self.tasks.items()
        }
        dependencies: dict[str, list[str]] = {
            str(task.asset_id.value): [] for task in self._sorted_tasks()
        }
        for task in self._sorted_tasks():
            downstream = str(task.asset_id.value)
            for predecessor in sorted(task.precedence_tasks):
                upstream = task_to_asset.get(predecessor)
                if upstream is not None and downstream not in dependencies[upstream]:
                    dependencies[upstream].append(downstream)
        return dependencies

    def _travel_time_to_task(
        self, resource: RepairResource, task: RepairTask
    ) -> float:
        """Approximate travel time from resource depot to task location."""
        depot_id = resource.depot_id or "depot:default"
        return travel_time_hours(
            depot_id,
            str(task.asset_id.value),
            depot_distances_km=self.depot_distances_km,
        )

    def _resource_utilization(self, result: PolicyResult) -> dict[str, float]:
        """Compute busy fraction per resource over the makespan."""
        total_time = max(self.current_time_hours, 0.001)
        utilization: dict[str, float] = {}
        for resource in self.resources:
            busy_time = sum(
                schedule.duration_hours
                for schedule in sorted(
                    result.schedules,
                    key=lambda s: (s.resource_id, s.start_time_hours, s.task_id),
                )
                if schedule.resource_id == resource.resource_id
            )
            utilization[resource.resource_id] = busy_time / total_time
        return dict(sorted(utilization.items()))

    def compare_policies(
        self,
        policies: list[RecoveryPolicy],
    ) -> dict[PolicyType, ScheduleResult]:
        """Run the same tasks with multiple policies under identical inputs."""
        results: dict[PolicyType, ScheduleResult] = {}
        for policy in policies:
            scheduler = Scheduler(
                policy=policy,
                resources=[
                    RepairResource.from_dict(resource.to_dict())
                    for resource in self.resources
                ],
                depot_distances_km=self.depot_distances_km,
                restoration_checker=self.restoration_checker,
            )
            for task in self._sorted_tasks():
                scheduler.add_task(RepairTask.from_dict(task.to_dict()))
            results[policy.policy_type] = scheduler.schedule()
        return results
