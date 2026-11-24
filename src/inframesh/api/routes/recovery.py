"""Recovery scheduling routes.

Endpoints for running repair-task scheduling with configurable recovery
policies and for comparing multiple policies under identical resources.
Request and response bodies are described by shared Pydantic schemas so the
OpenAPI contract matches runtime validation.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from inframesh.api.schemas import (
    RecoveryCompareRequest,
    RecoveryCompareResponse,
    RecoveryPolicyResultResponse,
    RecoveryScheduleRequest,
    RecoveryScheduleResponse,
    RepairResourceRequest,
    RepairTaskRequest,
)
from inframesh.domain.ids import AssetId
from inframesh.recovery.policy import (
    DependencyAwarePolicy,
    CriticalityFirstPolicy,
    FIFOPolicy,
    ShortestDurationPolicy,
)
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairTask
from inframesh.recovery.scheduler import Scheduler

router = APIRouter()

_POLICY_FACTORIES: dict[str, Any] = {
    "fifo": FIFOPolicy,
    "shortest_duration": ShortestDurationPolicy,
    "criticality_first": CriticalityFirstPolicy,
    "dependency_aware": DependencyAwarePolicy,
}


def _parse_resource(request: RepairResourceRequest) -> RepairResource:
    """Convert a validated resource request into the domain model."""
    return RepairResource(
        resource_id=request.resource_id,
        skill=Skill(name=request.skill.name, proficiency=request.skill.proficiency),
        quantity=request.quantity,
        depot_id=request.depot_id,
        available_from_hours=request.available_from_hours,
    )


def _parse_task(request: RepairTaskRequest) -> RepairTask:
    """Convert a validated task request into the domain model."""
    return RepairTask(
        task_id=request.task_id,
        asset_id=AssetId(request.asset_id),
        required_skill=request.required_skill,
        duration_hours=request.duration_hours,
        precedence_tasks=list(request.precedence_tasks),
        asset_criticality=request.asset_criticality,
        failure_time_hours=request.failure_time_hours,
        disruption_id=request.disruption_id,
        earliest_start_time_hours=request.earliest_start_time_hours,
        required_units=request.required_units,
    )


def _rebuild_resource(resource: RepairResource) -> RepairResource:
    """Create an independent resource copy for a fair policy comparison."""
    return RepairResource.from_dict(resource.to_dict())


def _rebuild_task(task: RepairTask) -> RepairTask:
    """Create an independent task copy for a fair policy comparison."""
    return RepairTask.from_dict(task.to_dict())


@router.post("/schedule", response_model=RecoveryScheduleResponse)
async def schedule_recovery(payload: RecoveryScheduleRequest) -> RecoveryScheduleResponse:
    """Schedule repair tasks using a single recovery policy."""
    policy_name = payload.policy
    if policy_name not in _POLICY_FACTORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown policy '{policy_name}'. Available: "
            f"{', '.join(sorted(_POLICY_FACTORIES))}",
        )

    tasks = [_parse_task(t) for t in payload.tasks]
    resources = [_parse_resource(r) for r in payload.resources]

    if not tasks:
        raise HTTPException(status_code=400, detail="No tasks provided.")
    if not resources:
        raise HTTPException(status_code=400, detail="No resources provided.")

    policy_cls = _POLICY_FACTORIES[policy_name]
    scheduler = Scheduler(
        policy=policy_cls(),
        resources=resources,
        depot_distances_km={
            depot: dict(distances)
            for depot, distances in payload.depot_distances_km.items()
        },
    )
    for task in tasks:
        scheduler.add_task(task)

    try:
        result = scheduler.schedule()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return RecoveryScheduleResponse(
        policy_type=result.policy_type.value,
        makespan_hours=result.makespan_hours,
        total_downtime_hours=result.total_downtime_hours,
        resource_utilization=result.resource_utilization,
        all_tasks_completed=result.all_tasks_completed,
        schedules=[
            {
                "task_id": s.task_id,
                "resource_id": s.resource_id,
                "start_time_hours": s.start_time_hours,
                "completion_time_hours": s.completion_time_hours,
            }
            for s in result.policy_result.schedules
        ],
        tasks_completed=result.policy_result.tasks_completed,
        tasks_pending=result.policy_result.tasks_pending,
    )


@router.post("/compare", response_model=RecoveryCompareResponse)
async def compare_policies(payload: RecoveryCompareRequest) -> RecoveryCompareResponse:
    """Run identical tasks with multiple recovery policies and compare them."""
    tasks = [_parse_task(t) for t in payload.tasks]
    resources = [_parse_resource(r) for r in payload.resources]

    if not tasks:
        raise HTTPException(status_code=400, detail="No tasks provided.")
    if not resources:
        raise HTTPException(status_code=400, detail="No resources provided.")

    depot_distances = {
        depot: dict(distances)
        for depot, distances in payload.depot_distances_km.items()
    }

    results: dict[str, RecoveryPolicyResultResponse] = {}
    for name in payload.policies:
        if name not in _POLICY_FACTORIES:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown policy '{name}'. Available: "
                f"{', '.join(sorted(_POLICY_FACTORIES))}",
            )
        policy_cls = _POLICY_FACTORIES[name]
        scheduler = Scheduler(
            policy=policy_cls(),
            resources=[_rebuild_resource(resource) for resource in resources],
            depot_distances_km=depot_distances,
        )
        for task in tasks:
            scheduler.add_task(_rebuild_task(task))
        try:
            result = scheduler.schedule()
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        results[name] = RecoveryPolicyResultResponse(
            makespan_hours=result.makespan_hours,
            total_downtime_hours=result.total_downtime_hours,
            resource_utilization=result.resource_utilization,
            all_tasks_completed=result.all_tasks_completed,
            tasks_completed=result.policy_result.tasks_completed,
            tasks_pending=result.policy_result.tasks_pending,
        )

    return RecoveryCompareResponse(policies=results)
