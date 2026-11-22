"""Determinism and dependency-ordering tests for recovery policies."""

from __future__ import annotations

from inframesh.domain.ids import AssetId
from inframesh.recovery.policy import (
    CriticalityFirstPolicy,
    DependencyAwarePolicy,
    FIFOPolicy,
    RecoveryPolicy,
    ShortestDurationPolicy,
)
from inframesh.recovery.repair_task import RepairTask


def _task(
    task_id: str,
    *,
    asset_id: str | None = None,
    failure_time_hours: float = 0.0,
    duration_hours: float = 1.0,
    criticality: float = 0.5,
) -> RepairTask:
    return RepairTask(
        task_id=task_id,
        asset_id=AssetId(asset_id or f"asset:{task_id}"),
        required_skill="electrical",
        duration_hours=duration_hours,
        failure_time_hours=failure_time_hours,
        asset_criticality=criticality,
    )


def _selection_is_invariant(
    policy: RecoveryPolicy,
    tasks: list[RepairTask],
    expected: str,
    dependencies: dict[str, list[str]] | None = None,
) -> None:
    """Both input orders must select the same, explicitly expected task."""
    for ordered in (tasks, list(reversed(tasks))):
        selected = policy.select_next_task(
            ordered, [], set(), 0.0, dependencies=dependencies
        )
        assert selected is not None
        assert selected.task_id == expected


def test_fifo_breaks_equal_failure_time_ties_by_task_id() -> None:
    tasks = [
        _task("task:b", failure_time_hours=1.0),
        _task("task:a", failure_time_hours=1.0),
    ]
    _selection_is_invariant(FIFOPolicy(), tasks, "task:a")


def test_shortest_duration_breaks_equal_duration_ties_by_task_id() -> None:
    tasks = [
        _task("task:b", duration_hours=2.0),
        _task("task:a", duration_hours=2.0),
    ]
    _selection_is_invariant(ShortestDurationPolicy(), tasks, "task:a")


def test_criticality_breaks_equal_criticality_ties_by_task_id() -> None:
    tasks = [
        _task("task:b", criticality=0.9),
        _task("task:a", criticality=0.9),
    ]
    _selection_is_invariant(CriticalityFirstPolicy(), tasks, "task:a")


def test_dependency_aware_uses_asset_dependency_graph_with_stable_ties() -> None:
    tasks = [
        _task("task:z", asset_id="asset:z", criticality=0.9),
        _task("task:a", asset_id="asset:a", criticality=0.9),
        _task("task:u", asset_id="asset:u", criticality=0.9),
    ]
    # asset:a transitively unblocks asset:u plus two leaves; asset:z unblocks one.
    dependencies = {
        "asset:a": ["asset:u", "asset:leaf1"],
        "asset:u": ["asset:leaf2"],
        "asset:z": ["asset:leaf3"],
    }
    _selection_is_invariant(
        DependencyAwarePolicy(), tasks, "task:a", dependencies
    )


def test_dependency_aware_falls_back_to_criticality_then_task_id() -> None:
    tasks = [
        _task("task:b", criticality=0.4),
        _task("task:a", criticality=0.9),
        _task("task:c", criticality=0.9),
    ]
    _selection_is_invariant(DependencyAwarePolicy(), tasks, "task:a")


def test_policy_selection_is_independent_of_input_order() -> None:
    tasks = [
        _task("task:c", duration_hours=3.0, failure_time_hours=0.5),
        _task("task:a", duration_hours=3.0, failure_time_hours=0.5),
        _task("task:b", duration_hours=2.0, failure_time_hours=0.5),
    ]
    _selection_is_invariant(ShortestDurationPolicy(), tasks, "task:b")
