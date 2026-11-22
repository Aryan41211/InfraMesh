"""Recovery scheduling routes.

Endpoints for running repair-task scheduling with configurable recovery
policies and for comparing multiple policies under identical resources.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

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


def _parse_skill(skill_data: dict[str, Any]) -> Skill:
    return Skill(
        name=skill_data["name"],
        proficiency=float(skill_data.get("proficiency", 1.0)),
    )


def _parse_resource(r: dict[str, Any]) -> RepairResource:
    return RepairResource(
        resource_id=r["resource_id"],
        skill=_parse_skill(r["skill"]),
        quantity=int(r.get("quantity", 1)),
        depot_id=r.get("depot_id"),
        available_from_hours=float(r.get("available_from_hours", 0.0)),
    )


def _parse_task(t: dict[str, Any]) -> RepairTask:
    return RepairTask(
        task_id=t["task_id"],
        asset_id=AssetId(t["asset_id"]),
        required_skill=t["required_skill"],
        duration_hours=float(t["duration_hours"]),
        precedence_tasks=list(t.get("precedence_tasks", [])),
        asset_criticality=float(t.get("asset_criticality", 0.5)),
        failure_time_hours=float(t.get("failure_time_hours", 0.0)),
        disruption_id=t.get("disruption_id"),
        earliest_start_time_hours=t.get("earliest_start_time_hours"),
        required_units=int(t.get("required_units", 1)),
    )


@router.post("/schedule", response_model=dict[str, Any])
async def schedule_recovery(payload: dict[str, Any]) -> dict[str, Any]:
    """Schedule repair tasks using a single recovery policy.

    Expected JSON body::

        {
          "tasks": [
            {
              "task_id": "task:1",
              "asset_id": "asset:a1",
              "required_skill": "electrical",
              "duration_hours": 4.0,
              "precedence_tasks": [],
              "asset_criticality": 0.8,
              "failure_time_hours": 0.0
            }
          ],
          "resources": [
            {
              "resource_id": "resource:r1",
              "skill": {"name": "electrical", "proficiency": 1.0},
              "quantity": 1,
              "depot_id": "depot:d1"
            }
          ],
          "policy": "fifo",
          "depot_distances_km": {
            "depot:d1": {"asset:a1": 10.0}
          }
        }
    """
    policy_name = payload.get("policy", "fifo")
    if policy_name not in _POLICY_FACTORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown policy '{policy_name}'. Available: "
            f"{', '.join(sorted(_POLICY_FACTORIES))}",
        )

    try:
        tasks = [_parse_task(t) for t in payload.get("tasks", [])]
        resources = [_parse_resource(r) for r in payload.get("resources", [])]
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not tasks:
        raise HTTPException(status_code=400, detail="No tasks provided.")
    if not resources:
        raise HTTPException(status_code=400, detail="No resources provided.")

    depot_distances = payload.get("depot_distances_km", {})

    policy_cls = _POLICY_FACTORIES[policy_name]
    scheduler = Scheduler(
        policy=policy_cls(),
        resources=resources,
        depot_distances_km=depot_distances,
    )
    for task in tasks:
        scheduler.add_task(task)

    try:
        result = scheduler.schedule()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "policy_type": result.policy_type.value,
        "makespan_hours": result.makespan_hours,
        "total_downtime_hours": result.total_downtime_hours,
        "resource_utilization": result.resource_utilization,
        "all_tasks_completed": result.all_tasks_completed,
        "schedules": [
            {
                "task_id": s.task_id,
                "resource_id": s.resource_id,
                "start_time_hours": s.start_time_hours,
                "completion_time_hours": s.completion_time_hours,
            }
            for s in result.policy_result.schedules
        ],
        "tasks_completed": result.policy_result.tasks_completed,
        "tasks_pending": result.policy_result.tasks_pending,
    }


@router.post("/compare", response_model=dict[str, Any])
async def compare_policies(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the same tasks with multiple recovery policies and compare.

    Expected JSON body has the same structure as /schedule, with an
    optional ``policies`` list (defaults to all four policies).
    """
    policy_names = payload.get(
        "policies",
        ["fifo", "shortest_duration", "criticality_first", "dependency_aware"],
    )

    try:
        tasks = [_parse_task(t) for t in payload.get("tasks", [])]
        resources = [_parse_resource(r) for r in payload.get("resources", [])]
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not tasks:
        raise HTTPException(status_code=400, detail="No tasks provided.")
    if not resources:
        raise HTTPException(status_code=400, detail="No resources provided.")

    depot_distances = payload.get("depot_distances_km", {})

    results: dict[str, Any] = {}
    for name in policy_names:
        if name not in _POLICY_FACTORIES:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown policy '{name}'. Available: "
                f"{', '.join(sorted(_POLICY_FACTORIES))}",
            )
        policy_cls = _POLICY_FACTORIES[name]
        scheduler = Scheduler(
            policy=policy_cls(),
            resources=[
                RepairResource.from_dict(resource.to_dict())
                for resource in resources
            ],
            depot_distances_km=depot_distances,
        )
        for task in tasks:
            scheduler.add_task(RepairTask.from_dict(task.to_dict()))
        try:
            result = scheduler.schedule()
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        results[name] = {
            "makespan_hours": result.makespan_hours,
            "total_downtime_hours": result.total_downtime_hours,
            "resource_utilization": result.resource_utilization,
            "all_tasks_completed": result.all_tasks_completed,
            "tasks_completed": result.policy_result.tasks_completed,
            "tasks_pending": result.policy_result.tasks_pending,
        }

    return {"policies": results}
