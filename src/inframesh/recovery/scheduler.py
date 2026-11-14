"""Recovery scheduler.

Assigns repair resources to repair tasks according to a selected policy,
producing a feasible repair schedule. Travel time between depots is
approximated using a distance/speed model.

Gate: feasible schedules and paired comparison under fixed resources.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .policy import (
    RecoveryPolicy,
    PolicyResult,
    RepairSchedule,
    PolicyType,
)
from .repair_resource import RepairResource, travel_time_hours
from .repair_task import RepairTask, RepairStatus


@dataclass
class ScheduleResult:
    """Result of scheduling repair tasks.

    Attributes:
        policy_type: policy used.
        policy_result: detailed policy result with schedules.
        makespan_hours: time to complete all tasks.
        total_downtime_hours: sum of downtime across all assets.
        resource_utilization: fraction of time each resource was busy.
        all_tasks_completed: True if all tasks were scheduled.
    """

    policy_type: PolicyType
    policy_result: PolicyResult
    makespan_hours: float
    total_downtime_hours: float
    resource_utilization: dict[str, float]
    all_tasks_completed: bool


class Scheduler:
    """Schedules repair tasks onto resources using a recovery policy.

    The scheduler advances simulation time in discrete steps. At each
    step, it identifies ready tasks (precedence complete) and assigns
    them to idle resources according to the policy. Repair durations
    include travel time from the resource's depot to the task asset.

    The schedule is deterministic: given the same tasks, resources,
    and policy, the same schedule is produced.
    """

    def __init__(
        self,
        policy: RecoveryPolicy,
        resources: list[RepairResource],
        depot_distances_km: Optional[dict[str, dict[str, float]]] = None,
    ) -> None:
        self.policy = policy
        self.resources = list(resources)
        self.depot_distances_km = depot_distances_km or {}
        self.tasks: dict[str, RepairTask] = {}
        self.completed_task_ids: set[str] = set()
        self.current_time_hours: float = 0.0

    def add_task(self, task: RepairTask) -> None:
        """Add a repair task to be scheduled."""
        self.tasks[task.task_id] = task

    def _resource_available_at(
        self, resource: RepairResource, time_hours: float
    ) -> bool:
        """True if resource is idle or available before time_hours."""
        if resource.is_idle:
            return resource.available_from_hours <= time_hours
        return False

    def _travel_time_to_task(
        self, resource: RepairResource, task: RepairTask
    ) -> float:
        """Approximate travel time from resource depot to task location."""
        # Use task asset_id as the location proxy for travel distance
        depot_id = resource.depot_id or "depot:default"
        return travel_time_hours(
            depot_id,
            str(task.asset_id.value),
            depot_distances_km=self.depot_distances_km,
        )

    def schedule(self, max_steps: int = 10000) -> ScheduleResult:
        """Produce a complete repair schedule.

        Advances time in event-driven steps. At each step:
        1. Complete any tasks whose completion time has been reached.
        2. Identify ready tasks (precedence complete, not yet assigned).
        3. For each idle resource, ask the policy for the next task.
        4. Assign the task, accounting for travel time.
        5. Advance time to the next task completion.

        Returns a ScheduleResult with the full schedule.

        Raises:
            RuntimeError: if no progress can be made (deadlock).
        """
        result = self.policy.create_result()

        assigned_task_ids: set[str] = set()

        steps = 0
        while steps < max_steps:
            steps += 1

            # 1. Complete tasks whose completion time has been reached.
            for resource in self.resources:
                if not resource.is_idle:
                    task = self.tasks[resource.current_task_id]
                    completion = (
                        resource.task_start_time_hours or 0.0
                    ) + task.duration_hours
                    if self.current_time_hours >= completion:
                        task.status = RepairStatus.COMPLETED
                        task.completion_time_hours = completion
                        self.completed_task_ids.add(task.task_id)
                        assigned_task_ids.discard(task.task_id)
                        resource.release()

            # Check if all tasks are done.
            remaining = [
                t
                for t in self.tasks.values()
                if t.task_id not in self.completed_task_ids
            ]
            if not remaining:
                break

            # 2. Identify ready tasks (precedence complete, not assigned).
            pending_tasks = [
                t
                for t in remaining
                if t.task_id not in assigned_task_ids
            ]
            ready_tasks = [
                t for t in pending_tasks if t.is_ready(self.completed_task_ids)
            ]

            if not ready_tasks:
                # No ready tasks. If there are running tasks, advance to
                # their completion. Otherwise it's a deadlock.
                running = [r for r in self.resources if not r.is_idle]
                if running:
                    next_completion = min(
                        (r.task_start_time_hours or 0.0)
                        + self.tasks[r.current_task_id].duration_hours
                        for r in running
                    )
                    self.current_time_hours = next_completion
                    continue
                break

            # 3. Assign tasks to idle resources.
            idle_resources = [r for r in self.resources if r.is_idle]
            if not idle_resources:
                # All resources busy: advance to next completion.
                next_completion = min(
                    (r.task_start_time_hours or 0.0)
                    + self.tasks[r.current_task_id].duration_hours
                    for r in self.resources
                    if not r.is_idle
                )
                self.current_time_hours = next_completion
                continue

            # Build dependencies mapping for dependency-aware policy.
            dependencies = {
                str(t.asset_id.value): [
                    str(pt) for pt in t.precedence_tasks
                ]
                for t in self.tasks.values()
            }

            for resource in idle_resources:
                next_task = self.policy.select_next_task(
                    pending_tasks=ready_tasks,
                    available_resources=idle_resources,
                    completed_task_ids=self.completed_task_ids,
                    current_time_hours=self.current_time_hours,
                    dependencies=dependencies,
                )

                if next_task is None or next_task.task_id in assigned_task_ids:
                    continue

                # Calculate start time (max of current time, resource
                # available) + travel time.
                travel_time = self._travel_time_to_task(resource, next_task)
                start_time = max(
                    self.current_time_hours,
                    resource.available_from_hours,
                ) + travel_time
                completion_time = start_time + next_task.duration_hours

                # Assign.
                resource.assign(next_task.task_id, start_time)
                next_task.status = RepairStatus.IN_PROGRESS
                next_task.start_time_hours = start_time
                assigned_task_ids.add(next_task.task_id)

                schedule = RepairSchedule(
                    task_id=next_task.task_id,
                    resource_id=resource.resource_id,
                    start_time_hours=start_time,
                    completion_time_hours=completion_time,
                )
                result.add_schedule(schedule)

            # 5. Advance time to the next task completion.
            running = [r for r in self.resources if not r.is_idle]
            if running:
                next_completion = min(
                    (r.task_start_time_hours or 0.0)
                    + self.tasks[r.current_task_id].duration_hours
                    for r in running
                )
                self.current_time_hours = next_completion
            else:
                break

        # Build final result.
        total_downtime = 0.0
        for task in self.tasks.values():
            if task.status == RepairStatus.COMPLETED:
                dt = task.downtime_hours or 0.0
                total_downtime += dt
            else:
                # Not completed: downtime from failure to current time.
                total_downtime += max(
                    0.0, self.current_time_hours - task.failure_time_hours
                )

        # Resource utilization.
        resource_utilization: dict[str, float] = {}
        total_time = max(self.current_time_hours, 0.001)
        for resource in self.resources:
            busy_time = sum(
                s.duration_hours
                for s in result.schedules
                if s.resource_id == resource.resource_id
            )
            resource_utilization[resource.resource_id] = (
                busy_time / total_time if total_time > 0 else 0.0
            )

        all_completed = all(
            t.status == RepairStatus.COMPLETED for t in self.tasks.values()
        )

        result.tasks_completed = sum(
            1 for t in self.tasks.values() if t.status == RepairStatus.COMPLETED
        )
        result.tasks_pending = len(self.tasks) - result.tasks_completed

        return ScheduleResult(
            policy_type=self.policy.policy_type,
            policy_result=result,
            makespan_hours=self.current_time_hours,
            total_downtime_hours=total_downtime,
            resource_utilization=resource_utilization,
            all_tasks_completed=all_completed,
        )

    def compare_policies(
        self,
        policies: list[RecoveryPolicy],
    ) -> dict[PolicyType, ScheduleResult]:
        """Run the same tasks with multiple policies and return results.

        Useful for paired comparison (FIFO vs dependency-aware, etc.)
        under identical resources.
        """
        results: dict[PolicyType, ScheduleResult] = {}
        for policy in policies:
            # Fresh scheduler with same tasks and resources
            scheduler = Scheduler(
                policy=policy,
                resources=self.resources,
                depot_distances_km=self.depot_distances_km,
            )
            for task in self.tasks.values():
                scheduler.add_task(task)
            results[policy.policy_type] = scheduler.schedule()
        return results
