"""Tests for explicit repair-job lifecycle semantics."""

from __future__ import annotations

import pytest

from inframesh.domain.ids import AssetId
from inframesh.recovery.repair_task import (
    RepairStatus,
    RepairTask,
    ServiceRestorationStatus,
)


def _task(**kwargs: object) -> RepairTask:
    values: dict[str, object] = {
        "task_id": "task:1",
        "asset_id": AssetId("asset:1"),
        "required_skill": "electrical",
        "duration_hours": 2.0,
        "failure_time_hours": 4.0,
    }
    values.update(kwargs)
    return RepairTask(**values)  # type: ignore[arg-type]


def test_repair_job_has_explicit_lifecycle_fields() -> None:
    task = _task(
        disruption_id="disruption:1",
        earliest_start_time_hours=5.0,
        required_units=2,
    )

    assert task.status is RepairStatus.PENDING
    assert task.disruption_id == "disruption:1"
    assert task.earliest_start_time_hours == 5.0
    assert task.effective_earliest_start_hours == 5.0
    assert task.required_units == 2
    assert task.service_status is ServiceRestorationStatus.NOT_RESTORED
    assert task.unresolved_dependencies == []
    assert task.failure_info is None


def test_failure_time_is_the_default_earliest_start() -> None:
    task = _task()

    assert task.effective_earliest_start_hours == 4.0


def test_lifecycle_distinguishes_physical_and_service_restoration() -> None:
    task = _task()

    task.mark_eligible()
    assert task.status is RepairStatus.ELIGIBLE

    task.mark_scheduled(10.0, 12.0)
    assert task.status is RepairStatus.SCHEDULED
    assert task.scheduled_start_time_hours == 10.0
    assert task.scheduled_completion_time_hours == 12.0

    task.mark_started(10.0)
    assert task.status is RepairStatus.IN_PROGRESS
    assert task.start_time_hours == 10.0

    task.mark_completed(12.0, service_restored=False)
    assert task.status is RepairStatus.COMPLETED
    assert task.completion_time_hours == 12.0
    assert task.service_status is ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY

    task.mark_service_restored()
    assert task.service_status is ServiceRestorationStatus.RESTORED


def test_failed_job_records_failure_and_does_not_become_completed() -> None:
    task = _task()
    failure = {"error_class": "RepairError", "message": "crew unavailable"}

    task.mark_failed(failure)

    assert task.status is RepairStatus.FAILED
    assert task.failure_info == failure
    assert task.completion_time_hours is None
    assert task.downtime_hours is None


def test_required_units_must_be_positive() -> None:
    with pytest.raises(ValueError, match="required_units must be >= 1"):
        _task(required_units=0)
