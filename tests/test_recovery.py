"""Tests for recovery/ module: repair tasks, resources, and policies.

Tests verify:
* Repair task creation and readiness (precedence)
* Repair resource assignment and release
* FIFO policy: earliest failure first
* Shortest-duration policy: shortest task first
* Criticality-first policy: highest criticality first
* Dependency-aware policy: most downstream dependents first
* Scheduler produces feasible schedules
* Policy comparison under identical resources
"""

from __future__ import annotations

import pytest

from domain.ids import AssetId

from recovery.repair_task import RepairTask, RepairStatus
from recovery.repair_resource import RepairResource, Skill, travel_time_hours
from recovery.policy import (
    RecoveryPolicy,
    PolicyResult,
    RepairSchedule,
    PolicyType,
    FIFOPolicy,
    ShortestDurationPolicy,
    CriticalityFirstPolicy,
    DependencyAwarePolicy,
)
from recovery.scheduler import Scheduler, ScheduleResult


# ---------------------------------------------------------------------------
# Repair task tests
# ---------------------------------------------------------------------------


def test_repair_task_creation():
    """Create a repair task with default values."""
    task = RepairTask(
        task_id="task:1",
        asset_id=AssetId("asset:a1"),
        required_skill="electrical",
        duration_hours=4.0,
    )
    assert task.task_id == "task:1"
    assert task.asset_id == AssetId("asset:a1")
    assert task.required_skill == "electrical"
    assert task.duration_hours == 4.0
    assert task.status == RepairStatus.PENDING
    assert task.precedence_tasks == []
    assert task.asset_criticality == 0.5


def test_repair_task_readiness():
    """Task is ready when all precedence tasks are complete."""
    task = RepairTask(
        task_id="task:1",
        asset_id=AssetId("asset:a1"),
        required_skill="electrical",
        duration_hours=4.0,
        precedence_tasks=["task:0"],
    )
    assert task.is_ready(set()) is False
    assert task.is_ready({"task:0"}) is True


def test_repair_task_invalid_duration():
    """Negative duration raises ValueError."""
    with pytest.raises(ValueError, match="duration_hours must be non-negative"):
        RepairTask(
            task_id="task:1",
            asset_id=AssetId("asset:a1"),
            required_skill="electrical",
            duration_hours=-1.0,
        )


def test_repair_task_invalid_criticality():
    """Criticality outside [0,1] raises ValueError."""
    with pytest.raises(ValueError, match="asset_criticality must be in"):
        RepairTask(
            task_id="task:1",
            asset_id=AssetId("asset:a1"),
            required_skill="electrical",
            duration_hours=4.0,
            asset_criticality=1.5,
        )


def test_repair_task_downtime():
    """Downtime is completion time minus failure time."""
    task = RepairTask(
        task_id="task:1",
        asset_id=AssetId("asset:a1"),
        required_skill="electrical",
        duration_hours=4.0,
        failure_time_hours=10.0,
    )
    assert task.downtime_hours is None
    task.status = RepairStatus.COMPLETED
    task.completion_time_hours = 20.0
    assert task.downtime_hours == 10.0


# ---------------------------------------------------------------------------
# Repair resource tests
# ---------------------------------------------------------------------------


def test_repair_resource_creation():
    """Create a repair resource."""
    skill = Skill(name="electrical", proficiency=1.0)
    resource = RepairResource(
        resource_id="resource:r1",
        skill=skill,
        quantity=2,
        depot_id="depot:d1",
    )
    assert resource.resource_id == "resource:r1"
    assert resource.skill.name == "electrical"
    assert resource.quantity == 2
    assert resource.is_idle is True


def test_repair_resource_assign_release():
    """Assign and release a resource."""
    skill = Skill(name="water", proficiency=0.9)
    resource = RepairResource(
        resource_id="resource:r1",
        skill=skill,
    )
    resource.assign("task:1", 5.0)
    assert resource.is_idle is False
    assert resource.current_task_id == "task:1"
    assert resource.task_start_time_hours == 5.0
    resource.release()
    assert resource.is_idle is True


def test_travel_time_same_depot():
    """Travel time between same depot is zero."""
    assert travel_time_hours("depot:a", "depot:a") == 0.0


def test_travel_time_distance():
    """Travel time = distance / speed."""
    t = travel_time_hours("depot:a", "depot:b", travel_speed_kmh=40.0)
    assert t == pytest.approx(10.0 / 40.0)  # default 10 km


# ---------------------------------------------------------------------------
# Policy tests
# ---------------------------------------------------------------------------


def _make_task(
    task_id: str,
    asset_id: str,
    skill: str,
    duration: float,
    failure_time: float,
    criticality: float,
    precedence: list[str] = None,
) -> RepairTask:
    return RepairTask(
        task_id=task_id,
        asset_id=AssetId(asset_id),
        required_skill=skill,
        duration_hours=duration,
        failure_time_hours=failure_time,
        asset_criticality=criticality,
        precedence_tasks=precedence or [],
    )


def test_fifo_policy_selects_earliest_failure():
    """FIFO selects the task with earliest failure time."""
    policy = FIFOPolicy()
    t1 = _make_task("t1", "a1", "electrical", 4.0, 10.0, 0.5)
    t2 = _make_task("t2", "a2", "electrical", 2.0, 5.0, 0.9)
    tasks = [t1, t2]
    selected = policy.select_next_task(tasks, [], set(), 0.0)
    assert selected is t2  # earlier failure


def test_shortest_duration_policy_selects_shortest():
    """Shortest-duration selects the task with shortest duration."""
    policy = ShortestDurationPolicy()
    t1 = _make_task("t1", "a1", "electrical", 8.0, 10.0, 0.5)
    t2 = _make_task("t2", "a2", "electrical", 2.0, 10.0, 0.5)
    tasks = [t1, t2]
    selected = policy.select_next_task(tasks, [], set(), 0.0)
    assert selected is t2  # shorter duration


def test_criticality_first_policy_selects_highest_criticality():
    """Criticality-first selects the task with highest criticality."""
    policy = CriticalityFirstPolicy()
    t1 = _make_task("t1", "a1", "electrical", 4.0, 10.0, 0.3)
    t2 = _make_task("t2", "a2", "electrical", 4.0, 10.0, 0.9)
    tasks = [t1, t2]
    selected = policy.select_next_task(tasks, [], set(), 0.0)
    assert selected is t2  # higher criticality


def test_dependency_aware_policy_selects_most_downstream():
    """Dependency-aware selects task with most downstream dependents."""
    policy = DependencyAwarePolicy()
    t1 = _make_task("t1", "a1", "electrical", 4.0, 10.0, 0.5)
    t2 = _make_task("t2", "a2", "electrical", 4.0, 10.0, 0.5)
    tasks = [t1, t2]

    # a1 has 3 downstream dependents, a2 has 1
    dependencies = {
        "a1": ["a3", "a4", "a5"],
        "a2": ["a6"],
    }
    selected = policy.select_next_task(
        tasks, [], set(), 0.0, dependencies=dependencies
    )
    assert selected is t1  # more downstream dependents


def test_policy_selects_ready_tasks_only():
    """Policy only selects tasks whose precedence is complete."""
    policy = FIFOPolicy()
    t1 = _make_task("t1", "a1", "electrical", 4.0, 10.0, 0.5, precedence=["t0"])
    t2 = _make_task("t2", "a2", "electrical", 4.0, 5.0, 0.5)
    tasks = [t1, t2]
    selected = policy.select_next_task(tasks, [], set(), 0.0)
    assert selected is t2  # t1 not ready (precedence not complete)


def test_policy_no_ready_tasks_returns_none():
    """Policy returns None when no tasks are ready."""
    policy = FIFOPolicy()
    t1 = _make_task("t1", "a1", "electrical", 4.0, 10.0, 0.5, precedence=["t0"])
    selected = policy.select_next_task([t1], [], set(), 0.0)
    assert selected is None


# ---------------------------------------------------------------------------
# Scheduler tests
# ---------------------------------------------------------------------------


def test_scheduler_feasible_schedule():
    """Scheduler produces a feasible schedule for simple tasks."""
    scheduler = Scheduler(
        policy=FIFOPolicy(),
        resources=[
            RepairResource(
                resource_id="r1",
                skill=Skill(name="electrical"),
            )
        ],
    )
    scheduler.add_task(
        _make_task("t1", "a1", "electrical", 4.0, 0.0, 0.5)
    )
    scheduler.add_task(
        _make_task("t2", "a2", "electrical", 2.0, 1.0, 0.5)
    )

    result = scheduler.schedule()

    assert result.all_tasks_completed is True
    assert result.makespan_hours > 0
    assert len(result.policy_result.schedules) == 2


def test_scheduler_all_tasks_completed_status():
    """All tasks are marked completed after scheduling."""
    scheduler = Scheduler(
        policy=FIFOPolicy(),
        resources=[
            RepairResource(
                resource_id="r1",
                skill=Skill(name="electrical"),
            )
        ],
    )
    scheduler.add_task(
        _make_task("t1", "a1", "electrical", 1.0, 0.0, 0.5)
    )
    result = scheduler.schedule()

    assert result.all_tasks_completed is True
    assert scheduler.tasks["t1"].status == RepairStatus.COMPLETED


def test_scheduler_policy_comparison():
    """Compare FIFO vs dependency-aware under identical resources."""
    scheduler = Scheduler(
        policy=FIFOPolicy(),
        resources=[
            RepairResource(
                resource_id="r1",
                skill=Skill(name="electrical"),
            )
        ],
    )
    scheduler.add_task(
        _make_task("t1", "a1", "electrical", 4.0, 0.0, 0.5)
    )
    scheduler.add_task(
        _make_task("t2", "a2", "electrical", 2.0, 1.0, 0.5)
    )

    policies = [FIFOPolicy(), ShortestDurationPolicy(), CriticalityFirstPolicy()]
    results = scheduler.compare_policies(policies)

    assert PolicyType.FIFO in results
    assert PolicyType.SHORTEST_DURATION in results
    assert PolicyType.CRITICALITY_FIRST in results
    # All policies should complete all tasks (single resource, no conflicts)
    for result in results.values():
        assert result.all_tasks_completed is True


def test_schedule_result_is_deterministic():
    """Same inputs produce same schedule."""
    def make_scheduler():
        s = Scheduler(
            policy=FIFOPolicy(),
            resources=[
                RepairResource(
                    resource_id="r1",
                    skill=Skill(name="electrical"),
                )
            ],
        )
        s.add_task(_make_task("t1", "a1", "electrical", 4.0, 0.0, 0.5))
        s.add_task(_make_task("t2", "a2", "electrical", 2.0, 1.0, 0.5))
        return s

    r1 = make_scheduler().schedule()
    r2 = make_scheduler().schedule()

    assert r1.makespan_hours == r2.makespan_hours
    assert r1.total_downtime_hours == r2.total_downtime_hours
    assert len(r1.policy_result.schedules) == len(r2.policy_result.schedules)
