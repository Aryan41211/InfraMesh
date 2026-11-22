"""Tests for event lifecycle, deterministic ordering and queue restore."""

from __future__ import annotations

import pytest

from inframesh.simulation.event import EventStatus, EventType, SimulationEvent
from inframesh.simulation.event_queue import EventQueue


def _event(
    event_id: str,
    time_s: float,
    *,
    priority: int = 0,
    inserted_at: int = 0,
    event_type: EventType = EventType.POWER_DISRUPTION,
) -> SimulationEvent:
    return SimulationEvent(
        event_id=event_id,
        simulation_time=time_s,
        event_type=event_type,
        priority=priority,
        inserted_at=inserted_at,
    )


def test_event_ordering_uses_microsecond_integer_key() -> None:
    boundary = _event("evt:boundary", 0.1 + 0.2, inserted_at=1)
    exact = _event("evt:exact", 0.3, inserted_at=2)

    assert boundary.scheduled_time_us == exact.scheduled_time_us == 300_000
    assert boundary.ordering_key == (300_000, 0, 1)
    assert boundary < exact


def test_event_ordering_uses_priority_then_insertion() -> None:
    late_priority = _event("evt:late", 10.0, priority=5, inserted_at=1)
    early_priority = _event("evt:early", 10.0, priority=1, inserted_at=3)
    late_insertion = _event("evt:last", 10.0, priority=5, inserted_at=4)

    queue = EventQueue()
    for event in (late_priority, early_priority, late_insertion):
        queue.push(event)

    assert queue.pending_event_ids() == [
        "evt:early",
        "evt:late",
        "evt:last",
    ]


def test_event_rejects_invalid_timestamp() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        _event("evt:negative", -1.0)
    with pytest.raises(ValueError, match="finite"):
        _event("evt:infinite", float("inf"))


def test_event_lifecycle_record_round_trip() -> None:
    event = _event("evt:1", 300.0, event_type=EventType.REPAIR_COMPLETE)
    event.scenario_id = "scenario:test"
    event.status = EventStatus.EXECUTING
    event.executed_time_us = 300_000_000
    event.result = {"adapter": "power"}
    event.failure = {"error_class": "ValueError", "message": "bad target"}

    restored = SimulationEvent.from_dict(event.to_dict())

    assert restored == event
    assert restored.status is EventStatus.EXECUTING
    assert restored.failure == event.failure


def test_cancelled_event_remains_observable_and_checkpointable() -> None:
    queue = EventQueue()
    queue.push(_event("evt:1", 300.0))
    queue.push(_event("evt:2", 600.0))

    assert queue.cancel("evt:1") is True
    assert queue.cancel("evt:1") is False
    assert queue.get("evt:1").status is EventStatus.CANCELLED
    assert queue.pending_event_ids() == ["evt:1", "evt:2"]

    restored = EventQueue.from_dict(queue.to_dict())
    assert restored.pending_event_ids() == ["evt:1", "evt:2"]
    assert restored.get("evt:1").status is EventStatus.CANCELLED
    assert restored.pop().event_id == "evt:1"
