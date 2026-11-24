"""Condition-application observability routes.

Expose structured condition-application results associated with
simulation runs so a user can tell whether cross-domain operating
conditions were merely received, were applied to simulator state,
were configuration-verified, were solver-verified against genuine
time-indexed solver output, and had a physical effect assessed.

No raw WNTR or solver-internal objects are exposed: only the
standardized verification results produced by the adapters and
aggregated by the coordinator.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from inframesh.api.schemas import (
    ConditionDetailResponse,
    ConditionEntryResponse,
    ConditionListResponse,
    ConditionSummaryResponse,
    FiniteFloat,
)
from inframesh.api.routes.simulations import _runs
from inframesh.persistence.database import SessionLocal
from inframesh.persistence.repository import get_run

router = APIRouter()


def _condition_entry(result: dict[str, Any]) -> ConditionEntryResponse:
    """Serialize one condition result for an API response.

    Only JSON-compatible primitives are included: booleans, numbers,
    strings and nested dicts/lists of primitives.
    """
    return ConditionEntryResponse.model_validate({
        "condition_key": result.get("condition_key"),
        "source_asset_id": result.get("source_asset_id"),
        "target_asset_id": result.get("target_asset_id"),
        "condition_type": result.get("condition_type"),
        "expected_state": result.get("expected_state"),
        "configuration_state": result.get("configuration_state"),
        "solver_state": result.get("solver_state"),
        "actual_state": result.get("actual_state"),
        "lifecycle_state": result.get("lifecycle_state"),
        "verification_level": result.get("verification_level"),
        "failure_reason": result.get("failure_reason"),
        "solver_executed": result.get("solver_executed"),
        "solver_error_code": result.get("solver_error_code"),
        "effect_verified": result.get("effect_verified"),
        "effect_measure": result.get("effect_measure"),
        "simulation_time": result.get("simulation_time"),
        "timestep": result.get("timestep"),
        "adapter": result.get("adapter"),
    })


def _build_summary(
    results: list[dict[str, Any]],
    unconsumed_count: int = 0,
) -> ConditionSummaryResponse:
    """Compute summary statistics over condition results."""
    lifecycle_counts: dict[str, int] = {}
    for result in results:
        state = result.get("lifecycle_state") or "received"
        lifecycle_counts[state] = lifecycle_counts.get(state, 0) + 1
    levels = [
        result["verification_level"]
        for result in results
        if isinstance(result.get("verification_level"), (int, float))
        and not isinstance(result["verification_level"], bool)
    ]
    solver_verified = sum(1 for level in levels if level >= 4)
    configuration_verified = sum(1 for level in levels if level >= 3)
    effect_assessed = sum(
        1 for result in results if result.get("effect_verified")
    )
    return ConditionSummaryResponse.model_validate({
        "total": len(results),
        "received": len(results),
        "applied": lifecycle_counts.get("applied", 0),
        "configuration_verified": configuration_verified,
        "solver_verified": solver_verified,
        "effect_assessed": effect_assessed,
        "rejected": lifecycle_counts.get("rejected", 0),
        "unresolved": lifecycle_counts.get("unresolved", 0),
        "verification_failed": lifecycle_counts.get("verification_failed", 0),
        "solver_failed": lifecycle_counts.get("solver_failed", 0),
        "result_unavailable": lifecycle_counts.get("result_unavailable", 0),
        "not_consumed": unconsumed_count,
    })


@router.get("/{run_id}/conditions", response_model=ConditionListResponse)
async def list_conditions(
    run_id: str,
    condition_key: str | None = Query(
        None, description="Filter by condition key"
    ),
    target_asset: str | None = Query(
        None, description="Filter by target asset id"
    ),
    source_asset: str | None = Query(
        None, description="Filter by source asset id"
    ),
    adapter: str | None = Query(None, description="Filter by adapter name"),
    lifecycle_state: str | None = Query(
        None, description="Filter by lifecycle state"
    ),
    verification_level: int | None = Query(
        None, ge=0, le=5, description="Filter by verification level"
    ),
    min_simulation_time: FiniteFloat | None = Query(
        None, ge=0.0, description="Minimum simulation time (seconds)"
    ),
    max_simulation_time: FiniteFloat | None = Query(
        None, ge=0.0, description="Maximum simulation time (seconds)"
    ),
    limit: int = Query(50, ge=1, le=1000, description="Page size"),
    offset: int = Query(0, ge=0, description="Page offset"),
) -> ConditionListResponse:
    """List condition-application results for a run.

    Supports filtering by condition key, asset, adapter, lifecycle state,
    verification level and simulation time, with pagination. The summary
    is computed over all matching results; only the conditions list is
    paginated.
    """
    if run_id in _runs:
        run = _runs[run_id]
        manifest = run.get("manifest")
        results = list(
            getattr(manifest, "condition_application_results", [])
            if manifest is not None
            else []
        )
        manifest_records = getattr(manifest, "unconsumed_coupling_conditions", None) or []
        unconsumed_count = len(
            run.get("unconsumed_coupling_conditions", []) or manifest_records
        )
    else:
        db = SessionLocal()
        try:
            run = get_run(db, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
            results = list(run.condition_application_results or [])
            unconsumed_count = len(run.unconsumed_coupling_conditions or [])
        finally:
            db.close()

    if condition_key is not None:
        results = [
            r for r in results if r.get("condition_key") == condition_key
        ]
    if target_asset is not None:
        results = [
            r for r in results if r.get("target_asset_id") == target_asset
        ]
    if source_asset is not None:
        results = [
            r for r in results if r.get("source_asset_id") == source_asset
        ]
    if adapter is not None:
        results = [r for r in results if r.get("adapter") == adapter]
    if lifecycle_state is not None:
        results = [
            r for r in results if r.get("lifecycle_state") == lifecycle_state
        ]
    if verification_level is not None:
        results = [
            r
            for r in results
            if r.get("verification_level") == verification_level
        ]
    if min_simulation_time is not None:
        results = [
            r
            for r in results
            if (r.get("simulation_time") or 0.0) >= min_simulation_time
        ]
    if max_simulation_time is not None:
        results = [
            r
            for r in results
            if (r.get("simulation_time") or 0.0) <= max_simulation_time
        ]

    total = len(results)
    page = results[offset : offset + limit]

    return ConditionListResponse(
        run_id=run_id,
        summary=_build_summary(results, unconsumed_count),
        conditions=[_condition_entry(r) for r in page],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{run_id}/conditions/{condition_key}", response_model=ConditionDetailResponse
)
async def get_condition(run_id: str, condition_key: str) -> ConditionDetailResponse:
    """Retrieve all condition-application entries for one condition key.

    A condition may be applied across several macro steps, so this returns
    every entry for the key, ordered by simulation time, showing how the
    verification outcome evolved (for example across outage and repair).
    """
    if run_id in _runs:
        run = _runs[run_id]
        manifest = run.get("manifest")
        results = list(
            getattr(manifest, "condition_application_results", [])
            if manifest is not None
            else []
        )
    else:
        db = SessionLocal()
        try:
            run = get_run(db, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
            results = list(run.condition_application_results or [])
        finally:
            db.close()
    entries = [
        r for r in results if r.get("condition_key") == condition_key
    ]
    if not entries:
        raise HTTPException(
            status_code=404,
            detail=f"No condition results for key '{condition_key}' in run '{run_id}'",
        )
    entries.sort(key=lambda r: (r.get("simulation_time") or 0.0, r.get("timestep") or 0))
    return ConditionDetailResponse(
        run_id=run_id,
        condition_key=condition_key,
        summary=_build_summary(entries),
        entries=[_condition_entry(r) for r in entries],
    )
