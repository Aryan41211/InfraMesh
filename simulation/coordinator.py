"""Simulation coordinator — single time authority (ADR-004).

The coordinator owns simulation macro-time and event ordering. It calls
domain adapters at macro boundaries and produces an immutable run
manifest. Domain solvers retain their own internal steps; the
coordinator does not run competing clocks.

No cyclic coupling: the coordinator evaluates dependencies in DAG order
(ADR-006). If a cycle is detected, the run is marked failed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from adapters.base import BaseAdapter, AdapterResult, AdapterStatus
from domain.dependency import Dependency
from domain.graph import DependencyGraph, CycleError
from domain.serialization import model_hash
from domain.units import Quantity, Unit

from .event import EventType, SimulationEvent
from .event_queue import EventQueue
from .run_manifest import RunManifest


class CoordinatorStatus(str, Enum):
    """Coordinator lifecycle status."""

    INITIALIZED = "initialized"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class CoordinatorConfig:
    """Configuration for the simulation coordinator.

    Attributes:
        macro_step_seconds: duration of each macro step in seconds.
        horizon_seconds: total simulation horizon in seconds.
        seed: random seed for deterministic runs.
        enable_dependencies: whether to evaluate dependency edges.
    """

    macro_step_seconds: int = 300
    horizon_seconds: int = 3600
    seed: Optional[int] = None
    enable_dependencies: bool = True


class SimulationCoordinator:
    """Deterministic co-simulation coordinator.

    The coordinator is the single time authority. It advances simulation
    time in macro steps, calls domain adapters at each boundary, evaluates
    dependency edges, and records everything in an immutable run manifest.
    """

    def __init__(self, config: Optional[CoordinatorConfig] = None) -> None:
        self.config = config or CoordinatorConfig()
        self.status = CoordinatorStatus.INITIALIZED
        self.adapters: dict[str, BaseAdapter] = {}
        self.dependencies: list[Dependency] = []
        self.event_queue = EventQueue()
        self.simulation_time: float = 0.0
        self.events_processed: int = 0
        self.adapters_called: dict[str, int] = {}
        self._event_counter: int = 0
        self._manifest: Optional[RunManifest] = None

    def register_adapter(self, name: str, adapter: BaseAdapter) -> None:
        """Register a domain adapter with the coordinator.

        Args:
            name: adapter name (e.g. "power", "water", "transport").
            adapter: adapter instance (must implement BaseAdapter).
        """
        self.adapters[name] = adapter
        self.adapters_called[name] = 0

    def add_dependency(self, dependency: Dependency) -> None:
        """Add a cross-sector dependency edge.

        Dependencies are evaluated in DAG order at each macro boundary.
        """
        self.dependencies.append(dependency)

    def schedule_event(
        self,
        simulation_time: float,
        event_type: EventType,
        priority: int = 0,
        target_adapter: Optional[str] = None,
        target_asset: Optional[str] = None,
        parameters: Optional[dict[str, Any]] = None,
    ) -> str:
        """Schedule a simulation event.

        Returns the event ID.
        """
        event_id = f"evt:{uuid.uuid4()}"
        event = SimulationEvent(
            event_id=event_id,
            simulation_time=simulation_time,
            event_type=event_type,
            priority=priority,
            target_adapter=target_adapter,
            target_asset=target_asset,
            parameters=parameters or {},
            inserted_at=self._event_counter,
        )
        self.event_queue.push(event)
        self._event_counter += 1
        return event_id

    def run(self, scenario_hash: str = "synthetic") -> RunManifest:
        """Run the simulation from t0 to horizon.

        The coordinator advances simulation time in macro steps. At each
        boundary, it calls registered adapters, evaluates dependencies,
        and processes events in deterministic order.

        Returns:
            RunManifest with the run result.

        Raises:
            RuntimeError: if a dependency cycle is detected.
        """
        self.status = CoordinatorStatus.RUNNING
        self.simulation_time = 0.0
        self.events_processed = 0

        # Build dependency graph and validate acyclicity (ADR-006)
        dep_graph = DependencyGraph()
        for dep in self.dependencies:
            dep_graph.add_edge(
                dep.supplier_asset_id.value,
                dep.consumer_asset_id.value,
                dep.dependency_id.value,
            )
        if dep_graph.has_cycle():
            self.status = CoordinatorStatus.FAILED
            raise RuntimeError(
                "Dependency graph contains a cycle (ADR-006). "
                "Run aborted."
            )

        # Schedule macro boundary events
        macro_step = self.config.macro_step_seconds
        horizon = self.config.horizon_seconds
        t = 0.0
        while t <= horizon:
            self.schedule_event(
                simulation_time=t,
                event_type=EventType.MACRO_BOUNDARY,
                priority=0,
            )
            t += macro_step

        # Schedule stop event
        self.schedule_event(
            simulation_time=horizon,
            event_type=EventType.STOP,
            priority=100,
        )

        # Process events in deterministic order
        while not self.event_queue.is_empty():
            event = self.event_queue.pop()
            self.simulation_time = event.simulation_time
            self.events_processed += 1

            if event.event_type == EventType.STOP:
                self.status = CoordinatorStatus.COMPLETED
                break

            if event.event_type == EventType.MACRO_BOUNDARY:
                self._handle_macro_boundary(event)

        # Build run manifest
        adapter_versions = {}
        solver_versions = {}
        for name, adapter in self.adapters.items():
            adapter_versions[name] = adapter.solver_name
            result = adapter.last_result()
            if result is not None and result.solver_version:
                solver_versions[name] = result.solver_version

        config_hash = model_hash(self.config.__dict__)

        self._manifest = RunManifest(
            run_id=f"run:{uuid.uuid4()}",
            scenario_id="scenario:default",
            scenario_version="1.0",
            scenario_hash=scenario_hash,
            model_schema_version="1.0",
            adapter_versions=adapter_versions,
            solver_versions=solver_versions,
            coordinator_version="1.0",
            configuration_hash=config_hash,
            seed=self.config.seed,
            simulation_start_time=0.0,
            simulation_end_time=self.simulation_time,
            macro_step_seconds=self.config.macro_step_seconds,
            status=self.status.value,
        )

        return self._manifest

    def _handle_macro_boundary(self, event: SimulationEvent) -> None:
        """Handle a macro boundary event: call all registered adapters.

        Each adapter that has been built (status READY or VALIDATED)
        is called at this boundary. Adapter call counts are tracked.
        """
        for name, adapter in self.adapters.items():
            if adapter.is_ready():
                self.adapters_called[name] += 1
                # Adapter has already been built; we record the call.
                # In P4+, the coordinator would pass boundary conditions
                # to the adapter and collect outputs.

        if self.config.enable_dependencies and self.dependencies:
            self._evaluate_dependencies()

    def _evaluate_dependencies(self) -> None:
        """Evaluate dependency edges in DAG order.

        Dependencies are evaluated after all adapters have been called
        at a macro boundary. Evaluation order follows the dependency
        graph topological order (supplier before consumer).
        """
        if not self.dependencies:
            return

        dep_graph = DependencyGraph()
        for dep in self.dependencies:
            dep_graph.add_edge(
                dep.supplier_asset_id.value,
                dep.consumer_asset_id.value,
                dep.dependency_id.value,
            )

        try:
            order = dep_graph.topological_order()
        except CycleError:
            self.status = CoordinatorStatus.FAILED
            raise

        # Evaluate in topological order (supplier before consumer)
        for _asset_id in order:
            pass  # Dependency evaluation logic implemented in P4

    def manifest(self) -> Optional[RunManifest]:
        """Return the run manifest, or None if the run hasn't completed."""
        return self._manifest

    def is_deterministic(self) -> bool:
        """True if the coordinator is configured for deterministic runs."""
        return self.config.seed is not None
