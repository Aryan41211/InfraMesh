"""Dependency evaluator — authoritative cascade propagation through a DAG.

This module owns the single dependency-evaluation implementation used by
both the standalone :class:`DependencyEvaluator` and the simulation
coordinator. It evaluates service-port dependencies in topological order,
applies the declared response functions with fail/restore hysteresis,
aggregates multiple suppliers with a caller-selected policy, and
represents delays as scheduled changes.

A caller supplies the supplier-read policy. The standalone evaluator keeps
its historical deterministic placeholder of ``0.0`` for an unregistered
supplier; the coordinator injects a fail-closed reader that aborts on
missing or invalid supplier data. No availability policy is duplicated in
the coordinator.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Mapping, Optional, Sequence

from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.graph import CycleError, DependencyGraph
from inframesh.domain.ids import PortId
from inframesh.domain.port import ServicePort
from inframesh.domain.serialization import model_hash

from .response import ResponseFunction, ResponseType


@dataclass(frozen=True)
class CascadeStep:
    """One step in a cascade explanation.

    Records which dependency fired, what changed, and why.
    """

    dependency_id: str
    supplier_asset_id: str
    consumer_asset_id: str
    supplier_port_id: str
    consumer_port_id: str
    supplier_availability_before: float
    supplier_availability_after: float
    consumer_availability_before: float
    consumer_availability_after: float
    response_type: str
    applied_delay_seconds: float
    reason: str


@dataclass
class CascadeExplanation:
    """Complete causal explanation of a service disruption cascade."""

    trigger_asset_id: str
    trigger_event: str  # e.g. "power_supply_disruption"
    steps: list[CascadeStep] = field(default_factory=list)
    affected_consumer_ports: list[str] = field(default_factory=list)
    total_affected_assets: int = 0

    def add_step(self, step: CascadeStep) -> None:
        """Add a cascade step to the explanation."""
        self.steps.append(step)
        if step.consumer_port_id not in self.affected_consumer_ports:
            self.affected_consumer_ports.append(step.consumer_port_id)

    def summary(self) -> str:
        """Human-readable summary of the cascade."""
        if not self.steps:
            return "No cascade: trigger had no downstream effects."
        lines = [f"Cascade from {self.trigger_asset_id} ({self.trigger_event}):"]
        for step in self.steps:
            lines.append(
                f"  {step.supplier_asset_id} -> {step.consumer_asset_id}: "
                f"availability {step.supplier_availability_before:.2f} "
                f"-> {step.consumer_availability_after:.2f} "
                f"({step.response_type})"
            )
        return "\n".join(lines)


@dataclass
class EvaluationResult:
    """Result of dependency evaluation.

    Contains updated port availabilities, cascade explanation, and
    reproducibility metadata.
    """

    port_availabilities: dict[str, float]  # port_id.value -> availability
    explanation: CascadeExplanation
    evaluation_hash: str
    dependencies_evaluated: int
    cycles_detected: bool = False


@dataclass(frozen=True)
class DependencyChange:
    """One dependency decision produced by the authoritative engine.

    ``target_availability`` is the aggregated target for the consumer port.
    ``applied`` is False when the change was scheduled for a future time;
    scheduled changes do not affect downstream evaluation until applied.
    """

    dependency: Dependency
    supplier_availability: float
    consumer_availability_before: float
    target_availability: float
    response_type: str
    delay_seconds: float
    effective_time: float
    applied: bool
    triggered: bool


@dataclass(frozen=True)
class DependencyEvaluationPass:
    """Complete result of one dependency evaluation pass.

    The caller commits ``availability`` and ``scheduled_changes`` only after
    the pass completes, so a fail-closed supplier error cannot leave a
    partially propagated state.
    """

    changes: list[DependencyChange]
    availability: dict[PortId, float]
    scheduled_changes: list[DependencyChange]


SupplierReader = Callable[[PortId, Dependency, Mapping[PortId, float]], float]


def _clamp_availability(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_dependency_target(
    dependency: Dependency,
    supplier_availability: float,
    consumer_availability_before: float,
) -> float:
    """Compute one dependency's consumer target availability.

    This is the single implementation of response functions, fail/restore
    hysteresis and demand-to-capacity scaling. ``ASSUMED_CUSTOM`` intentionally
    leaves the consumer unchanged because no quantitative mapping exists.

    When at least one threshold is declared, an absent fail threshold acts as
    ``0.0`` and an absent restore threshold acts as ``1.0``. This preserves the
    coordinator's one-sided threshold behaviour: a fail-only edge can still
    recover at full supplier availability.
    """
    if dependency.response_function == DependencyResponse.ASSUMED_CUSTOM:
        return _clamp_availability(consumer_availability_before)

    if dependency.response_function == DependencyResponse.LINEAR:
        ratio = 1.0
        if dependency.capacity is not None and dependency.capacity.value > 0:
            if dependency.nominal_demand is not None:
                ratio = min(
                    1.0,
                    dependency.nominal_demand.value / dependency.capacity.value,
                )
        response = ResponseFunction(
            response_type=ResponseType.LINEAR,
            slope=ratio,
            intercept=0.0,
        )
    elif dependency.response_function == DependencyResponse.STEP:
        fail_threshold = dependency.fail_threshold
        if fail_threshold is None:
            fail_threshold = dependency.restore_threshold
        if fail_threshold is None:
            fail_threshold = 0.5
        response = ResponseFunction(
            response_type=ResponseType.STEP,
            step_threshold=fail_threshold,
        )
    else:
        response = ResponseFunction(response_type=ResponseType.PROPORTIONAL)

    raw_target = response.evaluate(supplier_availability)
    fail_threshold = dependency.fail_threshold
    restore_threshold = dependency.restore_threshold

    if fail_threshold is None and restore_threshold is None:
        return _clamp_availability(raw_target)

    effective_fail = 0.0 if fail_threshold is None else fail_threshold
    effective_restore = 1.0 if restore_threshold is None else restore_threshold
    if supplier_availability < effective_fail:
        return _clamp_availability(raw_target)
    if supplier_availability >= effective_restore:
        return _clamp_availability(raw_target)
    # Inside the hysteresis band: keep the current consumer state.
    return _clamp_availability(consumer_availability_before)


def evaluate_dependency_graph(
    dependencies: Sequence[Dependency],
    availability: Mapping[PortId, float],
    *,
    simulation_time: float = 0.0,
    read_supplier: Optional[SupplierReader] = None,
    aggregation: str = "last",
    apply_delayed_immediately: bool = False,
) -> DependencyEvaluationPass:
    """Evaluate all dependencies in deterministic topological order.

    Changes are computed against a private working copy of ``availability``.
    Immediate changes update that copy before downstream dependencies are
    evaluated, which is what makes multi-hop propagation work. Delayed
    changes are returned in ``scheduled_changes`` and do not affect the
    working copy until the caller applies them.

    ``aggregation`` selects how several dependencies targeting the same
    consumer port are combined. ``"last"`` preserves the standalone
    evaluator's historical last-write-wins contract; ``"min"`` implements the
    coordinator's fail-safe rule that any supplier failure propagates.

    ``apply_delayed_immediately`` preserves the standalone evaluator's
    historical no-clock behaviour: the delay is still recorded on each change,
    but the availability is committed in this pass instead of being returned
    as a scheduled change.

    Raises:
        CycleError: if the dependency graph contains a cycle (ADR-006).
        ValueError: if ``aggregation`` is not a supported policy.
    """
    if aggregation not in ("last", "min"):
        raise ValueError(f"Unsupported aggregation policy: {aggregation!r}")

    # Explicitly disabled edges are absent from the evaluation DAG, so they
    # cannot constrain ordering or introduce a cycle.
    enabled = [dependency for dependency in dependencies if dependency.enabled]
    if not enabled:
        return DependencyEvaluationPass(
            changes=[],
            availability=dict(availability),
            scheduled_changes=[],
        )

    graph = DependencyGraph()
    for dependency in enabled:
        graph.add_edge(
            dependency.supplier_asset_id.value,
            dependency.consumer_asset_id.value,
            dependency.dependency_id.value,
        )
    order = graph.topological_order()

    def default_reader(
        port_id: PortId,
        _dependency: Dependency,
        current_availability: Mapping[PortId, float],
    ) -> float:
        # Standalone compatibility: an unregistered supplier is a
        # conservative zero, never an assumed healthy 1.0. Reads use the
        # working copy so earlier DAG steps can propagate multi-hop.
        return float(current_availability.get(port_id, 0.0))

    supplier_reader = read_supplier or default_reader
    working = dict(availability)
    changes: list[DependencyChange] = []
    scheduled_changes: list[DependencyChange] = []

    deps_by_consumer: dict[str, list[Dependency]] = defaultdict(list)
    for dependency in enabled:
        deps_by_consumer[dependency.consumer_asset_id.value].append(dependency)

    for asset_id in order:
        deps_by_port: dict[PortId, list[Dependency]] = defaultdict(list)
        for dependency in deps_by_consumer.get(asset_id, []):
            deps_by_port[dependency.consumer_port_id].append(dependency)

        for consumer_port, port_dependencies in deps_by_port.items():
            evaluated: list[DependencyChange] = []
            for dependency in port_dependencies:
                supplier_availability = supplier_reader(
                    dependency.supplier_port_id, dependency, working
                )
                consumer_before = working.get(consumer_port, 1.0)
                target = compute_dependency_target(
                    dependency,
                    supplier_availability,
                    consumer_before,
                )
                evaluated.append(
                    DependencyChange(
                        dependency=dependency,
                        supplier_availability=supplier_availability,
                        consumer_availability_before=consumer_before,
                        target_availability=_clamp_availability(target),
                        response_type=dependency.response_function.value,
                        delay_seconds=dependency.delay_seconds,
                        effective_time=simulation_time + dependency.delay_seconds,
                        applied=True,
                        triggered=(
                            abs(_clamp_availability(target) - consumer_before)
                            > 1e-9
                        ),
                    )
                )

            if aggregation == "last":
                # Historical standalone contract: the last dependency
                # evaluated for a port wins.
                chosen = evaluated[-1]
                aggregated_target = chosen.target_availability
            else:
                # Coordinator contract: the most restrictive supplier wins.
                aggregated_target = min(
                    change.target_availability for change in evaluated
                )
                earliest = min(
                    item.effective_time
                    for item in evaluated
                    if item.target_availability == aggregated_target
                )
                chosen = next(
                    change
                    for change in evaluated
                    if change.target_availability == aggregated_target
                    and change.effective_time == earliest
                )
            consumer_before = evaluated[0].consumer_availability_before
            triggered = abs(aggregated_target - consumer_before) > 1e-9
            should_schedule = (
                triggered
                and chosen.delay_seconds > 0
                and not apply_delayed_immediately
            )

            if should_schedule:
                scheduled_changes.append(chosen)
                applied = False
            else:
                working[consumer_port] = aggregated_target
                applied = True

            for change in evaluated:
                changes.append(
                    DependencyChange(
                        dependency=change.dependency,
                        supplier_availability=change.supplier_availability,
                        consumer_availability_before=consumer_before,
                        target_availability=aggregated_target,
                        response_type=change.response_type,
                        delay_seconds=chosen.delay_seconds,
                        effective_time=chosen.effective_time,
                        applied=applied,
                        triggered=triggered,
                    )
                )

    return DependencyEvaluationPass(
        changes=changes,
        availability=working,
        scheduled_changes=scheduled_changes,
    )


class DependencyEvaluator:
    """Standalone service-port dependency evaluator.

    The class is a thin stateful adapter over
    :func:`evaluate_dependency_graph`; all response, ordering, aggregation
    and delay semantics are owned by that shared function.
    """

    def __init__(self) -> None:
        self.dependencies: list[Dependency] = []
        self._port_availabilities: dict[str, float] = {}
        self._port_registry: dict[str, ServicePort] = {}

    def register_port(self, port: ServicePort, availability: float) -> None:
        """Register a service port with its current availability.

        Args:
            port: service port.
            availability: current availability fraction in [0, 1].
        """
        if not 0.0 <= availability <= 1.0:
            raise ValueError(
                f"Availability must be in [0, 1], got {availability}"
            )
        self._port_availabilities[port.port_id.value] = availability
        self._port_registry[port.port_id.value] = port

    def add_dependency(self, dependency: Dependency) -> None:
        """Add a dependency edge to the evaluation graph."""
        self.dependencies.append(dependency)

    def set_availability(self, port_id: PortId, availability: float) -> None:
        """Set the availability of a registered port (e.g. exogenous event)."""
        if port_id.value not in self._port_availabilities:
            raise ValueError(f"Port {port_id.value} not registered")
        if not 0.0 <= availability <= 1.0:
            raise ValueError(
                f"Availability must be in [0, 1], got {availability}"
            )
        self._port_availabilities[port_id.value] = availability

    def get_availability(self, port_id: PortId) -> float:
        """Get the current availability of a registered port."""
        return self._port_availabilities[port_id.value]

    def evaluate(
        self,
        trigger_asset_id: Optional[str] = None,
        trigger_event: str = "unspecified",
    ) -> EvaluationResult:
        """Evaluate all dependencies and compute consumer availabilities.

        Cycles are reported through ``cycles_detected`` rather than raised,
        preserving the standalone evaluator contract (ADR-006). Delays are
        recorded but applied immediately because this class has no clock or
        pending-change queue.
        """
        try:
            evaluation_pass = evaluate_dependency_graph(
                self.dependencies,
                {
                    PortId(port_id): availability
                    for port_id, availability in self._port_availabilities.items()
                },
                apply_delayed_immediately=True,
            )
        except CycleError:
            return EvaluationResult(
                port_availabilities=dict(self._port_availabilities),
                explanation=CascadeExplanation(
                    trigger_asset_id=trigger_asset_id or "unknown",
                    trigger_event=trigger_event,
                ),
                evaluation_hash=self._compute_hash(),
                dependencies_evaluated=0,
                cycles_detected=True,
            )

        availability_before = dict(self._port_availabilities)
        self._port_availabilities = {
            port_id.value: availability
            for port_id, availability in evaluation_pass.availability.items()
        }

        explanation = CascadeExplanation(
            trigger_asset_id=trigger_asset_id or "unknown",
            trigger_event=trigger_event,
        )
        for change in evaluation_pass.changes:
            if not change.triggered:
                continue
            dependency = change.dependency
            fail_threshold = dependency.fail_threshold
            restore_threshold = dependency.restore_threshold
            below_fail = (
                fail_threshold is not None
                and change.supplier_availability < fail_threshold
            )
            above_restore = (
                restore_threshold is not None
                and change.supplier_availability >= restore_threshold
            )
            if below_fail:
                reason = "supplier availability below fail threshold"
            elif above_restore:
                reason = "supplier availability at/above restore threshold"
            else:
                reason = "supplier availability changed"
            explanation.add_step(
                CascadeStep(
                    dependency_id=dependency.dependency_id.value,
                    supplier_asset_id=dependency.supplier_asset_id.value,
                    consumer_asset_id=dependency.consumer_asset_id.value,
                    supplier_port_id=dependency.supplier_port_id.value,
                    consumer_port_id=dependency.consumer_port_id.value,
                    supplier_availability_before=availability_before.get(
                        dependency.supplier_port_id.value,
                        change.supplier_availability,
                    ),
                    supplier_availability_after=change.supplier_availability,
                    consumer_availability_before=change.consumer_availability_before,
                    consumer_availability_after=change.target_availability,
                    response_type=change.response_type,
                    applied_delay_seconds=change.delay_seconds,
                    reason=reason,
                )
            )

        return EvaluationResult(
            port_availabilities=dict(self._port_availabilities),
            explanation=explanation,
            evaluation_hash=self._compute_hash(),
            dependencies_evaluated=len(
                [dependency for dependency in self.dependencies if dependency.enabled]
            ),
            cycles_detected=False,
        )

    def _compute_hash(self) -> str:
        """Compute a hash of the current evaluation state."""
        state = {
            "port_availabilities": self._port_availabilities,
            "dependencies": [
                {
                    "dependency_id": d.dependency_id.value,
                    "supplier_asset_id": d.supplier_asset_id.value,
                    "consumer_asset_id": d.consumer_asset_id.value,
                    "supplier_port_id": d.supplier_port_id.value,
                    "consumer_port_id": d.consumer_port_id.value,
                    "service_type": d.service_type,
                    "response_function": d.response_function.value,
                    "fail_threshold": d.fail_threshold,
                    "restore_threshold": d.restore_threshold,
                    "delay_seconds": d.delay_seconds,
                    "backup_endurance_hours": d.backup_endurance_hours,
                    "provenance": d.provenance.value,
                }
                for d in self.dependencies
            ],
        }
        return model_hash(state)
