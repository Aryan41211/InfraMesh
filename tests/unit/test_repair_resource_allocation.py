"""Tests for explicit repair-resource capacity and availability."""

from __future__ import annotations

import pytest

from inframesh.recovery.repair_resource import RepairResource, Skill


def _resource(**kwargs: object) -> RepairResource:
    values: dict[str, object] = {
        "resource_id": "crew:1",
        "skill": Skill(name="electrical"),
        "quantity": 1,
    }
    values.update(kwargs)
    return RepairResource(**values)  # type: ignore[arg-type]


def test_capacity_is_explicit_and_enforced() -> None:
    resource = _resource(quantity=2)

    assert resource.capacity == 2
    assert resource.available_capacity == 2
    assert resource.can_assign("electrical", 2, 0.0) is True
    assert resource.can_assign("electrical", 3, 0.0) is False
    assert resource.can_assign("water", 1, 0.0) is False


def test_unavailable_resource_is_not_available_before_its_time() -> None:
    resource = _resource(available_from_hours=5.0)

    assert resource.can_assign("electrical", 1, 4.0) is False
    assert resource.can_assign("electrical", 1, 5.0) is True


def test_multiple_units_can_run_concurrently_up_to_capacity() -> None:
    resource = _resource(quantity=2)

    resource.assign("task:1", 1.0, 3.0, units=1)
    resource.assign("task:2", 1.0, 4.0, units=1)

    assert resource.available_capacity == 0
    assert resource.can_assign("electrical", 1, 1.0) is False
    assert resource.current_task_id == "task:1"

    resource.release("task:1", completion_time_hours=3.0)
    assert resource.available_capacity == 1
    assert resource.current_task_id == "task:2"

    resource.release("task:2", completion_time_hours=4.0)
    assert resource.is_idle is True
    assert resource.available_from_hours == 4.0


def test_multi_unit_job_reserves_all_required_units() -> None:
    resource = _resource(quantity=3)

    resource.assign("task:1", 0.0, 2.0, units=2)
    assert resource.available_capacity == 1
    assert resource.can_assign("electrical", 2, 0.0) is False
    assert resource.can_assign("electrical", 1, 0.0) is True


def test_release_never_moves_availability_backwards() -> None:
    resource = _resource(available_from_hours=6.0)
    resource.assign("task:1", 6.0, 8.0)

    resource.release("task:1", completion_time_hours=8.0)

    assert resource.available_from_hours == 8.0


def test_resource_state_survives_checkpoint() -> None:
    resource = _resource(quantity=2, available_from_hours=1.0)
    resource.assign("task:1", 1.0, 3.0, units=2)

    restored = RepairResource.from_dict(resource.to_dict())

    assert restored.available_from_hours == 1.0
    assert restored.available_capacity == 0
    assert restored.current_task_id == "task:1"
    assert restored.can_assign("electrical", 1, 1.0) is False
    restored.release("task:1", completion_time_hours=3.0)
    assert restored.available_from_hours == 3.0


def test_unavailable_resource_after_restore_remains_unavailable() -> None:
    state = _resource(available_from_hours=9.0).to_dict()

    restored = RepairResource.from_dict(state)

    assert restored.can_assign("electrical", 1, 8.0) is False
    assert restored.can_assign("electrical", 1, 9.0) is True


def test_release_rejects_unknown_assignment() -> None:
    resource = _resource()

    with pytest.raises(ValueError, match="not assigned"):
        resource.release("task:missing", completion_time_hours=1.0)
