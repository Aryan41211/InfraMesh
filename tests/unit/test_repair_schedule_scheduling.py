"""Tests for scheduling existing repair schedules on the coordinator clock."""

from __future__ import annotations

from typing import Any

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.ids import AssetId
from inframesh.recovery.policy import RepairSchedule
from inframesh.recovery.repair_task import RepairTask
from inframesh.scenarios.scheduling import schedule_repair_schedules
from inframesh.simulation.coordinator import CoordinatorConfig, SimulationCoordinator


class RepairAdapter(BaseAdapter):
    """Adapter that records applied repair events."""

    def __init__(self) -> None:
        super().__init__()
        self.status = AdapterStatus.VALIDATED
        self._last_result = AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[
                Asset(
                    asset_id=AssetId("asset:line-1"),
                    domain=AssetDomain.POWER,
                    asset_type=AssetType.LINE,
                    label="line 1",
                )
            ],
        )
        self.events: list[tuple[str, float, str | None]] = []

    @property
    def solver_name(self) -> str:
        return "repair-solver"

    @property
    def domain(self) -> AssetDomain:
        return AssetDomain.POWER

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return self._last_result

    def handle_event(self, event: Any) -> None:
        self.events.append(
            (event.event_id, event.simulation_time, event.scenario_id)
        )

    def last_result(self) -> AdapterResult:
        return self._last_result


def _task(task_id: str = "task:1") -> RepairTask:
    return RepairTask(
        task_id=task_id,
        asset_id=AssetId("asset:line-1"),
        required_skill="electrical",
        duration_hours=1.0,
        failure_time_hours=0.0,
    )


def _coordinator() -> tuple[SimulationCoordinator, RepairAdapter]:
    coordinator = SimulationCoordinator(
        CoordinatorConfig(horizon_seconds=7200, macro_step_seconds=1800, seed=5)
    )
    adapter = RepairAdapter()
    coordinator.register_adapter("power", adapter)
    return coordinator, adapter


def test_repair_schedule_hours_are_converted_to_coordinator_seconds() -> None:
    coordinator, adapter = _coordinator()
    schedule = RepairSchedule(
        task_id="task:1",
        resource_id="crew:1",
        start_time_hours=1.0,
        completion_time_hours=1.5,
    )

    event_ids = schedule_repair_schedules(
        coordinator,
        [schedule],
        {"task:1": _task()},
        parameters_by_task_id={
            "task:1": {"element_type": "line", "element_key": "0"}
        },
        scenario_id="scenario:recovery",
    )
    coordinator.run()

    assert event_ids == ["repair-schedule:task:1"]
    assert adapter.events == [
        ("repair-schedule:task:1", 5400.0, "scenario:recovery")
    ]


def test_repair_schedules_are_ordered_by_completion_time_then_task_id() -> None:
    coordinator, _ = _coordinator()
    schedules = [
        RepairSchedule("task:b", "crew:1", 1.0, 1.5),
        RepairSchedule("task:a", "crew:2", 0.5, 1.5),
    ]

    event_ids = schedule_repair_schedules(
        coordinator,
        schedules,
        {"task:a": _task("task:a"), "task:b": _task("task:b")},
    )

    assert event_ids == [
        "repair-schedule:task:a",
        "repair-schedule:task:b",
    ]
    assert coordinator.event_queue.pending_event_ids() == event_ids


def test_repair_schedule_beyond_horizon_is_rejected() -> None:
    coordinator, _ = _coordinator()
    schedule = RepairSchedule("task:1", "crew:1", 2.0, 2.5)

    with pytest.raises(ValueError, match="outside simulation horizon"):
        schedule_repair_schedules(coordinator, [schedule], {"task:1": _task()})


def test_repair_schedule_with_unknown_task_is_rejected() -> None:
    coordinator, _ = _coordinator()
    schedule = RepairSchedule("task:missing", "crew:1", 0.0, 1.0)

    with pytest.raises(ValueError, match="unknown task"):
        schedule_repair_schedules(coordinator, [schedule], {})


def test_repair_schedule_with_reversed_times_is_rejected() -> None:
    coordinator, _ = _coordinator()
    schedule = RepairSchedule("task:1", "crew:1", 1.5, 1.0)

    with pytest.raises(ValueError, match="completion_time_hours"):
        schedule_repair_schedules(coordinator, [schedule], {"task:1": _task()})


def test_repair_schedule_start_beyond_horizon_is_rejected() -> None:
    coordinator, _ = _coordinator()
    schedule = RepairSchedule("task:1", "crew:1", 3.0, 3.5)

    with pytest.raises(ValueError, match="outside simulation horizon"):
        schedule_repair_schedules(coordinator, [schedule], {"task:1": _task()})
