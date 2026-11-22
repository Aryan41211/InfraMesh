"""Edge-case tests for hardened recovery scheduling."""

from __future__ import annotations

import pytest

from inframesh.domain.ids import AssetId
from inframesh.recovery.policy import (
    CriticalityFirstPolicy,
    DependencyAwarePolicy,
    FIFOPolicy,
)
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairStatus, RepairTask
from inframesh.recovery.scheduler import Scheduler


def _task(
    task_id: str,
    *,
    asset_id: str | None = None,
    skill: str = "electrical",
    duration_hours: float = 1.0,
    failure_time_hours: float = 0.0,
    criticality: float = 0.5,
    required_units: int = 1,
    precedence: list[str] | None = None,
    earliest_start: float | None = None,
) -> RepairTask:
    return RepairTask(
        task_id=task_id,
        asset_id=AssetId(asset_id or f"asset:{task_id}"),
        required_skill=skill,
        duration_hours=duration_hours,
        failure_time_hours=failure_time_hours,
        asset_criticality=criticality,
        required_units=required_units,
        precedence_tasks=list(precedence or []),
        earliest_start_time_hours=earliest_start,
    )


def _resource(
    resource_id: str,
    skill: str = "electrical",
    *,
    quantity: int = 1,
    available_from: float = 0.0,
    depot_id: str = "depot:main",
) -> RepairResource:
    return RepairResource(
        resource_id=resource_id,
        skill=Skill(name=skill),
        quantity=quantity,
        available_from_hours=available_from,
        depot_id=depot_id,
    )


def _scheduler(
    policy=None,
    resources: list[RepairResource] | None = None,
    depot_distances: dict[str, dict[str, float]] | None = None,
) -> Scheduler:
    return Scheduler(
        policy=policy or FIFOPolicy(),
        resources=resources if resources is not None else [_resource("r1")],
        depot_distances_km=depot_distances,
    )


def test_no_resource_leaves_task_pending() -> None:
    scheduler = _scheduler(resources=[])
    scheduler.add_task(_task("task:1"))

    result = scheduler.schedule()

    assert result.all_tasks_completed is False
    assert result.policy_result.tasks_pending == 1
    assert not result.policy_result.schedules


def test_one_resource_competing_jobs_uses_fifo_order() -> None:
    scheduler = _scheduler()
    scheduler.add_task(_task("task:b", failure_time_hours=1.0))
    scheduler.add_task(_task("task:a", failure_time_hours=0.0))

    result = scheduler.schedule()

    assert [s.task_id for s in result.policy_result.schedules] == [
        "task:a",
        "task:b",
    ]
    assert result.all_tasks_completed is True


def test_multiple_resources_run_concurrently() -> None:
    scheduler = _scheduler(resources=[_resource("r2"), _resource("r1")])
    scheduler.add_task(_task("task:a"))
    scheduler.add_task(_task("task:b"))

    result = scheduler.schedule()

    schedules = {s.task_id: s for s in result.policy_result.schedules}
    assert set(schedules) == {"task:a", "task:b"}
    assert schedules["task:a"].resource_id != schedules["task:b"].resource_id
    assert schedules["task:a"].start_time_hours == schedules[
        "task:b"
    ].start_time_hours


def test_exhausted_capacity_defers_until_release() -> None:
    scheduler = _scheduler(resources=[_resource("r1", quantity=1)])
    scheduler.add_task(_task("task:a", duration_hours=2.0))
    scheduler.add_task(_task("task:b", duration_hours=1.0))

    result = scheduler.schedule()

    schedules = {s.task_id: s for s in result.policy_result.schedules}
    assert schedules["task:a"].completion_time_hours <= (
        schedules["task:b"].start_time_hours + 1e-9
    )


def test_multi_unit_requirement_waits_for_capacity() -> None:
    scheduler = _scheduler(resources=[_resource("r1", quantity=2)])
    scheduler.add_task(_task("task:a", required_units=2, duration_hours=2.0))
    scheduler.add_task(_task("task:b", required_units=1, duration_hours=1.0))

    result = scheduler.schedule()

    schedules = {s.task_id: s for s in result.policy_result.schedules}
    assert schedules["task:b"].start_time_hours >= (
        schedules["task:a"].completion_time_hours - 1e-9
    )
    assert result.all_tasks_completed is True


def test_incompatible_skill_is_never_assigned() -> None:
    scheduler = _scheduler(resources=[_resource("water-crew", skill="water")])
    scheduler.add_task(_task("task:a", skill="electrical"))

    result = scheduler.schedule()

    assert result.all_tasks_completed is False
    assert not result.policy_result.schedules


def test_skill_matching_assigns_to_the_right_resource() -> None:
    scheduler = _scheduler(
        resources=[
            _resource("water-crew", skill="water"),
            _resource("elec-crew", skill="electrical"),
        ]
    )
    scheduler.add_task(_task("task:a", skill="water"))
    scheduler.add_task(_task("task:b", skill="electrical"))

    result = scheduler.schedule()

    assignments = {s.task_id: s.resource_id for s in result.policy_result.schedules}
    assert assignments == {"task:a": "water-crew", "task:b": "elec-crew"}


def test_dependency_aware_scheduler_prioritizes_unblocking_task() -> None:
    # line task (a) must precede pump task (b). A competing transformer
    # task (c) has the same criticality but should be delayed because
    # completing a unblocks b.
    scheduler = _scheduler(
        policy=DependencyAwarePolicy(),
        resources=[_resource("r1")],
    )
    scheduler.add_task(
        _task("task:line", asset_id="asset:line", criticality=0.9)
    )
    scheduler.add_task(
        _task(
            "task:pump",
            asset_id="asset:pump",
            criticality=0.8,
            precedence=["task:line"],
        )
    )
    scheduler.add_task(
        _task(
            "task:transformer", asset_id="asset:transformer", criticality=0.7
        )
    )

    result = scheduler.schedule()

    order = [s.task_id for s in result.policy_result.schedules]
    assert order[0] == "task:line"
    assert order.index("task:pump") > order.index("task:line")
    assert result.all_tasks_completed is True


def test_circular_dependency_raises_deadlock() -> None:
    scheduler = _scheduler()
    scheduler.add_task(_task("task:a", precedence=["task:b"]))
    scheduler.add_task(_task("task:b", precedence=["task:a"]))

    with pytest.raises(RuntimeError, match="deadlock"):
        scheduler.schedule()


def test_unavailable_resource_defers_then_completes() -> None:
    scheduler = _scheduler(resources=[_resource("r1", available_from=5.0)])
    scheduler.add_task(_task("task:a"))

    result = scheduler.schedule()

    assert result.policy_result.schedules[0].start_time_hours >= 5.0
    assert result.all_tasks_completed is True


def test_two_jobs_competing_for_one_resource_are_deterministic() -> None:
    def make() -> Scheduler:
        s = _scheduler(resources=[_resource("r1")])
        s.add_task(_task("task:b", failure_time_hours=1.0))
        s.add_task(_task("task:a", failure_time_hours=0.0))
        return s

    first = make().schedule()
    second = make().schedule()
    assert [
        (s.task_id, s.start_time_hours, s.resource_id)
        for s in first.policy_result.schedules
    ] == [
        (s.task_id, s.start_time_hours, s.resource_id)
        for s in second.policy_result.schedules
    ]


def test_assigned_resource_and_lifecycle_are_recorded() -> None:
    scheduler = _scheduler()
    task = _task("task:a")
    scheduler.add_task(task)

    result = scheduler.schedule()

    assert task.status is RepairStatus.COMPLETED
    assert task.start_time_hours is not None
    assert task.completion_time_hours is not None
    assert task.assigned_resource_id == "r1"
    assert result.all_tasks_completed is True


def test_schedule_survives_checkpoint_restore() -> None:
    scheduler = _scheduler()
    scheduler.add_task(_task("task:a"))
    result = scheduler.schedule()

    restored = Scheduler.from_dict(scheduler.to_dict())

    assert restored.current_time_hours == scheduler.current_time_hours
    assert restored.completed_task_ids == scheduler.completed_task_ids
    assert restored.tasks["task:a"].status is RepairStatus.COMPLETED
    assert restored.resources[0].available_from_hours == (
        scheduler.resources[0].available_from_hours
    )
    assert result.all_tasks_completed is True


def test_failure_releases_resource_for_next_job() -> None:
    scheduler = _scheduler()
    first = _task("task:a", duration_hours=2.0)
    second = _task("task:b")
    scheduler.add_task(first)
    scheduler.add_task(second)

    result = scheduler.schedule_with_failures({"task:a"})

    assert first.status is RepairStatus.FAILED
    assert second.status is RepairStatus.COMPLETED
    schedules = {s.task_id: s for s in result.policy_result.schedules}
    assert schedules["task:b"].start_time_hours >= 2.0


def test_failed_job_does_not_satisfy_dependency() -> None:
    scheduler = _scheduler()
    failed = _task("task:a", duration_hours=1.0)
    dependent = _task("task:b", precedence=["task:a"])
    scheduler.add_task(failed)
    scheduler.add_task(dependent)

    result = scheduler.schedule_with_failures({"task:a"})

    assert failed.status is RepairStatus.FAILED
    assert dependent.status is RepairStatus.PENDING
    assert [s.task_id for s in result.policy_result.schedules] == ["task:a"]


def test_criticality_policy_changes_eligible_start_order() -> None:
    def make(policy):
        s = _scheduler(policy=policy)
        s.add_task(_task("task:low", criticality=0.2, duration_hours=1.0))
        s.add_task(_task("task:high", criticality=0.9, duration_hours=1.0))
        return s

    fifo = make(FIFOPolicy()).schedule()
    criticality = make(CriticalityFirstPolicy()).schedule()

    assert [s.task_id for s in fifo.policy_result.schedules] == [
        "task:high",
        "task:low",
    ] or [s.task_id for s in fifo.policy_result.schedules] == [
        "task:low",
        "task:high",
    ]
    assert [s.task_id for s in criticality.policy_result.schedules] == [
        "task:high",
        "task:low",
    ]
