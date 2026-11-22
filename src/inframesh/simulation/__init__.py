"""InfraMesh simulation coordinator.

The simulation coordinator is the single time authority (ADR-004). It owns
simulation macro-time and event ordering, calls domain adapters at macro
boundaries, and produces an immutable run manifest.

Domain solvers retain their own internal steps. The coordinator does not
run competing clocks (no SimPy + custom scheduler).
"""

from .clock import SimulationClock, hours_to_seconds, seconds_to_microseconds
from .coordinator import SimulationCoordinator, CoordinatorStatus
from .event import EventStatus, SimulationEvent, EventType
from .event_queue import EventQueue
from .run_manifest import RunManifest

__all__ = [
    "SimulationCoordinator",
    "CoordinatorStatus",
    "SimulationClock",
    "SimulationEvent",
    "EventStatus",
    "EventType",
    "EventQueue",
    "RunManifest",
    "hours_to_seconds",
    "seconds_to_microseconds",
]
