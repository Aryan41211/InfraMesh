"""Simulation events and event types.

Events are the unit of work in the InfraMesh co-simulation loop. The
coordinator orders events by simulation time and dispatches them to
the appropriate domain adapter.

Simulation time is distinct from wall-clock time (architecture/data_model.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .clock import microseconds_to_seconds, seconds_to_microseconds


class EventType(str, Enum):
    """Types of simulation events."""

    EXOGENOUS = "exogenous"        # External event injected into the simulation
    ADAPTER_CALL = "adapter_call"   # Call a domain adapter at a macro boundary
    DEPENDENCY_EVAL = "dependency_eval"  # Evaluate dependency edges
    STATE_TRANSITION = "state_transition"  # Asset/service state change
    MACRO_BOUNDARY = "macro_boundary"  # End of a macro step
    POWER_DISRUPTION = "power_disruption"  # Power network element fails
    WATER_DISRUPTION = "water_disruption"  # Water network element fails
    REPAIR_COMPLETE = "repair_complete"  # Failed element returns to service
    STOP = "stop"                   # End of the simulation horizon


class EventStatus(str, Enum):
    """Observable lifecycle of one scheduled simulation event."""

    SCHEDULED = "scheduled"
    DUE = "due"
    EXECUTING = "executing"
    APPLIED = "applied"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class SimulationEvent:
    """A discrete event in the simulation timeline.

    Events are ordered by simulation time, then by priority, then by
    insertion order for deterministic tie-breaking. ``scheduled_time_us``
    is the authoritative ordering key; ``simulation_time`` remains the
    seconds-based public representation used by adapters.
    """

    event_id: str
    simulation_time: float  # seconds since t0
    event_type: EventType
    priority: int = 0  # lower = higher priority
    target_adapter: Optional[str] = None  # which adapter to call
    target_asset: Optional[str] = None  # which asset is affected
    parameters: dict[str, Any] = field(default_factory=dict)
    provenance: str = "simulated"
    inserted_at: int = field(default_factory=lambda: 0)  # insertion sequence
    scenario_id: Optional[str] = None
    status: EventStatus = EventStatus.SCHEDULED
    scheduled_time_us: Optional[int] = None
    executed_time_us: Optional[int] = None
    result: dict[str, Any] = field(default_factory=dict)
    failure: Optional[dict[str, Any]] = None

    def __post_init__(self) -> None:
        if self.scheduled_time_us is None:
            self.scheduled_time_us = seconds_to_microseconds(
                self.simulation_time, field="event.simulation_time"
            )
        self.simulation_time = microseconds_to_seconds(self.scheduled_time_us)
        if not isinstance(self.status, EventStatus):
            self.status = EventStatus(self.status)
        if not isinstance(self.event_type, EventType):
            self.event_type = EventType(self.event_type)

    @property
    def ordering_key(self) -> tuple[int, int, int]:
        """Stable queue key: time, priority, insertion sequence."""
        return (
            int(self.scheduled_time_us or 0),
            int(self.priority),
            int(self.inserted_at),
        )

    def __lt__(self, other: "SimulationEvent") -> bool:
        """Order events: time ascending, priority ascending, insertion order."""
        return self.ordering_key < other.ordering_key

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible event record for checkpointing."""
        return {
            "event_id": self.event_id,
            "simulation_time": self.simulation_time,
            "event_type": self.event_type.value,
            "priority": self.priority,
            "target_adapter": self.target_adapter,
            "target_asset": self.target_asset,
            "parameters": dict(self.parameters),
            "provenance": self.provenance,
            "inserted_at": self.inserted_at,
            "scenario_id": self.scenario_id,
            "status": self.status.value,
            "scheduled_time_us": self.scheduled_time_us,
            "executed_time_us": self.executed_time_us,
            "result": dict(self.result),
            "failure": dict(self.failure) if self.failure else None,
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> SimulationEvent:
        """Restore an event from a checkpoint record."""
        return cls(
            event_id=str(record["event_id"]),
            simulation_time=float(record["simulation_time"]),
            event_type=EventType(record["event_type"]),
            priority=int(record.get("priority", 0)),
            target_adapter=record.get("target_adapter"),
            target_asset=record.get("target_asset"),
            parameters=dict(record.get("parameters") or {}),
            provenance=str(record.get("provenance", "simulated")),
            inserted_at=int(record.get("inserted_at", 0)),
            scenario_id=record.get("scenario_id"),
            status=EventStatus(record.get("status", EventStatus.SCHEDULED.value)),
            scheduled_time_us=(
                int(record["scheduled_time_us"])
                if record.get("scheduled_time_us") is not None
                else None
            ),
            executed_time_us=(
                int(record["executed_time_us"])
                if record.get("executed_time_us") is not None
                else None
            ),
            result=dict(record.get("result") or {}),
            failure=dict(record["failure"]) if record.get("failure") else None,
        )
