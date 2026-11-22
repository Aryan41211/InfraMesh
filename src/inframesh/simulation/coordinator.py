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
from typing import Any, Optional

from inframesh.adapters.base import BaseAdapter
from inframesh.coupling.contracts import PumpPowerDecision, PumpResponseModel
from inframesh.coupling.pump_power import PumpPowerCoupling
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.graph import DependencyGraph, CycleError
from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.port import ConditionLifecycleState, CouplingStatus
from inframesh.domain.provenance import Provenance
from inframesh.domain.serialization import model_hash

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


_APPLIED_CONDITION_STATES = frozenset(
    {
        ConditionLifecycleState.APPLIED.value,
        ConditionLifecycleState.VERIFIED.value,
    }
)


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
        self.event_queue = EventQueue()
        self.simulation_time: float = 0.0
        self.events_processed: int = 0
        self.adapters_called: dict[str, int] = {}
        self._event_counter: int = 0
        self._manifest: Optional[RunManifest] = None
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
        self._last_error = None

        # Initialize port availability from adapter results (all ports start
        # at their declared availability, default 1.0).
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

        # Process events in deterministic order. A failing adapter aborts
        # the run; in that case we still build a partial run manifest so
        # the failure and any partial results remain observable through
        # ``manifest()`` and the API, rather than being silently lost.
        try:
            while not self.event_queue.is_empty():
                event = self.event_queue.pop()
                self.simulation_time = event.simulation_time
                self.events_processed += 1

                if event.event_type == EventType.STOP:
                    self.status = CoordinatorStatus.COMPLETED
                    break

                if event.event_type in (
                    EventType.POWER_DISRUPTION,
                    EventType.WATER_DISRUPTION,
                    EventType.REPAIR_COMPLETE,
                ):
                    self._dispatch_event(event)
                    continue

                if event.event_type == EventType.MACRO_BOUNDARY:
                    self._handle_macro_boundary(event)
        except Exception:
            self.status = CoordinatorStatus.FAILED
            self._manifest = self._build_manifest(scenario_hash)
            raise

        self._manifest = self._build_manifest(scenario_hash)
        return self._manifest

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
        }

        config_hash = model_hash(self.config.__dict__)

        return RunManifest(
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
    ) -> float:
        """Read a supplier port availability, failing closed when unusable.

        A port that was never reported by an adapter cannot be assumed
        healthy. Missing or malformed availability aborts the run and is
        recorded as ``SUPPLIER_MISSING`` rather than being converted to
        the neutral value ``1.0``.
        """
        if port_id not in self.port_availability:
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

        value = float(self.port_availability[port_id])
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

    def _dispatch_event(self, event: SimulationEvent) -> None:
        """Dispatch a disruption or repair event to its target adapter."""
        if event.target_adapter is not None:
            if event.target_adapter not in self.adapters:
                self.status = CoordinatorStatus.FAILED
                raise RuntimeError(
                    "Event targets unknown adapter: "
                    f"{event.target_adapter!r}"
                )
            targets = [event.target_adapter]
        else:
            targets = list(self.adapters)

        for name in targets:
            handler = getattr(self.adapters[name], "handle_event", None)
            if not callable(handler):
                continue
            try:
                handler(event)
            except Exception as exc:
                self.status = CoordinatorStatus.FAILED
                self._last_error = (
                    f"{name} adapter failed to handle event "
                    f"{event.event_id} at t={event.simulation_time}: {exc}"
                )
                raise RuntimeError(self._last_error) from exc

    def _evaluate_dependencies(self) -> None:
        """Evaluate dependency edges in DAG order.

        Dependencies are evaluated after all adapters have been called
        at a macro boundary. Evaluation order follows the dependency
        graph topological order (supplier before consumer), so that a
        supplier's availability is propagated to its consumers before
        those consumers are themselves evaluated as suppliers.

        For each dependency, the supplier port's availability is read
        from the port registry, the response function (proportional,
        step, linear or assumed-custom) is applied, fail/restore
        thresholds and hysteresis are enforced, and the resulting
        consumer availability is recorded. Changes subject to
        ``delay_seconds`` are scheduled as pending changes rather than
        applied immediately.

        When multiple suppliers feed the same consumer, the most
        restrictive (minimum) supplier availability wins, so that any
        supplier failure propagates to the consumer.
        """
        enabled_deps = [dep for dep in self.dependencies if dep.enabled]
        if not enabled_deps:
            return

        dep_graph = DependencyGraph()
        for dep in enabled_deps:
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

        # Phase 1: compute target availability for each dependency in
        # topological order (supplier before consumer).
        targets: dict[PortId, float] = {}
        for supplier_asset_id in order:
            for dep in enabled_deps:
                if dep.supplier_asset_id.value != supplier_asset_id:
                    continue
                target = self._compute_dependency_target(dep)
                consumer_port = dep.consumer_port_id
                # Multiple suppliers to one consumer: most restrictive
                # (minimum) availability wins so any supplier failure
                # propagates.
                if consumer_port in targets:
                    targets[consumer_port] = min(
                        targets[consumer_port], target
                    )
                else:
                    targets[consumer_port] = target

        # Phase 2: apply all targets, recording evaluations and scheduling
        # delayed changes.
        for dep in enabled_deps:
            consumer_port = dep.consumer_port_id
            target = targets[consumer_port]
            supplier_availability = self._supplier_availability(
                dep.supplier_port_id,
                kind="dependency",
                identifier=dep.dependency_id.value,
            )
            if supplier_availability <= 0.0:
                self._record_coupling_status(
                    "dependency",
                    dep.dependency_id.value,
                    CouplingStatus.PORT_UNAVAILABLE,
                    supplier_port_id=dep.supplier_port_id,
                    detail=(
                        "supplier port availability is zero; consumer "
                        "availability is reduced"
                    ),
                )
            consumer_availability_before = self.port_availability.get(
                consumer_port, 1.0
            )
            target = max(0.0, min(1.0, target))
            triggered = abs(target - consumer_availability_before) > 1e-9

            # Record the evaluation regardless of whether availability
            # changed.
            self.dependency_evaluations.append(
                DependencyEvaluation(
                    dependency_id=dep.dependency_id,
                    simulation_time=self.simulation_time,
                    supplier_availability=supplier_availability,
                    consumer_availability_before=consumer_availability_before,
                    consumer_availability_after=target,
                    response_function=dep.response_function.value,
                    triggered=triggered,
                )
            )

            # Apply immediately or schedule as a pending change if a delay
            # is configured.
            if triggered and dep.delay_seconds > 0:
                self._pending_changes.append(
                    PendingChange(
                        dependency_id=dep.dependency_id,
                        consumer_port_id=consumer_port,
                        target_availability=target,
                        effective_time=self.simulation_time + dep.delay_seconds,
                    )
                )
            else:
                self.port_availability[consumer_port] = target

    def _compute_dependency_target(
        self, dep: Dependency
    ) -> float:
        """Compute the target consumer availability for one dependency.

        Reads supplier availability, applies the response function and
        fail/restore thresholds with hysteresis. Returns the clamped
        target availability in [0, 1].
        """
        supplier_availability = self._supplier_availability(
            dep.supplier_port_id,
            kind="dependency",
            identifier=dep.dependency_id.value,
        )
        consumer_availability_before = self.port_availability.get(
            dep.consumer_port_id, 1.0
        )

        # Determine the target consumer availability from the response
        # function.
        if dep.response_function == DependencyResponse.PROPORTIONAL:
            target = supplier_availability
        elif dep.response_function == DependencyResponse.STEP:
            fail_threshold = (
                dep.fail_threshold if dep.fail_threshold is not None else 0.0
            )
            restore_threshold = (
                dep.restore_threshold
                if dep.restore_threshold is not None
                else 1.0
            )
            if supplier_availability < fail_threshold:
                target = 0.0
            elif supplier_availability >= restore_threshold:
                target = 1.0
            else:
                # Inside the hysteresis band: maintain the previous
                # consumer availability (no flip-flop at the boundary).
                target = consumer_availability_before
        elif dep.response_function == DependencyResponse.LINEAR:
            # Consumer availability scales with supplier availability,
            # capped by the demand-to-capacity ratio.
            ratio = 1.0
            if dep.capacity is not None and dep.capacity.value > 0:
                if dep.nominal_demand is not None:
                    ratio = min(
                        1.0,
                        dep.nominal_demand.value / dep.capacity.value,
                    )
            target = supplier_availability * ratio
        else:
            # DependencyResponse.ASSUMED_CUSTOM: no propagation model is
            # available; the relationship is explicitly assumed and the
            # consumer availability is left unchanged.
            target = consumer_availability_before

        return max(0.0, min(1.0, target))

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

    def checkpoint(self) -> dict[str, Any]:
        """Create a serializable checkpoint of the coordinator state.

        Captures simulation time, port availability, adapter call counts,
        event count, dependency evaluations, pending changes and status.
        The checkpoint can be passed to :meth:`restore_from_checkpoint` to
        resume the simulation from this point.

        Returns:
            A dictionary containing the serializable coordinator state.
        """
        return {
            "simulation_time": self.simulation_time,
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
            ValueError: if the checkpoint is missing required fields.
        """
        required = {"simulation_time", "port_availability", "status"}
        missing = required - set(checkpoint.keys())
        if missing:
            raise ValueError(
                f"Checkpoint missing required fields: {sorted(missing)}"
            )

        self.simulation_time = float(checkpoint["simulation_time"])
        self.port_availability = {}
        for pid_str, avail in checkpoint["port_availability"].items():
            self.port_availability[PortId(pid_str)] = float(avail)
        self.adapters_called = dict(checkpoint.get("adapters_called", {}))
        self.events_processed = int(checkpoint.get("events_processed", 0))
        self.status = CoordinatorStatus(checkpoint["status"])

        # Restore dependency evaluation history.
        self.dependency_evaluations = [
            DependencyEvaluation(**e)
            for e in checkpoint.get("dependency_evaluations", [])
        ]

        # Restore pending delayed changes.
        self._pending_changes = [
            PendingChange(**c) for c in checkpoint.get("pending_changes", [])
        ]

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
