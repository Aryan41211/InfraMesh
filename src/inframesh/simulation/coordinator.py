"""Simulation coordinator — single time authority (ADR-004).

The coordinator owns simulation macro-time and event ordering. It calls
domain adapters at macro boundaries and produces an immutable run
manifest. Domain solvers retain their own internal steps; the
coordinator does not run competing clocks.

No cyclic coupling: the coordinator evaluates dependencies in DAG order
(ADR-006). If a cycle is detected, the run is marked failed.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Mapping, Optional

from inframesh.adapters.base import BaseAdapter
from inframesh.coupling.contracts import PumpPowerDecision, PumpResponseModel
from inframesh.coupling.pump_power import PumpPowerCoupling
from inframesh.dependencies.evaluator import evaluate_dependency_graph
from inframesh.domain.dependency import Dependency
from inframesh.domain.graph import CycleError, DependencyGraph
from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.port import ConditionLifecycleState, CouplingStatus
from inframesh.domain.provenance import Provenance
from inframesh.domain.serialization import model_hash

from .clock import SimulationClock, microseconds_to_seconds
from .event import EventStatus, EventType, SimulationEvent
from .event_queue import EventQueue
from .run_manifest import RunManifest


class CoordinatorStatus(str, Enum):
    """Coordinator lifecycle status."""

    INITIALIZED = "initialized"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_APPLIED_CONDITION_STATES = frozenset(
    {
        ConditionLifecycleState.APPLIED.value,
        ConditionLifecycleState.VERIFIED.value,
    }
)

# Same-timestamp ordering. Exogenous disruptions run before repairs;
# repairs run before domain solves at macro boundaries; STOP is last.
DISRUPTION_EVENT_PRIORITY = -20
REPAIR_EVENT_PRIORITY = -10
MACRO_BOUNDARY_EVENT_PRIORITY = 0
STOP_EVENT_PRIORITY = 100


@dataclass
class DependencyEvaluation:
    """Record of a single dependency evaluation at a macro boundary.

    Attributes:
        dependency_id: identifier of the evaluated dependency.
        simulation_time: simulation time when evaluated (seconds).
        supplier_availability: supplier port availability at evaluation time.
        consumer_availability_before: consumer availability before propagation.
        consumer_availability_after: consumer availability after propagation.
        response_function: response function used (linear/step/proportional/assumed_custom).
        triggered: True if consumer availability changed as a result.
    """

    dependency_id: str
    simulation_time: float
    supplier_availability: float
    consumer_availability_before: float
    consumer_availability_after: float
    response_function: str
    triggered: bool


@dataclass
class PendingChange:
    """A scheduled availability change waiting for its delay to elapse.

    Attributes:
        dependency_id: identifier of the dependency that scheduled the change.
        consumer_port_id: port whose availability will change.
        target_availability: availability to apply once the delay elapses.
        effective_time: simulation time (seconds) at which to apply the change.
    """

    dependency_id: str
    consumer_port_id: PortId
    target_availability: float
    effective_time: float


@dataclass
class ServiceHistoryPoint:
    """Domain service availability sampled after one macro step.

    Attributes:
        simulation_time: end of the macro step in seconds. Solver results
            produced by the step apply to the interval ending here.
        services: adapter name -> domain service availability in [0, 1].
    """

    simulation_time: float
    services: dict[str, float]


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
        self.clock = SimulationClock.from_config(
            macro_step_seconds=self.config.macro_step_seconds,
            horizon_seconds=self.config.horizon_seconds,
        )
        self.event_queue = EventQueue()
        self.simulation_time: float = self.clock.current_time_seconds
        self.events_processed: int = 0
        self.adapters_called: dict[str, int] = {}
        self._event_counter: int = 0
        self._scheduled_event_ids: set[str] = set()
        self._internal_event_ids: set[str] = set()
        self.executed_event_ids: set[str] = set()
        self.event_records: list[dict[str, Any]] = []
        self._dependency_state_dirty: bool = False
        self._manifest: Optional[RunManifest] = None
        # Optional caller-supplied stable run identifier. When set, the
        # manifest reuses it so a persisted run record and its manifest share
        # one identity across process restarts.
        self._run_id: Optional[str] = None
        # Port availability registry: PortId -> availability fraction [0,1].
        # Initialized from adapter results and updated by dependency
        # propagation at each macro boundary.
        self.port_availability: dict[PortId, float] = {}
        # Records of every dependency evaluation performed during the run.
        self.dependency_evaluations: list[DependencyEvaluation] = []
        # Scheduled availability changes waiting for their delay to elapse.
        self._pending_changes: list[PendingChange] = []
        # Pump couplings evaluated by the coordinator (supplier -> consumer).
        self.pump_couplings: list[PumpPowerCoupling] = []
        self.coupling_evaluations: list[PumpPowerDecision] = []
        # Coupling conditions passed to adapters but not consumed, recorded
        # per macro step to detect silent coupling failures.
        self.unconsumed_coupling_conditions: list[dict[str, Any]] = []
        # Condition application results from all adapters, recorded per
        # macro step. Documents whether each condition was validated,
        # applied to simulator state, and verified against observed state.
        self.condition_application_results: list[dict[str, Any]] = []
        # Explicit coupling/dependency outcomes. Each record names one of
        # the five CouplingStatus values so a missing supplier can never be
        # confused with a disabled layer or a legitimately unavailable port.
        self.coupling_status_records: list[dict[str, Any]] = []
        # Domain service availability sampled after each macro step.
        self.service_history: list[ServiceHistoryPoint] = []
        self._last_error: Optional[str] = None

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

    def register_pump_coupling(self, coupling: PumpPowerCoupling) -> None:
        """Register an electricity-to-water pump coupling.

        The coupling is evaluated at each macro boundary after its
        supplier adapter has stepped and before its consumer adapter
        steps. Adapter execution is topologically ordered by the coupling
        graph, so the supplier's availability is always current.

        Args:
            coupling: pump coupling to register.

        Raises:
            ValueError: if a coupling with the same identifier is already
                registered.
        """
        if any(
            existing.coupling_id == coupling.coupling_id
            for existing in self.pump_couplings
        ):
            raise ValueError(
                f"Coupling already registered: {coupling.coupling_id}"
            )
        self.pump_couplings.append(coupling)

    def schedule_event(
        self,
        simulation_time: float,
        event_type: EventType,
        priority: int = 0,
        target_adapter: Optional[str] = None,
        target_asset: Optional[str] = None,
        parameters: Optional[dict[str, Any]] = None,
        *,
        event_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        provenance: str = "simulated",
    ) -> str:
        """Schedule a validated simulation event on the coordinator clock.

        Timestamps are seconds since ``t0``. They are converted once to
        integer microseconds and rejected when negative, non-finite or beyond
        the configured horizon. An event ID can execute at most once.

        Returns the event ID.
        """
        time_us = self.clock.validate_timestamp(simulation_time)
        resolved_id = event_id or (
            f"evt:{time_us}:{int(priority)}:{self._event_counter}:"
            f"{event_type.value}"
        )
        if resolved_id in self._scheduled_event_ids:
            raise ValueError(f"Event already scheduled: {resolved_id}")

        event = SimulationEvent(
            event_id=resolved_id,
            simulation_time=microseconds_to_seconds(time_us),
            event_type=event_type,
            priority=priority,
            target_adapter=target_adapter,
            target_asset=target_asset,
            parameters=dict(parameters or {}),
            provenance=provenance,
            inserted_at=self._event_counter,
            scenario_id=scenario_id,
            scheduled_time_us=time_us,
        )
        self.event_queue.push(event)
        self._scheduled_event_ids.add(resolved_id)
        self._event_counter += 1
        return resolved_id

    def cancel_event(self, event_id: str) -> bool:
        """Cancel a queued event while preserving it as an observable record."""
        return self.event_queue.cancel(event_id)

    def adapter_for_asset(self, asset_id: str) -> Optional[str]:
        """Return the registered adapter exposing a canonical asset ID."""
        return self._asset_to_adapter().get(str(asset_id))

    def run(
        self,
        scenario_hash: str = "synthetic",
        *,
        resume_from_checkpoint: bool = False,
        run_id: str | None = None,
    ) -> RunManifest:
        """Run the simulation from t0 to horizon.

        The coordinator advances simulation time in macro steps. At each
        boundary, it calls registered adapters, evaluates dependencies,
        and processes events in deterministic order. With
        ``resume_from_checkpoint=True`` the restored clock, queue and event
        records are used instead of resetting to t0.

        Args:
            scenario_hash: scenario hash recorded on the run manifest.
            resume_from_checkpoint: resume from restored coordinator state.
            run_id: optional stable run identifier. When supplied, the
                manifest reuses it so an externally persisted run record and
                the manifest refer to the same run.

        Returns:
            RunManifest with the run result.

        Raises:
            RuntimeError: if a dependency cycle is detected.
        """
        if run_id is not None:
            self._run_id = run_id
        self.status = CoordinatorStatus.RUNNING
        self._last_error = None
        if not resume_from_checkpoint:
            # Remove only coordinator-generated boundary events. Exogenous
            # scenario events scheduled before run() must survive, while a
            # repeated run() must never accumulate old macro/stop events.
            for event_id in tuple(self._internal_event_ids):
                self.event_queue.remove(event_id)
                self._scheduled_event_ids.discard(event_id)
            self._internal_event_ids.clear()
            self.clock = self.clock.reset()
            self.simulation_time = self.clock.current_time_seconds
            self.events_processed = 0
            self.executed_event_ids = set()
            self.event_records = []
            self._dependency_state_dirty = False

        if not resume_from_checkpoint:
            # Initialize port availability from adapter results (all ports
            # start at their declared availability, default 1.0). A resumed
            # run keeps the restored availability and propagation history.
            self.port_availability = {}
            for name, adapter in self.adapters.items():
                result = adapter.last_result()
                if result is not None:
                    for port in result.ports:
                        self.port_availability[port.port_id] = port.availability

            # Reset per-run propagation state.
            self.dependency_evaluations = []
            self._pending_changes = []
            self.coupling_evaluations = []
            self.unconsumed_coupling_conditions = []
            self.condition_application_results = []
            self.coupling_status_records = []
            self.service_history = []
            self._record_configuration_statuses()

        # Validate coupling registration and adapter ordering before the
        # first step. A cycle or unknown coupling asset aborts the run.
        self._ordered_adapters()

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

        # Schedule macro boundary events using integer microseconds, so a
        # fractional timestep cannot drift or skip the final boundary.
        if not resume_from_checkpoint:
            t_us = self.clock.start_time_us
            while t_us <= self.clock.end_time_us:
                macro_id = self.schedule_event(
                    simulation_time=microseconds_to_seconds(t_us),
                    event_type=EventType.MACRO_BOUNDARY,
                    priority=MACRO_BOUNDARY_EVENT_PRIORITY,
                    event_id=f"internal:macro:{t_us}",
                    provenance="coordinator",
                )
                self._internal_event_ids.add(macro_id)
                t_us += self.clock.macro_step_us

            stop_id = self.schedule_event(
                simulation_time=self.clock.end_time_seconds,
                event_type=EventType.STOP,
                priority=STOP_EVENT_PRIORITY,
                event_id=f"internal:stop:{self.clock.end_time_us}",
                provenance="coordinator",
            )
            self._internal_event_ids.add(stop_id)

        # Process events in deterministic order. Scenario event failures are
        # recorded and do not abort independent later events. Failures inside
        # a macro boundary (adapter solve, coupling or dependency evaluation)
        # remain fatal and preserve the Prompt 3 fail-closed semantics.
        try:
            while not self.event_queue.is_empty():
                event = self.event_queue.pop()

                if event.status is EventStatus.CANCELLED:
                    self.events_processed += 1
                    self._record_event_execution(event, EventStatus.CANCELLED)
                    continue
                if (
                    event.event_id in self.executed_event_ids
                    or event.status in (EventStatus.APPLIED, EventStatus.FAILED)
                ):
                    continue

                self.clock = self.clock.advance_to_microseconds(
                    int(event.scheduled_time_us or 0)
                )
                self.simulation_time = self.clock.current_time_seconds
                self.events_processed += 1
                event.executed_time_us = event.scheduled_time_us
                event.status = EventStatus.DUE
                self._record_event_execution(event, EventStatus.DUE)
                event.status = EventStatus.EXECUTING

                fatal = event.event_type in (
                    EventType.MACRO_BOUNDARY,
                    EventType.STOP,
                )
                try:
                    if event.event_type == EventType.STOP:
                        self.status = CoordinatorStatus.COMPLETED
                        event.result = {
                            "simulation_time": self.simulation_time,
                            "step_index": self.clock.current_step_index,
                        }
                        self._record_event_execution(event, EventStatus.APPLIED)
                        break

                    if event.event_type in (
                        EventType.POWER_DISRUPTION,
                        EventType.WATER_DISRUPTION,
                        EventType.REPAIR_COMPLETE,
                    ):
                        event.result = self._dispatch_event(event)
                        self._dependency_state_dirty = True
                        self._record_event_execution(event, EventStatus.APPLIED)
                        continue

                    if event.event_type == EventType.MACRO_BOUNDARY:
                        self._handle_macro_boundary(event)
                        event.result = {
                            "step_index": self.clock.current_step_index,
                            "dependency_reevaluation_requested": (
                                self._dependency_state_dirty
                            ),
                        }
                        self._record_event_execution(event, EventStatus.APPLIED)
                        continue

                    event.result = {"ignored_event_type": event.event_type.value}
                    self._record_event_execution(event, EventStatus.APPLIED)
                except Exception as exc:
                    event.failure = {
                        "error_class": type(exc).__name__,
                        "message": str(exc),
                        "simulation_time": self.simulation_time,
                    }
                    self._record_event_execution(event, EventStatus.FAILED)
                    if fatal:
                        raise
                finally:
                    self.executed_event_ids.add(event.event_id)
        except Exception:
            self.status = CoordinatorStatus.FAILED
            self._manifest = self._build_manifest(scenario_hash)
            raise

        self._manifest = self._build_manifest(scenario_hash)
        return self._manifest

    def _record_event_execution(
        self,
        event: SimulationEvent,
        status: EventStatus,
    ) -> None:
        """Append or replace the observable execution record for one event."""
        event.status = status
        record = {
            "event_id": event.event_id,
            "scenario_id": event.scenario_id,
            "event_type": event.event_type.value,
            "scheduled_time": event.simulation_time,
            "executed_time": (
                microseconds_to_seconds(event.executed_time_us)
                if event.executed_time_us is not None
                else None
            ),
            "step_index": self.clock.step_index_for_microseconds(
                int(event.scheduled_time_us or 0)
            ),
            "priority": event.priority,
            "target_adapter": event.target_adapter,
            "target_asset": event.target_asset,
            "status": status.value,
            "result": dict(event.result),
            "failure": dict(event.failure) if event.failure else None,
        }
        self.event_records = [
            existing
            for existing in self.event_records
            if existing["event_id"] != event.event_id
        ]
        self.event_records.append(record)
        self.event_records.sort(
            key=lambda item: (
                item["scheduled_time"],
                item["priority"],
                item["event_id"],
            )
        )

    def _build_manifest(self, scenario_hash: str) -> RunManifest:
        """Build a run manifest from the current coordinator state.

        Builds a :class:`RunManifest` from the coordinator's recorded
        state. On a successful run this reflects the completed run; on a
        failed run (after an adapter step raised) it reflects the partial
        state captured up to the point of failure, with ``status`` set to
        ``"failed"`` and any recorded error preserved.

        Args:
            scenario_hash: scenario hash recorded on run inputs.

        Returns:
            A :class:`RunManifest` populated from coordinator state.
        """
        adapter_versions = {}
        solver_versions = {}
        for name, adapter in self.adapters.items():
            adapter_versions[name] = adapter.solver_name
            result = adapter.last_result()
            if result is not None and result.solver_version:
                solver_versions[name] = result.solver_version

        # Summarize dependency propagation results for the manifest.
        failed_ports = sorted(
            (
                port_id
                for port_id, avail in self.port_availability.items()
                if avail <= 0.0
            ),
            key=lambda port_id: port_id.value,
        )
        ports_reduced = {
            port_id.value: round(avail, 6)
            for port_id, avail in self.port_availability.items()
            if 0.0 < avail < 1.0
        }

        # Summarize condition lifecycle and verification outcomes for the
        # manifest (F2). A condition that was never received by any adapter
        # is counted as not_consumed; generated conditions are the coupling
        # evaluations the coordinator took.
        condition_results = list(self.condition_application_results)
        lifecycle_counts: dict[str, int] = {}
        for result in condition_results:
            state = result.get("lifecycle_state", "received")
            lifecycle_counts[state] = lifecycle_counts.get(state, 0) + 1
        solver_verified = sum(
            1 for r in condition_results if r.get("verification_level") >= 4
        )
        configuration_verified = sum(
            1 for r in condition_results if r.get("verification_level") >= 3
        )
        effect_assessed = sum(
            1 for r in condition_results if r.get("effect_verified")
        )
        status_counts: dict[str, int] = {}
        for record in self.coupling_status_records:
            state = record.get("status", "")
            status_counts[state] = status_counts.get(state, 0) + 1
        condition_summary = {
            "generated": len(self.coupling_evaluations),
            "received": len(condition_results),
            "applied": lifecycle_counts.get("applied", 0),
            "configuration_verified": configuration_verified,
            "solver_verified": solver_verified,
            "effect_assessed": effect_assessed,
            "rejected": lifecycle_counts.get("rejected", 0),
            "unresolved": lifecycle_counts.get("unresolved", 0),
            "failed": (
                lifecycle_counts.get("application_failed", 0)
                + lifecycle_counts.get("verification_failed", 0)
                + lifecycle_counts.get("solver_failed", 0)
            ),
            "result_unavailable": lifecycle_counts.get(
                "result_unavailable", 0
            ),
            "not_consumed": len(self.unconsumed_coupling_conditions),
            # Coupling configuration/outcome states. These are distinct
            # from the condition lifecycle counters above: a missing
            # supplier port is a configuration failure, never a healthy
            # availability of 1.0.
            **{
                state.value: status_counts.get(state.value, 0)
                for state in CouplingStatus
            },
            "coupling_status_records": list(self.coupling_status_records),
            # Scenario/disruption/repair execution lives inside the existing
            # condition summary so the RunManifest top-level schema is
            # unchanged. Macro-boundary records are included for a complete
            # deterministic timeline.
            "event_execution": {
                "processed": self.events_processed,
                "scheduled": len(self.event_records),
                "applied": sum(
                    1
                    for record in self.event_records
                    if record["status"] == EventStatus.APPLIED.value
                ),
                "failed": sum(
                    1
                    for record in self.event_records
                    if record["status"] == EventStatus.FAILED.value
                ),
                "cancelled": sum(
                    1
                    for record in self.event_records
                    if record["status"] == EventStatus.CANCELLED.value
                ),
                "records": list(self.event_records),
            },
        }

        config_hash = model_hash(self.config.__dict__)

        return RunManifest(
            run_id=self._run_id or f"run:{uuid.uuid4()}",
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
            dependency_evaluations=len(self.dependency_evaluations),
            failed_ports=[p.value for p in failed_ports],
            ports_reduced_availability=ports_reduced,
            coupling_evaluations=len(self.coupling_evaluations),
            coupling_definitions=[
                coupling.provenance_record()
                for coupling in self.pump_couplings
            ],
            service_history=[
                asdict(point) for point in self.service_history
            ],
            unconsumed_coupling_conditions=list(
                self.unconsumed_coupling_conditions
            ),
            condition_application_results=list(
                self.condition_application_results
            ),
            condition_summary=condition_summary,
            manifest_schema_version="1.1",
        )

    def _handle_macro_boundary(self, event: SimulationEvent) -> None:
        """Handle a macro boundary event.

        Adapters are stepped in coupling topological order. A consumer
        adapter receives the pump decisions produced from its supplier's
        freshly refreshed port availability. Service availability is
        sampled after each step and recorded at the end of the step.

        The terminal boundary (t >= horizon) counts the adapter call but
        does not step solver-backed adapters, so the simulation never runs
        beyond the configured horizon.
        """
        t = event.simulation_time
        macro_step = self.config.macro_step_seconds
        terminal = t >= self.config.horizon_seconds - 1e-9

        ordered = self._ordered_adapters()
        asset_to_adapter = self._asset_to_adapter()
        evaluated: set[str] = set()
        conditions_by_adapter: dict[str, dict[Any, Any]] = {
            name: {} for name, _ in ordered
        }

        for name, adapter in ordered:
            if not adapter.is_ready():
                continue
            self.adapters_called[name] += 1
            if terminal:
                continue

            # Evaluate couplings whose consumer is this adapter. The
            # supplier has already stepped because adapters are ordered.
            for coupling in self.pump_couplings:
                if coupling.coupling_id in evaluated:
                    continue
                consumer_adapter = asset_to_adapter.get(
                    coupling.consumer_asset_id.value
                )
                if consumer_adapter != name:
                    continue
                decision = self._evaluate_pump_coupling(coupling, t)
                conditions_by_adapter[name][
                    coupling.consumer_asset_id
                ] = decision
                evaluated.add(coupling.coupling_id)

            conditions = conditions_by_adapter[name] or None
            self._step_adapter(name, adapter, t, macro_step, conditions)
            self._refresh_availability_from(adapter)

            # Detect silent coupling failures: conditions passed but not
            # consumed by the adapter.
            if conditions:
                consumed = getattr(adapter, "consumed_condition_keys", set())
                unconsumed = set(conditions.keys()) - consumed
                if unconsumed:
                    self.unconsumed_coupling_conditions.append(
                        {
                            "simulation_time": t,
                            "adapter": name,
                            "unconsumed_keys": [
                                str(k) for k in unconsumed
                            ],
                        }
                    )

            # Collect condition application results from the adapter.
            adapter_results = getattr(
                adapter, "applied_condition_results", []
            )
            for result in adapter_results:
                self.condition_application_results.append(
                    {
                        "condition_key": result.condition_key,
                        "source_asset_id": result.source_asset_id,
                        "target_asset_id": result.target_asset_id,
                        "condition_type": result.condition_type,
                        "expected_state": result.expected_state,
                        "configuration_state": result.configuration_state,
                        "solver_state": result.solver_state,
                        "actual_state": result.actual_state,
                        "lifecycle_state": result.lifecycle_state.value,
                        "verification_level": result.verification_level,
                        "failure_reason": result.failure_reason,
                        "solver_executed": result.solver_executed,
                        "solver_error_code": result.solver_error_code,
                        "effect_verified": result.effect_verified,
                        "effect_measure": result.effect_measure,
                        "simulation_time": result.simulation_time,
                        "timestep": result.timestep,
                        "adapter": name,
                    }
                )

            # A decision only counts as successfully applied when the
            # consumer actually consumed it and reported an applied or
            # verified lifecycle state. A decision emitted for an adapter
            # that ignored it is not an applied coupling.
            if conditions:
                consumed_keys = getattr(
                    adapter, "consumed_condition_keys", set()
                )
                for decision_key, decision in conditions.items():
                    if decision_key not in consumed_keys:
                        continue
                    applied = False
                    for result in adapter_results:
                        key = getattr(result, "condition_key", None)
                        state = getattr(result, "lifecycle_state", None)
                        state_value = getattr(state, "value", state)
                        if (
                            key == str(decision_key)
                            and state_value in _APPLIED_CONDITION_STATES
                        ):
                            applied = True
                            break
                    if not applied:
                        continue
                    decision_id = getattr(
                        decision, "coupling_id", str(decision_key)
                    )
                    applied_coupling = next(
                        (
                            item
                            for item in self.pump_couplings
                            if item.coupling_id == decision_id
                        ),
                        None,
                    )
                    self._record_coupling_status(
                        "coupling",
                        decision_id,
                        CouplingStatus.SUCCESSFULLY_APPLIED,
                        supplier_port_id=getattr(
                            applied_coupling, "supplier_port_id", None
                        ),
                        detail=(
                            f"condition consumed and applied by {name} "
                            f"adapter at t={t}"
                        ),
                    )

        if not terminal:
            # Couplings whose consumer is not a registered adapter are
            # still evaluated so the run records the decision.
            for coupling in self.pump_couplings:
                if coupling.coupling_id not in evaluated:
                    self._evaluate_pump_coupling(coupling, t)
            self._record_service_history(t + macro_step)

        # Apply any pending delayed changes that have come due.
        self._apply_pending_changes()

        if self.config.enable_dependencies and self.dependencies:
            self._evaluate_dependencies()

    def _ordered_adapters(self) -> list[tuple[str, BaseAdapter]]:
        """Return adapters in coupling topological order.

        Ties are broken by registration order so runs are deterministic.
        Raises RuntimeError if the coupling graph contains a cycle or
        references an asset no adapter exposes.
        """
        names = list(self.adapters)
        if not self.pump_couplings:
            return [(name, self.adapters[name]) for name in names]

        asset_to_adapter = self._asset_to_adapter()
        adjacency: dict[str, set[str]] = {name: set() for name in names}
        indegree: dict[str, int] = {name: 0 for name in names}
        for coupling in self.pump_couplings:
            supplier = asset_to_adapter.get(coupling.supplier_asset_id.value)
            consumer = asset_to_adapter.get(coupling.consumer_asset_id.value)
            if supplier is None or consumer is None:
                self._record_coupling_status(
                    "coupling",
                    coupling.coupling_id,
                    CouplingStatus.SUPPLIER_MISSING,
                    supplier_port_id=coupling.supplier_port_id,
                    detail=(
                        "coupling asset is not exposed by any registered "
                        "adapter"
                    ),
                )
                self.status = CoordinatorStatus.FAILED
                raise RuntimeError(
                    "Pump coupling references an asset not exposed by any "
                    f"registered adapter: {coupling.coupling_id}"
                )
            if supplier == consumer:
                continue
            if consumer not in adjacency[supplier]:
                adjacency[supplier].add(consumer)
                indegree[consumer] += 1

        order: list[str] = []
        remaining = list(names)
        while remaining:
            ready = [name for name in remaining if indegree[name] == 0]
            if not ready:
                self.status = CoordinatorStatus.FAILED
                raise RuntimeError(
                    "Coupling graph contains a cycle (ADR-006). "
                    "Run aborted."
                )
            node = ready[0]
            order.append(node)
            remaining.remove(node)
            for consumer in sorted(adjacency[node]):
                indegree[consumer] -= 1

        return [(name, self.adapters[name]) for name in order]

    def _asset_to_adapter(self) -> dict[str, str]:
        """Map canonical asset ID values to the adapter that exposes them."""
        mapping: dict[str, str] = {}
        for name, adapter in self.adapters.items():
            last_result = getattr(adapter, "last_result", None)
            result = last_result() if callable(last_result) else None
            if result is None:
                continue
            for asset in result.assets:
                mapping[asset.asset_id.value] = name
        return mapping

    def _record_coupling_status(
        self,
        kind: str,
        identifier: str,
        status: CouplingStatus,
        *,
        supplier_port_id: Optional[PortId] = None,
        detail: Optional[str] = None,
    ) -> None:
        """Append a deterministic, JSON-serializable coupling outcome.

        Duplicate records for the same outcome at the same instant are
        suppressed so repeated evaluation phases cannot inflate manifest
        counts.
        """
        record = {
            "kind": kind,
            "identifier": identifier,
            "status": status.value,
            "supplier_port_id": (
                supplier_port_id.value if supplier_port_id is not None else None
            ),
            "simulation_time": float(self.simulation_time),
            "detail": detail,
        }
        if record not in self.coupling_status_records:
            self.coupling_status_records.append(record)

    def _record_configuration_statuses(self) -> None:
        """Record configuration-level coupling outcomes once per run."""
        if not self.dependencies:
            self._record_coupling_status(
                "dependency_layer",
                "dependency_layer",
                CouplingStatus.NOT_CONFIGURED,
                detail="no dependency edges registered",
            )
        elif not self.config.enable_dependencies:
            self._record_coupling_status(
                "dependency_layer",
                "dependency_layer",
                CouplingStatus.EXPLICITLY_DISABLED,
                detail="CoordinatorConfig.enable_dependencies is false",
            )
        else:
            for dep in self.dependencies:
                if not dep.enabled:
                    self._record_coupling_status(
                        "dependency",
                        dep.dependency_id.value,
                        CouplingStatus.EXPLICITLY_DISABLED,
                        supplier_port_id=dep.supplier_port_id,
                        detail="Dependency.enabled is false",
                    )

        if not self.pump_couplings:
            self._record_coupling_status(
                "coupling_layer",
                "coupling_layer",
                CouplingStatus.NOT_CONFIGURED,
                detail="no pump couplings registered",
            )

    def _supplier_availability(
        self,
        port_id: PortId,
        *,
        kind: str,
        identifier: str,
        source: Optional[Mapping[PortId, float]] = None,
    ) -> float:
        """Read a supplier port availability, failing closed when unusable.

        A port that was never reported by an adapter cannot be assumed
        healthy. Missing or malformed availability aborts the run and is
        recorded as ``SUPPLIER_MISSING`` rather than being converted to
        the neutral value ``1.0``. ``source`` lets the shared dependency
        engine pass its working availability map so multi-hop propagation
        is validated with the same fail-closed rules.
        """
        availability_map = self.port_availability if source is None else source
        if port_id not in availability_map:
            self._record_coupling_status(
                kind,
                identifier,
                CouplingStatus.SUPPLIER_MISSING,
                supplier_port_id=port_id,
                detail=(
                    f"{kind} {identifier} requires supplier port "
                    f"{port_id.value} which no adapter reported"
                ),
            )
            self.status = CoordinatorStatus.FAILED
            self._last_error = (
                f"Supplier port {port_id.value} is not available for "
                f"{kind} {identifier}"
            )
            raise RuntimeError(self._last_error)

        value = float(availability_map[port_id])
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            self._record_coupling_status(
                kind,
                identifier,
                CouplingStatus.SUPPLIER_MISSING,
                supplier_port_id=port_id,
                detail=(
                    f"supplier port {port_id.value} has invalid availability "
                    f"{value!r}"
                ),
            )
            self.status = CoordinatorStatus.FAILED
            self._last_error = (
                f"Supplier port {port_id.value} has invalid availability "
                f"{value!r} for {kind} {identifier}"
            )
            raise RuntimeError(self._last_error)
        return value

    def _evaluate_pump_coupling(
        self, coupling: PumpPowerCoupling, simulation_time: float
    ) -> PumpPowerDecision:
        """Evaluate one pump coupling and record the decision."""
        availability = self._supplier_availability(
            coupling.supplier_port_id,
            kind="coupling",
            identifier=coupling.coupling_id,
        )
        decision = coupling.evaluate(simulation_time, availability)
        self.coupling_evaluations.append(decision)
        if not decision.enabled:
            self._record_coupling_status(
                "coupling",
                coupling.coupling_id,
                CouplingStatus.PORT_UNAVAILABLE,
                supplier_port_id=coupling.supplier_port_id,
                detail=decision.reason,
            )
        return decision

    def _step_adapter(
        self,
        name: str,
        adapter: BaseAdapter,
        simulation_time: float,
        macro_step_seconds: int,
        conditions: Optional[dict[Any, Any]],
    ) -> None:
        """Step one adapter, converting failures into a failed run."""
        if not getattr(adapter, "supports_stepping", False):
            return
        step = getattr(adapter, "step", None)
        if not callable(step):
            return
        try:
            step(simulation_time, macro_step_seconds, conditions=conditions)
        except Exception as exc:
            # Collect condition application results before the failure,
            # so results from this step are preserved in the manifest.
            adapter_results = getattr(adapter, "applied_condition_results", [])
            for result in adapter_results:
                self.condition_application_results.append({
                    "condition_key": result.condition_key,
                    "source_asset_id": result.source_asset_id,
                    "target_asset_id": result.target_asset_id,
                    "condition_type": result.condition_type,
                    "expected_state": result.expected_state,
                    "configuration_state": result.configuration_state,
                    "solver_state": result.solver_state,
                    "actual_state": result.actual_state,
                    "lifecycle_state": result.lifecycle_state.value,
                    "verification_level": result.verification_level,
                    "failure_reason": result.failure_reason,
                    "solver_executed": result.solver_executed,
                    "solver_error_code": result.solver_error_code,
                    "effect_verified": result.effect_verified,
                    "effect_measure": result.effect_measure,
                    "simulation_time": result.simulation_time,
                    "timestep": result.timestep,
                    "adapter": name,
                })
            self.status = CoordinatorStatus.FAILED
            self._last_error = (
                f"{name} adapter step failed at t={simulation_time}: {exc}"
            )
            raise RuntimeError(self._last_error) from exc

    def _refresh_availability_from(self, adapter: BaseAdapter) -> None:
        """Refresh the port registry from an adapter's latest result."""
        last_result = getattr(adapter, "last_result", None)
        result = last_result() if callable(last_result) else None
        if result is None:
            return
        for port in result.ports:
            self.port_availability[port.port_id] = port.availability

    def _record_service_history(self, simulation_time: float) -> None:
        """Sample domain service availability after a macro step."""
        services: dict[str, float] = {}
        for name, adapter in self.adapters.items():
            getter = getattr(adapter, "service_availability", None)
            if not callable(getter):
                continue
            value = getter()
            if value is not None:
                services[name] = float(value)
        self.service_history.append(
            ServiceHistoryPoint(
                simulation_time=simulation_time, services=services
            )
        )

    def _dispatch_event(self, event: SimulationEvent) -> dict[str, Any]:
        """Dispatch a disruption or repair event to its target adapter.

        Handler failures are collected so independent target adapters still
        receive the event. The coordinator records the failure on the event;
        it does not convert a scenario event failure into a successful apply.
        """
        if event.target_adapter is not None:
            if event.target_adapter not in self.adapters:
                raise RuntimeError(
                    "Event targets unknown adapter: "
                    f"{event.target_adapter!r}"
                )
            targets = [event.target_adapter]
        else:
            targets = list(self.adapters)

        handled: list[str] = []
        failures: list[str] = []
        for name in targets:
            handler = getattr(self.adapters[name], "handle_event", None)
            if not callable(handler):
                continue
            try:
                handler(event)
                handled.append(name)
            except Exception as exc:
                failures.append(
                    f"{name} adapter failed to handle event "
                    f"{event.event_id} at t={event.simulation_time}: {exc}"
                )

        result = {
            "targets": list(targets),
            "handled_by": handled,
            "failures": failures,
        }
        event.result = result
        if failures:
            raise RuntimeError("; ".join(failures))
        return result

    def _evaluate_dependencies(self) -> None:
        """Evaluate dependency edges through the shared engine.

        The coordinator supplies only context-specific policy: a fail-closed
        supplier reader and minimum aggregation. DAG ordering, response
        functions, hysteresis, multi-hop propagation and delay calculation
        are owned by :func:`evaluate_dependency_graph`.
        """
        enabled_deps = [dep for dep in self.dependencies if dep.enabled]
        if not enabled_deps:
            return

        def read_supplier(
            port_id: PortId,
            dependency: Dependency,
            working: Mapping[PortId, float],
        ) -> float:
            availability = self._supplier_availability(
                port_id,
                kind="dependency",
                identifier=dependency.dependency_id.value,
                source=working,
            )
            if availability <= 0.0:
                self._record_coupling_status(
                    "dependency",
                    dependency.dependency_id.value,
                    CouplingStatus.PORT_UNAVAILABLE,
                    supplier_port_id=port_id,
                    detail=(
                        "supplier port availability is zero; consumer "
                        "availability is reduced"
                    ),
                )
            return availability

        try:
            evaluation_pass = evaluate_dependency_graph(
                self.dependencies,
                self.port_availability,
                simulation_time=self.simulation_time,
                read_supplier=read_supplier,
                aggregation="min",
            )
        except CycleError:
            self.status = CoordinatorStatus.FAILED
            raise

        # Commit only after a complete pass. A fail-closed error therefore
        # cannot leave a partially propagated availability registry.
        self.port_availability.clear()
        self.port_availability.update(evaluation_pass.availability)

        # An applied change supersedes any older delayed decision for the
        # same consumer port; a new delayed decision replaces the previous
        # one so repeated evaluation at one instant cannot duplicate state.
        superseded_ports = {
            change.dependency.consumer_port_id
            for change in evaluation_pass.changes
            if change.applied and change.triggered
        }
        superseded_ports.update(
            scheduled.dependency.consumer_port_id
            for scheduled in evaluation_pass.scheduled_changes
        )
        if superseded_ports:
            self._pending_changes = [
                pending
                for pending in self._pending_changes
                if pending.consumer_port_id not in superseded_ports
            ]

        for scheduled in evaluation_pass.scheduled_changes:
            self._pending_changes.append(
                PendingChange(
                    dependency_id=scheduled.dependency.dependency_id,
                    consumer_port_id=scheduled.dependency.consumer_port_id,
                    target_availability=scheduled.target_availability,
                    effective_time=scheduled.effective_time,
                )
            )

        for change in evaluation_pass.changes:
            self.dependency_evaluations.append(
                DependencyEvaluation(
                    dependency_id=change.dependency.dependency_id,
                    simulation_time=self.simulation_time,
                    supplier_availability=change.supplier_availability,
                    consumer_availability_before=(
                        change.consumer_availability_before
                    ),
                    consumer_availability_after=change.target_availability,
                    response_function=change.response_type,
                    triggered=change.triggered,
                )
            )

    def _apply_pending_changes(self) -> None:
        """Apply pending changes whose delay has elapsed."""
        still_pending: list[PendingChange] = []
        for change in self._pending_changes:
            if change.effective_time <= self.simulation_time + 1e-9:
                self.port_availability[change.consumer_port_id] = (
                    change.target_availability
                )
            else:
                still_pending.append(change)
        self._pending_changes = still_pending

    def manifest(self) -> Optional[RunManifest]:
        """Return the run manifest, or None if the run hasn't completed."""
        return self._manifest

    def is_deterministic(self) -> bool:
        """True if the coordinator is configured for deterministic runs."""
        return self.config.seed is not None

    # Current coordinator checkpoint schema version (explicit for 5C-2).
    CHECKPOINT_SCHEMA_VERSION: int = 1

    def checkpoint(self) -> dict[str, Any]:
        """Create a serializable checkpoint of the coordinator state.

        Captures simulation time, port availability, adapter call counts,
        event count, dependency evaluations, pending changes and status.
        The checkpoint can be passed to :meth:`restore_from_checkpoint` to
        resume the simulation from this point.

        Returns:
            A dictionary containing the serializable coordinator state.
        """
        clock_record: Optional[dict[str, int]] = self.clock.checkpoint()
        if clock_record is not None and (
            abs(
                microseconds_to_seconds(clock_record["current_time_us"])
                - float(self.simulation_time)
            )
            > 1e-9
        ):
            # A caller may have mutated the legacy float time directly. Do
            # not present that inconsistent value as an authoritative clock.
            clock_record = None

        return {
            "checkpoint_schema_version": self.CHECKPOINT_SCHEMA_VERSION,
            "simulation_time": self.simulation_time,
            # Integer microseconds and the full pending event stream are
            # authoritative on restore. Legacy checkpoints without these
            # keys remain loadable and derive their clock from the float time.
            "clock": clock_record,
            "event_queue": self.event_queue.to_dict(),
            "event_records": list(self.event_records),
            "executed_event_ids": sorted(self.executed_event_ids),
            "scheduled_event_ids": sorted(self._scheduled_event_ids),
            "internal_event_ids": sorted(self._internal_event_ids),
            "event_counter": self._event_counter,
            "dependency_state_dirty": self._dependency_state_dirty,
            "port_availability": {
                pid.value: avail for pid, avail in self.port_availability.items()
            },
            "adapters_called": dict(self.adapters_called),
            "events_processed": self.events_processed,
            "dependency_evaluations": [
                asdict(e) for e in self.dependency_evaluations
            ],
            "pending_changes": [
                asdict(c) for c in self._pending_changes
            ],
            "coupling_evaluations": [
                decision.as_dict()
                for decision in self.coupling_evaluations
            ],
            "service_history": [
                asdict(point) for point in self.service_history
            ],
            "unconsumed_coupling_conditions": list(
                self.unconsumed_coupling_conditions
            ),
            "last_error": self._last_error,
            "status": self.status.value,
            "condition_application_results": list(
                self.condition_application_results
            ),
            "coupling_status_records": list(self.coupling_status_records),
            "adapter_checkpoints": {
                name: adapter.checkpoint()
                if hasattr(adapter, "checkpoint")
                else {}
                for name, adapter in self.adapters.items()
            },
        }

    def restore_from_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        """Restore coordinator state from a checkpoint.

        Restores simulation time, port availability, adapter call counts,
        event count, dependency evaluations, pending changes and status.

        Args:
            checkpoint: A checkpoint dictionary produced by
                :meth:`checkpoint`.

        Raises:
            ValueError: if the checkpoint is missing required fields, uses an
                unsupported schema version, or contains invalid state.
        """
        if not isinstance(checkpoint, dict):
            raise ValueError("Checkpoint must be a dictionary")

        required = {"simulation_time", "port_availability", "status"}
        missing = required - set(checkpoint.keys())
        if missing:
            raise ValueError(
                f"Checkpoint missing required fields: {sorted(missing)}"
            )

        version = checkpoint.get("checkpoint_schema_version")
        if version is not None:
            try:
                version_int = int(version)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Unsupported checkpoint_schema_version: {version!r}"
                ) from exc
            if version_int != self.CHECKPOINT_SCHEMA_VERSION:
                raise ValueError(
                    "Unsupported checkpoint schema version: "
                    f"{version_int} (expected {self.CHECKPOINT_SCHEMA_VERSION}). "
                    "Restore refused to avoid silent incompatibility."
                )

        if not isinstance(checkpoint["port_availability"], dict):
            raise ValueError("Checkpoint field 'port_availability' must be a dict")

        clock_record = checkpoint.get("clock")
        if clock_record is not None:
            self.clock = SimulationClock.from_checkpoint(clock_record)
            self.simulation_time = self.clock.current_time_seconds
        else:
            base_clock = SimulationClock.from_config(
                macro_step_seconds=self.config.macro_step_seconds,
                horizon_seconds=self.config.horizon_seconds,
            )
            try:
                self.clock = base_clock.advance_to_seconds(
                    float(checkpoint["simulation_time"])
                )
            except ValueError:
                # Legacy records could carry a time outside the configured
                # horizon. Preserve the observable float while keeping a
                # valid clock; event scheduling still rejects out-of-range
                # timestamps.
                self.clock = base_clock
            self.simulation_time = float(checkpoint["simulation_time"])

        self.port_availability = {}
        for pid_str, avail in checkpoint["port_availability"].items():
            try:
                avail_f = float(avail)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid port_availability for {pid_str!r}: {avail!r}"
                ) from exc
            if not math.isfinite(avail_f) or avail_f < 0.0 or avail_f > 1.0:
                raise ValueError(
                    f"Invalid port_availability for {pid_str!r}: {avail_f!r}"
                )
            self.port_availability[PortId(pid_str)] = avail_f
        self.adapters_called = dict(checkpoint.get("adapters_called", {}))
        try:
            self.events_processed = int(checkpoint.get("events_processed", 0))
        except (TypeError, ValueError) as exc:
            raise ValueError("Checkpoint field 'events_processed' is invalid") from exc
        try:
            self.status = CoordinatorStatus(checkpoint["status"])
        except Exception as exc:
            raise ValueError(
                f"Checkpoint has invalid status: {checkpoint['status']!r}"
            ) from exc

        # Restore the event stream before any resume run so completed events
        # cannot execute twice and pending events keep their deterministic key.
        if "event_queue" in checkpoint:
            self.event_queue = EventQueue.from_dict(checkpoint["event_queue"])
        else:
            self.event_queue = EventQueue()
        self.event_records = [
            dict(record) for record in checkpoint.get("event_records", [])
        ]
        self.executed_event_ids = set(
            checkpoint.get("executed_event_ids", [])
        ) | {
            record["event_id"]
            for record in self.event_records
            if record.get("status")
            in (
                EventStatus.APPLIED.value,
                EventStatus.FAILED.value,
                EventStatus.CANCELLED.value,
            )
        }
        queued_events = self.event_queue.events_in_order()
        self._scheduled_event_ids = set(
            checkpoint.get("scheduled_event_ids", [])
        ) | {event.event_id for event in queued_events}
        self._internal_event_ids = set(
            checkpoint.get("internal_event_ids", [])
        ) | {
            event.event_id
            for event in queued_events
            if event.provenance == "coordinator"
        }
        self._event_counter = int(
            checkpoint.get("event_counter", len(self._scheduled_event_ids))
        )
        self._dependency_state_dirty = bool(
            checkpoint.get("dependency_state_dirty", False)
        )

        # Restore dependency evaluation history.
        self.dependency_evaluations = [
            DependencyEvaluation(**e)
            for e in checkpoint.get("dependency_evaluations", [])
        ]

        # Restore pending delayed changes. Legacy checkpoints serialized
        # PortId with asdict(), so convert the nested value back explicitly.
        self._pending_changes = []
        for record in checkpoint.get("pending_changes", []):
            port_value = record["consumer_port_id"]
            if isinstance(port_value, dict):
                port_value = port_value["value"]
            self._pending_changes.append(
                PendingChange(
                    dependency_id=record["dependency_id"],
                    consumer_port_id=PortId(str(port_value)),
                    target_availability=float(record["target_availability"]),
                    effective_time=float(record["effective_time"]),
                )
            )

        # Restore pump coupling decisions and service history.
        self.coupling_evaluations = [
            PumpPowerDecision(
                coupling_id=decision["coupling_id"],
                pump_asset_id=AssetId(decision["pump_asset_id"]),
                simulation_time=float(decision["simulation_time"]),
                supplier_availability=float(
                    decision["supplier_availability"]
                ),
                available_power_kw=float(decision["available_power_kw"]),
                rated_power_kw=float(decision["rated_power_kw"]),
                enabled=bool(decision["enabled"]),
                response_model=PumpResponseModel(
                    decision["response_model"]
                ),
                reason=decision["reason"],
                provenance=Provenance(
                    decision.get("provenance", Provenance.DERIVED.value)
                ),
            )
            for decision in checkpoint.get("coupling_evaluations", [])
        ]
        self.service_history = [
            ServiceHistoryPoint(
                simulation_time=float(point["simulation_time"]),
                services={
                    str(name): float(value)
                    for name, value in point.get("services", {}).items()
                },
            )
            for point in checkpoint.get("service_history", [])
        ]
        self.unconsumed_coupling_conditions = list(
            checkpoint.get("unconsumed_coupling_conditions", [])
        )
        self.condition_application_results = list(
            checkpoint.get("condition_application_results", [])
        )
        self.coupling_status_records = list(
            checkpoint.get("coupling_status_records", [])
        )
        # Restore adapter checkpoint state.
        adapter_checkpoints = checkpoint.get("adapter_checkpoints", {})
        for name, adapter in self.adapters.items():
            if name in adapter_checkpoints and hasattr(adapter, "checkpoint_state"):
                adapter.checkpoint_state = adapter_checkpoints[name]
                if hasattr(adapter, "restore_from_checkpoint"):
                    adapter.restore_from_checkpoint(adapter_checkpoints[name])
        self._last_error = checkpoint.get("last_error")
