"""Dependency-aware service-restoration eligibility.

Physical repair completion and service restoration are separate facts. A
repair crew can finish work on an asset while the asset remains unavailable
because a declared supplier is still down, a propagation delay has not
elapsed, or the asset's service port is unknown.

This module delegates every graph decision to the single Prompt 4A engine,
:func:`inframesh.dependencies.evaluator.evaluate_dependency_graph`. It does
not run its own propagation loop, clock or event scheduler.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from inframesh.dependencies.evaluator import evaluate_dependency_graph
from inframesh.domain.dependency import Dependency
from inframesh.domain.graph import CycleError
from inframesh.domain.ids import PortId

from .repair_task import (
    RepairStatus,
    RepairTask,
    ServiceRestorationStatus,
)


@dataclass(frozen=True)
class ServiceRestorationCheck:
    """Result of verifying one completed repair's service restoration.

    ``unresolved_dependencies`` contains dependency IDs, or an explicit
    ``missing-port:`` marker when the service port itself is unknown.
    ``effective_time_seconds`` is populated when a Prompt 4B propagation
    delay prevents immediate restoration.
    """

    task_id: str
    service_port_id: PortId
    status: ServiceRestorationStatus
    availability: float
    unresolved_dependencies: tuple[str, ...] = ()
    effective_time_seconds: Optional[float] = None
    cycle_detected: bool = False

    @property
    def restored(self) -> bool:
        """True only when the evaluator confirms full service availability."""
        return (
            self.status is ServiceRestorationStatus.RESTORED
            and not self.cycle_detected
        )


def _cycle_check(
    task: RepairTask,
    service_port_id: PortId,
    dependencies: Sequence[Dependency],
    availability: float,
) -> ServiceRestorationCheck:
    """Fail closed for a cyclic graph without attempting another pass."""
    unresolved = tuple(
        sorted(
            dependency.dependency_id.value
            for dependency in dependencies
            if dependency.enabled
        )
    )
    return ServiceRestorationCheck(
        task_id=task.task_id,
        service_port_id=service_port_id,
        status=ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY,
        availability=availability,
        unresolved_dependencies=unresolved,
        cycle_detected=True,
    )


def evaluate_service_restoration(
    task: RepairTask,
    *,
    dependencies: Sequence[Dependency],
    port_availability: Mapping[PortId, float],
    service_port_id: PortId,
    simulation_time_seconds: float = 0.0,
    restored_threshold: float = 1.0 - 1e-9,
) -> ServiceRestorationCheck:
    """Verify whether a physically completed repair restored service.

    Args:
        task: physically completed repair job.
        dependencies: declared dependency edges, using Prompt 4A semantics.
        port_availability: current service-port availability snapshot.
        service_port_id: output service port belonging to ``task.asset_id``.
        simulation_time_seconds: coordinator time used for propagation delay.
        restored_threshold: minimum availability that counts as restored.

    Raises:
        ValueError: if the task is not physically complete, the threshold is
            outside [0, 1], or the time is negative.
    """
    if task.status is not RepairStatus.COMPLETED:
        raise ValueError(
            "service restoration can only be verified for a completed repair"
        )
    if not 0.0 <= restored_threshold <= 1.0:
        raise ValueError("restored_threshold must be in [0, 1]")
    if simulation_time_seconds < 0:
        raise ValueError("simulation_time_seconds must be non-negative")

    if service_port_id not in port_availability:
        return ServiceRestorationCheck(
            task_id=task.task_id,
            service_port_id=service_port_id,
            status=ServiceRestorationStatus.BLOCKED_BY_COUPLING,
            availability=0.0,
            unresolved_dependencies=(
                f"missing-port:{service_port_id.value}",
            ),
        )

    try:
        evaluation = evaluate_dependency_graph(
            dependencies,
            port_availability,
            simulation_time=simulation_time_seconds,
            # Recovery eligibility follows the coordinator's fail-safe rule:
            # any failed supplier keeps the consumer unavailable.
            aggregation="min",
        )
    except CycleError:
        return _cycle_check(
            task,
            service_port_id,
            dependencies,
            port_availability.get(service_port_id, 0.0),
        )

    availability = float(
        evaluation.availability.get(
            service_port_id,
            port_availability.get(service_port_id, 0.0),
        )
    )
    pending = [
        change
        for change in evaluation.scheduled_changes
        if change.dependency.consumer_port_id == service_port_id
    ]
    if pending:
        return ServiceRestorationCheck(
            task_id=task.task_id,
            service_port_id=service_port_id,
            status=ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY,
            availability=availability,
            unresolved_dependencies=tuple(
                sorted(
                    {
                        change.dependency.dependency_id.value
                        for change in pending
                    }
                )
            ),
            effective_time_seconds=min(
                change.effective_time for change in pending
            ),
        )

    if availability + 1e-9 >= restored_threshold:
        return ServiceRestorationCheck(
            task_id=task.task_id,
            service_port_id=service_port_id,
            status=ServiceRestorationStatus.RESTORED,
            availability=availability,
        )

    unresolved = tuple(
        sorted(
            dependency.dependency_id.value
            for dependency in dependencies
            if dependency.enabled
            and dependency.consumer_asset_id == task.asset_id
        )
    )
    if unresolved:
        status = ServiceRestorationStatus.BLOCKED_BY_DEPENDENCY
    else:
        status = ServiceRestorationStatus.BLOCKED_BY_COUPLING
    return ServiceRestorationCheck(
        task_id=task.task_id,
        service_port_id=service_port_id,
        status=status,
        availability=availability,
        unresolved_dependencies=unresolved,
    )


def apply_service_restoration(
    task: RepairTask,
    check: ServiceRestorationCheck,
) -> None:
    """Record a restoration check on a completed repair job."""
    if task.task_id != check.task_id:
        raise ValueError(
            f"restoration check belongs to {check.task_id}, not {task.task_id}"
        )
    if check.restored:
        task.mark_service_restored()
    else:
        task.mark_service_blocked(
            check.status,
            check.unresolved_dependencies,
        )
