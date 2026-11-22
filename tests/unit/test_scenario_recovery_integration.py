"""Tests for executing recovery schedules through the scenario runner."""

from __future__ import annotations

from typing import Any

import pytest

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.ids import AssetId
from inframesh.recovery.policy import RepairSchedule
from inframesh.recovery.repair_task import RepairTask
from inframesh.scenarios.runner import ScenarioRunner
from inframesh.scenarios.scenario import Scenario


class RepairEventAdapter(BaseAdapter):
    """Adapter that records repair events dispatched by the coordinator."""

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
        return "repair-event-solver"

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


def _scenario() -> Scenario:
    return Scenario(
        scenario_id="scenario:recovery-runner",
        version="1.0",
        title="Recovery schedule run",
        description="Recovery schedules execute on the coordinator clock",
        horizon_seconds=7200.0,
        macro_step_seconds=1800.0,
    )


def _task() -> RepairTask:
    return RepairTask(
        task_id="task:1",
        asset_id=AssetId("asset:line-1"),
        required_skill="electrical",
        duration_hours=1.0,
        failure_time_hours=0.0,
    )


def _runner() -> tuple[ScenarioRunner, RepairEventAdapter]:
    runner = ScenarioRunner()
    runner.register_scenario(_scenario())
    adapter = RepairEventAdapter()
    runner.register_adapter("power", adapter)
    return runner, adapter


def test_runner_schedules_repair_schedules_in_isolated_mode() -> None:
    runner, adapter = _runner()
    runner.register_repair_schedules(
        [RepairSchedule("task:1", "crew:1", 1.0, 1.5)],
        {"task:1": _task()},
        parameters_by_task_id={
            "task:1": {"element_type": "line", "element_key": "0"}
        },
        scenario_id="scenario:recovery-runner",
    )

    run = runner.run_isolated("scenario:recovery-runner")

    assert adapter.events == [
        ("repair-schedule:task:1", 5400.0, "scenario:recovery-runner")
    ]
    assert run.events_processed == 7


def test_runner_schedules_repair_schedules_in_coupled_mode() -> None:
    runner, adapter = _runner()
    runner.register_repair_schedules(
        [RepairSchedule("task:1", "crew:1", 1.0, 1.5)],
        {"task:1": _task()},
    )

    run = runner.run_coupled("scenario:recovery-runner")

    assert [event[0] for event in adapter.events] == ["repair-schedule:task:1"]
    assert run.events_processed == 7


def test_runner_rejects_repair_schedule_with_unknown_task() -> None:
    runner, _ = _runner()

    with pytest.raises(ValueError, match="unknown task"):
        runner.register_repair_schedules(
            [RepairSchedule("task:missing", "crew:1", 0.0, 1.0)],
            {},
        )
