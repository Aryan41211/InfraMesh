"""Recovery scheduling routes.

Endpoints for running repair-task scheduling with configurable recovery
policies and for comparing multiple policies under identical resources.
Request and response bodies are described by shared Pydantic schemas so the
OpenAPI contract matches runtime validation.

Every recovery scheduling and policy-comparison execution creates a
canonical :class:`~inframesh.experiments.run_record.ExperimentRunRecord`
via the shared experiment execution service, so recovery runs are durable
and traceable across process restarts.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
import uuid
import hashlib
import json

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
from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_CREATED,
    build_identity,
)
from inframesh.experiments.reproducibility import (
    build_provenance,
    current_git_sha,
)
from inframesh.experiments.run_service import (
    build_run_record,
    complete_run,
    fail_run,
    register_run,
    start_run,
)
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


def _config_hash(
    policy_name: str,
    tasks: list[RepairTask],
    resources: list[RepairResource],
    depot_distances: dict[str, dict[str, float]],
) -> str:
    """Return a deterministic SHA-256 of the recovery configuration."""
    payload = {
        "policy": policy_name,
        "tasks": [t.to_dict() for t in tasks],
        "resources": [r.to_dict() for r in resources],
        "depot_distances": depot_distances,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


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
    """Schedule repair tasks using a single recovery policy.

    Creates a canonical experiment run record for the scheduling execution
    so the run is durable and traceable across process restarts.
    """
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

    depot_distances = {
        depot: dict(distances)
        for depot, distances in payload.depot_distances_km.items()
    }
    config_hash = _config_hash(policy_name, tasks, resources, depot_distances)
    code_revision = current_git_sha()
    started_at_utc = datetime.now(timezone.utc).isoformat()
    run_id = f"run:recovery:schedule:{uuid.uuid4()}"

    provenance = build_provenance(
        config={
            "policy": policy_name,
            "config_hash": config_hash,
        },
        inputs={
            "tasks": [t.to_dict() for t in tasks],
            "resources": [r.to_dict() for r in resources],
            "depot_distances": depot_distances,
        },
        environment=None,
        rerun_command=None,
        entry_point="inframesh.api.routes.recovery:schedule_recovery",
        identity=build_identity(
            benchmark_id="api:recovery",
            scenario_id=f"recovery:{policy_name}",
            policy_id=policy_name,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=None,
            simulation_horizon_seconds=48 * 3600,
            started_at_utc=started_at_utc,
            execution_status=STATUS_CREATED,
        ),
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id="api:recovery",
        scenario_id=f"recovery:{policy_name}",
        config_hash=config_hash,
        random_seed=None,
        horizon_seconds=48 * 3600,
        macro_step_seconds=None,
        scenario_hash=None,
        policy_id=policy_name,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        entry_point="inframesh.api.routes.recovery:schedule_recovery",
        started_at_utc=started_at_utc,
    )

    # Persist the created record and advance to running before execution.
    register_run(record)
    start_run(run_id)

    policy_cls = _POLICY_FACTORIES[policy_name]
    scheduler = Scheduler(
        policy=policy_cls(),
        resources=resources,
        depot_distances_km=depot_distances,
    )
    for task in tasks:
        scheduler.add_task(task)

    completed_at_utc: Optional[str] = None
    try:
        result = scheduler.schedule()
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except RuntimeError as exc:
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category="SchedulerError",
            error_message=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    complete_run(
        run_id,
        completed_at_utc=completed_at_utc,
        metric_results={
            "makespan_hours": result.makespan_hours,
            "total_downtime_hours": result.total_downtime_hours,
        },
        artifact_hashes={},
    )

    return RecoveryScheduleResponse(
        run_id=run_id,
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
    """Run identical tasks with multiple recovery policies and compare them.

    Each policy execution receives its own canonical experiment run record.
    All runs share a campaign_id that preserves the comparison-group
    relationship.
    """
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

    # Comparison-group identity shared by all policy runs in this comparison.
    config_hash = _config_hash("comparison", tasks, resources, depot_distances)
    campaign_id = f"campaign:recovery:{config_hash[:16]}"
    code_revision = current_git_sha()
    started_at_utc = datetime.now(timezone.utc).isoformat()

    results: dict[str, RecoveryPolicyResultResponse] = {}
    for name in payload.policies:
        if name not in _POLICY_FACTORIES:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown policy '{name}'. Available: "
                f"{', '.join(sorted(_POLICY_FACTORIES))}",
            )

        run_id = f"run:recovery:compare:{name}:{uuid.uuid4()}"
        policy_cls = _POLICY_FACTORIES[name]

        provenance = build_provenance(
            config={
                "policy": name,
                "config_hash": config_hash,
                "campaign_id": campaign_id,
            },
            inputs={
                "tasks": [t.to_dict() for t in tasks],
                "resources": [r.to_dict() for r in resources],
                "depot_distances": depot_distances,
            },
            environment=None,
            rerun_command=None,
            entry_point="inframesh.api.routes.recovery:compare_policies",
            identity=build_identity(
                benchmark_id="api:recovery",
                scenario_id=f"recovery:compare:{name}",
                policy_id=name,
                config_hash=config_hash,
                code_revision=code_revision,
                random_seed=None,
                simulation_horizon_seconds=48 * 3600,
                started_at_utc=started_at_utc,
                execution_status=STATUS_CREATED,
            ),
        )

        record = build_run_record(
            run_id=run_id,
            benchmark_id="api:recovery",
            scenario_id=f"recovery:compare:{name}",
            config_hash=config_hash,
            random_seed=None,
            horizon_seconds=48 * 3600,
            macro_step_seconds=None,
            scenario_hash=None,
            policy_id=name,
            code_revision=code_revision,
            working_tree_dirty=None,
            provenance=provenance,
            entry_point="inframesh.api.routes.recovery:compare_policies",
            started_at_utc=started_at_utc,
        )

        # Persist the created record and advance to running before execution.
        register_run(record)
        start_run(run_id)

        scheduler = Scheduler(
            policy=policy_cls(),
            resources=[_rebuild_resource(resource) for resource in resources],
            depot_distances_km=depot_distances,
        )
        for task in tasks:
            scheduler.add_task(_rebuild_task(task))

        completed_at_utc: Optional[str] = None
        try:
            result = scheduler.schedule()
            completed_at_utc = datetime.now(timezone.utc).isoformat()
        except RuntimeError as exc:
            completed_at_utc = datetime.now(timezone.utc).isoformat()
            fail_run(
                run_id,
                completed_at_utc=completed_at_utc,
                failure_category="SchedulerError",
                error_message=str(exc),
            )
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={
                "makespan_hours": result.makespan_hours,
                "total_downtime_hours": result.total_downtime_hours,
            },
            artifact_hashes={},
        )

        results[name] = RecoveryPolicyResultResponse(
            run_id=run_id,
            makespan_hours=result.makespan_hours,
            total_downtime_hours=result.total_downtime_hours,
            resource_utilization=result.resource_utilization,
            all_tasks_completed=result.all_tasks_completed,
            tasks_completed=result.policy_result.tasks_completed,
            tasks_pending=result.policy_result.tasks_pending,
        )

    return RecoveryCompareResponse(policies=results)
