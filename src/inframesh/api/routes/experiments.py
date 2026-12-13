"""Canonical experiment run evidence routes (P11-R1).

Read-only endpoints over the durable ``experiment_runs`` table. Runs are
created and updated by the simulation execution path (see
:mod:`inframesh.api.routes.simulations`); these endpoints expose the canonical
record, its lifecycle audit trail, and a bounded paginated listing.

No ORM objects are returned: every response is a typed Pydantic model built
from :meth:`ExperimentRunRecord.to_dict`.
"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query

from inframesh.api.schemas import (
    ExperimentLifecycleEntryResponse,
    ExperimentLifecycleResponse,
    ExperimentRunListResponse,
    ExperimentRunResponse,
    ExperimentRunSummaryResponse,
)
from inframesh.experiments.run_service import (
    get_run_lifecycle,
    get_run_record,
    list_run_records,
)

router = APIRouter()

ExperimentStatus = Literal["created", "running", "completed", "failed"]

# Hard upper bound so a client cannot request an unbounded page.
MAX_PAGE_SIZE = 500


@router.get("/", response_model=ExperimentRunListResponse)
async def list_experiment_runs(
    limit: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    status: ExperimentStatus | None = Query(default=None),
    campaign_id: Optional[str] = Query(default=None),
) -> ExperimentRunListResponse:
    """List canonical experiment runs newest-first with bounded pagination."""
    records, total = list_run_records(
        limit=limit, offset=offset, status=status, campaign_id=campaign_id
    )
    return ExperimentRunListResponse(
        items=[
            ExperimentRunSummaryResponse(
                run_id=record.run_id,
                campaign_id=record.campaign_id,
                benchmark_id=record.benchmark_id,
                scenario_id=record.scenario_id,
                execution_status=record.execution_status,
                started_at_utc=record.started_at_utc,
                completed_at_utc=record.completed_at_utc,
                attempt=record.attempt,
                retry_of_run_id=record.retry_of_run_id,
            )
            for record in records
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{run_id}", response_model=ExperimentRunResponse)
async def get_experiment_run(run_id: str) -> ExperimentRunResponse:
    """Retrieve one canonical experiment run by its stable ``run_id``."""
    record = get_run_record(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment run not found")
    return ExperimentRunResponse(**record.to_dict())


@router.get("/{run_id}/lifecycle", response_model=ExperimentLifecycleResponse)
async def get_experiment_lifecycle(run_id: str) -> ExperimentLifecycleResponse:
    """Return the append-only lifecycle history of one run."""
    if get_run_record(run_id) is None:
        raise HTTPException(status_code=404, detail="Experiment run not found")
    transitions = get_run_lifecycle(run_id)
    return ExperimentLifecycleResponse(
        run_id=run_id,
        transitions=[
            ExperimentLifecycleEntryResponse(**transition)
            for transition in transitions
        ],
    )
