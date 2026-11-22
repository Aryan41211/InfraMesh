"""Translate scenario definitions and repair schedules onto the coordinator clock.

This module is a thin boundary layer. It does not own time or execute events;
it converts already-declared scenario/recovery times into validated
``SimulationEvent`` objects scheduled on the coordinator's authoritative
clock.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

from inframesh.recovery.policy import RepairSchedule
from inframesh.recovery.repair_task import RepairTask
from inframesh.simulation.clock import (
    hours_to_seconds,
    seconds_to_microseconds,
)
from inframesh.simulation.coordinator import (
    DISRUPTION_EVENT_PRIORITY,
    REPAIR_EVENT_PRIORITY,
    SimulationCoordinator,
)
from inframesh.simulation.event import EventType

from .scenario import EventType as ScenarioEventType
from .scenario import Scenario

_SCENARIO_EVENT_TYPES: dict[ScenarioEventType, EventType] = {
    ScenarioEventType.POWER_DISRUPTION: EventType.POWER_DISRUPTION,
    ScenarioEventType.WATER_DISRUPTION: EventType.WATER_DISRUPTION,
    ScenarioEventType.REPAIR_COMPLETE: EventType.REPAIR_COMPLETE,
}

_ELEMENT_TYPE_BY_EVENT = {
    EventType.POWER_DISRUPTION: "line",
    EventType.WATER_DISRUPTION: "pump",
}

_ELEMENT_TYPE_BY_ADAPTER = {
    "power": "line",
    "water": "pump",
}


def _provenance_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def schedule_scenario_events(
    scenario: Scenario,
    coordinator: SimulationCoordinator,
) -> list[str]:
    """Schedule all supported scenario events on the coordinator clock.

    Events are sorted by exact simulation microseconds and event ID, never by
    input set or dictionary order. Unsupported scenario event types fail
    closed instead of being silently dropped. Element-identifying parameters
    are preserved from the scenario; when absent, only a conservative
    ``element_type`` is inferred so an adapter can reject an underspecified
    event with an observable failed-event record.
    """
    scheduled: list[str] = []
    ordered_events = sorted(
        scenario.events,
        key=lambda item: (
            seconds_to_microseconds(item.simulation_time, field="event.simulation_time"),
            item.event_id,
        ),
    )

    for event in ordered_events:
        simulation_type = _SCENARIO_EVENT_TYPES.get(event.event_type)
        if simulation_type is None:
            raise ValueError(
                f"Unsupported scenario event type: {event.event_type.value}"
            )

        target_adapter = coordinator.adapter_for_asset(event.target_asset_id)
        parameters = dict(event.parameters)
        if "element_type" not in parameters:
            element_type = _ELEMENT_TYPE_BY_EVENT.get(simulation_type)
            if element_type is None:
                element_type = _ELEMENT_TYPE_BY_ADAPTER.get(target_adapter or "")
            if element_type is not None:
                parameters["element_type"] = element_type

        priority = (
            REPAIR_EVENT_PRIORITY
            if simulation_type is EventType.REPAIR_COMPLETE
            else DISRUPTION_EVENT_PRIORITY
        )
        scheduled.append(
            coordinator.schedule_event(
                simulation_time=event.simulation_time,
                event_type=simulation_type,
                priority=priority,
                target_adapter=target_adapter,
                target_asset=event.target_asset_id,
                parameters=parameters,
                event_id=event.event_id,
                scenario_id=scenario.scenario_id,
                provenance=_provenance_value(event.provenance),
            )
        )
    return scheduled


def schedule_repair_schedules(
    coordinator: SimulationCoordinator,
    schedules: Iterable[RepairSchedule],
    tasks: Mapping[str, RepairTask],
    *,
    parameters_by_task_id: Optional[Mapping[str, dict[str, Any]]] = None,
    scenario_id: Optional[str] = None,
) -> list[str]:
    """Schedule existing recovery schedules as repair-complete events.

    ``RepairSchedule`` times are hours since ``t0``. They are converted once
    to coordinator seconds at this boundary; scheduling priorities and repair
    policy remain owned by the recovery module.
    """
    parameters_by_task_id = parameters_by_task_id or {}
    scheduled: list[str] = []
    ordered_schedules = sorted(
        schedules,
        key=lambda item: (item.completion_time_hours, item.task_id),
    )

    for schedule in ordered_schedules:
        task_id = schedule.task_id
        task = tasks.get(task_id)
        if task is None:
            raise ValueError(f"Repair schedule references unknown task: {task_id}")
        start_seconds = hours_to_seconds(
            schedule.start_time_hours,
            field=f"schedule[{task_id}].start_time_hours",
        )
        completion_seconds = hours_to_seconds(
            schedule.completion_time_hours,
            field=f"schedule[{task_id}].completion_time_hours",
        )
        if completion_seconds < start_seconds:
            raise ValueError(
                f"schedule[{task_id}].completion_time_hours must not precede "
                "start_time_hours"
            )
        coordinator.clock.validate_timestamp(
            start_seconds, field=f"schedule[{task_id}].start_time_hours"
        )
        scheduled.append(
            coordinator.schedule_event(
                simulation_time=completion_seconds,
                event_type=EventType.REPAIR_COMPLETE,
                priority=REPAIR_EVENT_PRIORITY,
                target_adapter=coordinator.adapter_for_asset(task.asset_id.value),
                target_asset=task.asset_id.value,
                parameters=dict(parameters_by_task_id.get(task_id, {})),
                event_id=f"repair-schedule:{task_id}",
                scenario_id=scenario_id,
                provenance="recovery_schedule",
            )
        )
    return scheduled
