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
    STOP = "stop"                   # Stop the simulation


@dataclass(frozen=True)
class SimulationEvent:
    """A discrete event in the simulation timeline.

    Events are ordered by simulation time, then by priority, then by
    insertion order for deterministic tie-breaking.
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

    def __lt__(self, other: "SimulationEvent") -> bool:
        """Order events: time ascending, priority ascending, insertion order."""
        if self.simulation_time != other.simulation_time:
            return self.simulation_time < other.simulation_time
        if self.priority != other.priority:
            return self.priority < other.priority
        return self.inserted_at < other.inserted_at
