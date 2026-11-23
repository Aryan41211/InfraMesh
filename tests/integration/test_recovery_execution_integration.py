"""Integration tests for scheduler output executed on the Prompt 4B clock."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from inframesh.adapters.base import AdapterResult, AdapterStatus, BaseAdapter
from inframesh.domain.asset import Asset, AssetDomain, AssetType
from inframesh.domain.dependency import (
    Dependency,
    DependencyResponse,
    DependencyId,
    PortId,
    Provenance,
)
from inframesh.domain.ids import AssetId
from inframesh.domain.port import PortDirection, ServicePort
from inframesh.domain.units import MEGAWATT
from inframesh.recovery.policy import FIFOPolicy
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairTask
from inframesh.recovery.scheduler import Scheduler
from inframesh.scenarios.runner import ScenarioRunner
from inframesh.scenarios.scenario import EventType as ScenarioEventType
from inframesh.scenarios.scenario import Scenario, ScenarioEvent
from inframesh.simulation.clock import hours_to_seconds


class TimelineAdapter(BaseAdapter):
    """Records event/step times and mirrors disruption/repair availability."""

    def __init__(self, asset_id: AssetId, domain: AssetDomain) -> None:
        super().__init__()
        self.status = AdapterStatus.VALIDATED
        self.asset_id = asset_id
        self._domain = domain
        self.events: list[tuple[str, float, str]] = []
        self.steps: list[float] = []
        self.supports_stepping = True
        self._last_result = AdapterResult(
            status=AdapterStatus.VALIDATED,
            assets=[
                Asset(
                    asset_id=asset_id,
                    domain=domain,
                    asset_type=(
                        AssetType.LINE
                        if domain is AssetDomain.POWER
                        else AssetType.PUMP
                    ),
                    label=asset_id.value,
                )
            ],
            ports=[
                ServicePort(
                    port_id=PortId(f"port:{asset_id.value}"),
                    asset_id=asset_id,
                    direction=PortDirection.PROVIDES,
                    service_type="power",
                    unit=MEGAWATT,
                )
            ],
        )

    @property
    def solver_name(self) -> str:
        return f"timeline-{self._domain.value}"

    @property
    def domain(self) -> AssetDomain:
        return self._domain

    def _build_impl(self, solver_input: Any = None) -> AdapterResult:
        return self._last_result

    def handle_event(self, event: Any) -> None:
        self.events.append(
            (event.event_id, event.simulation_time, event.event_type.value)
        )
        event_type = getattr(event.event_type, "value", event.event_type)
        availability = 0.0 if event_type == "power_disruption" else 1.0
        self._last_result = replace(
            self._last_result,
            ports=[
                replace(port, availability=availability)
                for port in self._last_result.ports
            ],
        )

    def step(
        self,
        simulation_time: float,
        timestep: int,
        conditions: Any = None,
    ) -> AdapterResult:
        self.steps.append(simulation_time)
        return self._last_result

    def last_result(self) -> AdapterResult:
        return self._last_result

    def checkpoint(self) -> dict[str, Any]:
        return {
            "events": [list(item) for item in self.events],
            "steps": list(self.steps),
        }

    def restore_from_checkpoint(self, state: dict[str, Any]) -> None:
        self.events = [
            (str(a), float(b), str(c)) for a, b, c in state["events"]
        ]
        self.steps = list(state["steps"])


def _scenario() -> Scenario:
    return Scenario(
        scenario_id="scenario:p4c-recovery",
        version="1.0",
        title="P4C recovery execution",
        description="Scheduler output executed on the coordinator clock",
        horizon_seconds=3600.0,
        macro_step_seconds=600.0,
        events=[
            ScenarioEvent(
                event_id="event:disruption",
                simulation_time=300.0,
                event_type=ScenarioEventType.POWER_DISRUPTION,
                target_asset_id="asset:line-1",
                parameters={"element_type": "line", "element_key": "0"},
            )
        ],
    )


def _scheduled_repair() -> tuple[RepairTask, list, float]:
    task = RepairTask(
        task_id="task:line-repair",
        asset_id=AssetId("asset:line-1"),
        required_skill="electrical",
        duration_hours=0.5,
        failure_time_hours=300.0 / 3600.0,
    )
    scheduler = Scheduler(
        policy=FIFOPolicy(),
        resources=[RepairResource("crew:1", Skill("electrical"))],
    )
    scheduler.add_task(task)
    result = scheduler.schedule()
    completion = result.policy_result.schedules[0].completion_time_hours
    return task, result.policy_result.schedules, completion


def test_scheduler_output_dispatches_repair_event_at_completion_time() -> None:
    task, schedules, completion_hours = _scheduled_repair()
    runner = ScenarioRunner()
    runner.register_scenario(_scenario())
    adapter = TimelineAdapter(AssetId("asset:line-1"), AssetDomain.POWER)
    runner.register_adapter("power", adapter)
    runner.register_repair_schedules(
        schedules,
        {task.task_id: task},
        parameters_by_task_id={
            task.task_id: {"element_type": "line", "element_key": "0"}
        },
        scenario_id="scenario:p4c-recovery",
    )

    run = runner.run_isolated("scenario:p4c-recovery")

    repair_events = [
        item for item in adapter.events if item[2] == "repair_complete"
    ]
    assert len(repair_events) == 1
    assert repair_events[0][1] == hours_to_seconds(completion_hours)
    assert run.events_processed > 0


def test_dependency_eligibility_is_evaluated_after_physical_repair() -> None:
    task, schedules, _ = _scheduled_repair()
    runner = ScenarioRunner()
    runner.register_scenario(_scenario())
    power = TimelineAdapter(AssetId("asset:line-1"), AssetDomain.POWER)
    water = TimelineAdapter(AssetId("asset:pump-1"), AssetDomain.WATER)
    runner.register_adapter("power", power)
    runner.register_adapter("water", water)
    runner.add_dependency(
        Dependency(
            dependency_id=DependencyId(value="dep:p4c:line-pump"),
            supplier_asset_id=AssetId("asset:line-1"),
            consumer_asset_id=AssetId("asset:pump-1"),
            supplier_port_id=PortId("port:asset:line-1"),
            consumer_port_id=PortId("port:asset:pump-1"),
            service_type="power",
            unit=MEGAWATT,
            response_function=DependencyResponse.PROPORTIONAL,
            delay_seconds=300.0,
            provenance=Provenance.ASSUMED,
        )
    )
    runner.register_repair_schedules(
        schedules,
        {task.task_id: task},
        parameters_by_task_id={
            task.task_id: {"element_type": "line", "element_key": "0"}
        },
        scenario_id="scenario:p4c-recovery",
    )

    runner.run_coupled("scenario:p4c-recovery")

    # Physical repair event is dispatched; dependency evaluation happens at
    # macro boundaries using the coordinator's single dependency engine.
    assert any(item[2] == "repair_complete" for item in power.events)
    assert len(water.steps) > 0


def test_recovery_execution_is_deterministic() -> None:
    def run_once() -> list[tuple[str, float, str]]:
        task, schedules, _ = _scheduled_repair()
        runner = ScenarioRunner()
        runner.register_scenario(_scenario())
        adapter = TimelineAdapter(AssetId("asset:line-1"), AssetDomain.POWER)
        runner.register_adapter("power", adapter)
        runner.register_repair_schedules(
            schedules,
            {task.task_id: task},
            parameters_by_task_id={
                task.task_id: {"element_type": "line", "element_key": "0"}
            },
            scenario_id="scenario:p4c-recovery",
        )
        runner.run_isolated("scenario:p4c-recovery")
        return adapter.events

    assert run_once() == run_once()
