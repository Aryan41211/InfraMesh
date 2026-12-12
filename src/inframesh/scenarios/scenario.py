"""Scenario specification and run records.

A scenario defines exogenous events (power disruption, road closure,
etc.) applied to infrastructure assets at specified simulation times.
Scenarios are deterministic: all parameters carry units and provenance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from inframesh.domain.provenance import Provenance
from inframesh.domain.serialization import model_hash


class EventType(str, Enum):
    """Types of scenario events."""

    POWER_DISRUPTION = "power_disruption"
    WATER_DISRUPTION = "water_disruption"
    ROAD_CLOSURE = "road_closure"
    REPAIR_COMPLETE = "repair_complete"


@dataclass(frozen=True)
class ScenarioEvent:
    """An exogenous event in a scenario.

    Events are applied at a specific simulation time and target a
    specific asset or port.
    """

    event_id: str
    simulation_time: float  # seconds since t0
    event_type: EventType
    target_asset_id: str
    target_port_id: Optional[str] = None
    parameters: dict[str, Any] = field(default_factory=dict)
    provenance: Provenance = Provenance.ASSUMED


@dataclass(frozen=True)
class Scenario:
    """A scenario specification.

    Contains scenario ID, version, events, and metadata. All events
    carry provenance. The scenario is deterministic: given the same
    inputs, the same events are produced.
    """

    scenario_id: str
    version: str
    title: str
    description: str
    events: list[ScenarioEvent] = field(default_factory=list)
    horizon_seconds: float = 3600.0
    macro_step_seconds: float = 300.0
    seed: Optional[int] = None
    provenance: Provenance = Provenance.ASSUMED

    def scenario_hash(self) -> str:
        """Return SHA-256 hash of the scenario specification."""
        return model_hash(self)


@dataclass
class ScenarioRun:
    """Result of running a scenario (isolated or coupled).

    ``run_id`` is the canonical experiment run record identifier, so every
    scenario execution is traceable to a durable :class:`ExperimentRunRecord`
    regardless of entry point (API, CLI, or direct runner usage).
    """

    run_id: str
    scenario_id: str
    scenario_version: str
    run_mode: str  # "isolated" or "coupled"
    simulation_end_time: float
    port_availabilities: dict[str, float]
    service_deficits: dict[str, float]  # port_id -> deficit (1.0 - availability)
    t90_seconds: Optional[float]  # time to reach 90% recovery
    cumulative_deficit: float  # integral of deficit over time
    events_processed: int
    run_hash: str
