"""Canonical experiment run evidence routes (P11-R1).

Read-only endpoints over the durable ``experiment_runs`` table. Runs are
created and updated by the simulation execution path (see
:mod:`inframesh.api.routes.simulations`); these endpoints expose the canonical
record, its lifecycle audit trail, and a bounded paginated listing.

No ORM objects are returned: every response is a typed Pydantic model built
from :meth:`ExperimentRunRecord.to_dict`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from inframesh.api.schemas import (
    ArtifactListResponse,
    ArtifactResponse,
    ArtifactSummaryResponse,
    ArtifactVerifyResponse,
    ExperimentLifecycleEntryResponse,
    ExperimentLifecycleResponse,
    ExperimentRunListResponse,
    ExperimentRunResponse,
    ExperimentRunSummaryResponse,
)
from inframesh.artifacts.repository import (
    count_artifacts_by_run,
    get_artifact,
    list_artifacts_by_run,
)
from inframesh.artifacts.service import (
    verify_artifact,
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


@router.get("/{run_id}/artifacts", response_model=ArtifactListResponse)
async def list_experiment_run_artifacts(
    run_id: str,
    limit: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> ArtifactListResponse:
    """List canonical experiment run artefacts for one run."""
    if get_run_record(run_id) is None:
        raise HTTPException(status_code=404, detail="Experiment run not found")
    artifacts = list_artifacts_by_run(run_id)
    total = count_artifacts_by_run(run_id)
    return ArtifactListResponse(
        items=[
            ArtifactSummaryResponse(
                artifact_id=a.artifact_id,
                run_id=a.run_id,
                campaign_id=a.campaign_id,
                artifact_type=a.artifact_type,
                logical_name=a.logical_name,
                storage_path=a.storage_path,
                media_type=a.media_type,
                size_bytes=a.size_bytes,
                sha256_hash=a.sha256_hash,
                hash_algorithm=a.hash_algorithm,
                integrity_status=a.integrity_status,
                source_pathway=a.source_pathway,
            )
            for a in artifacts[offset : offset + limit]
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/artifacts/{artifact_id}", response_model=ArtifactResponse)
async def get_artifact_record(artifact_id: str) -> ArtifactResponse:
    """Retrieve one canonical experiment artefact by its stable ``artifact_id``."""
    artifact = get_artifact(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return ArtifactResponse(
        artifact_id=artifact.artifact_id,
        run_id=artifact.run_id,
        campaign_id=artifact.campaign_id,
        artifact_type=artifact.artifact_type,
        logical_name=artifact.logical_name,
        storage_path=artifact.storage_path,
        media_type=artifact.media_type,
        size_bytes=artifact.size_bytes,
        sha256_hash=artifact.sha256_hash,
        hash_algorithm=artifact.hash_algorithm,
        created_at_utc=artifact.created_at_utc.isoformat(),
        integrity_status=artifact.integrity_status,
        config_hash=artifact.config_hash,
        code_revision=artifact.code_revision,
        random_seed=artifact.random_seed,
        metric_version=artifact.metric_version,
        source_pathway=artifact.source_pathway,
    )


@router.get("/artifacts/{artifact_id}/content")
async def get_artifact_content(artifact_id: str) -> StreamingResponse:
    """Download one canonical experiment artefact file."""
    artifact = get_artifact(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    path = Path(artifact.storage_path)
    if not path.is_file():
        raise HTTPException(
            status_code=404, detail="Artefact file not found on disk"
        )
    return StreamingResponse(
        path.open("rb"),
        media_type=artifact.media_type,
        headers={"Content-Disposition": f'attachment; filename="{artifact.logical_name}"'},
    )


@router.get("/artifacts/{artifact_id}/verify", response_model=ArtifactVerifyResponse)
async def verify_artefact(artifact_id: str) -> ArtifactVerifyResponse:
    """Verify one artefact's integrity against its recorded hash."""
    result = verify_artifact(artifact_id)
    return ArtifactVerifyResponse(
        artifact_id=result.artifact_id,
        run_id=result.run_id,
        logical_name=result.logical_name,
        storage_path=result.storage_path,
        registered_hash=result.registered_hash,
        computed_hash=result.computed_hash,
        registered_size=result.registered_size,
        computed_size=result.computed_size,
        integrity_status=result.integrity_status,
        hash_match=result.hash_match,
        size_match=result.size_match,
        file_exists=result.file_exists,
        error=result.error,
    )
