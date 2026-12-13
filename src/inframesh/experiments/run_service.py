"""Application service for the canonical experiment run record (P11-R1).

This is the single write path for run evidence. It owns the transaction
boundaries (via :func:`inframesh.persistence.database.session_scope`), so
callers such as the API never hold a transaction open during simulation
execution. Each lifecycle step is a short, independent unit of work.

Lifecycle transitions are validated by
:meth:`inframesh.experiments.run_record.ExperimentRunRecord.with_status`; the
repository additionally refuses to mutate identity/control columns.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from inframesh.persistence.database import session_scope
from inframesh.persistence.repository import (
    append_experiment_run_transition,
    count_experiment_runs,
    create_experiment_run,
    get_experiment_run,
    list_experiment_run_transitions,
    list_experiment_runs,
    update_experiment_run,
)

from .identity import (
    METRIC_VERSION,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_FAILED,
    STATUS_RUNNING,
    ExperimentIdentity,
)
from .run_record import RECORD_SCHEMA_VERSION, ExperimentRunRecord


def build_run_record(
    *,
    run_id: str,
    benchmark_id: str,
    scenario_id: str,
    config_hash: str,
    random_seed: Optional[int],
    horizon_seconds: int,
    macro_step_seconds: Optional[int] = None,
    scenario_hash: Optional[str] = None,
    policy_id: Optional[str] = None,
    code_revision: Optional[str] = None,
    working_tree_dirty: Optional[bool] = None,
    solver_versions: Optional[dict[str, str]] = None,
    package_versions: Optional[dict[str, str]] = None,
    provenance: Optional[dict[str, Any]] = None,
    rerun_command: Optional[str] = None,
    entry_point: Optional[str] = None,
    started_at_utc: Optional[str] = None,
    campaign_id: Optional[str] = None,
) -> ExperimentRunRecord:
    """Build a validated ``created`` record from caller-supplied identity.

    This helper performs no Git probing or I/O: expensive provenance is
    gathered by the caller and passed in. That keeps the API fast and the
    builder deterministic in tests.
    """
    identity = ExperimentIdentity(
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        policy_id=policy_id,
        config_hash=config_hash,
        code_revision=code_revision,
        random_seed=random_seed,
        simulation_horizon_seconds=horizon_seconds,
        metric_version=METRIC_VERSION,
        started_at_utc=started_at_utc or datetime.now(timezone.utc).isoformat(),
        completed_at_utc=None,
        execution_status=STATUS_CREATED,
        artifact_hashes={},
    )
    return ExperimentRunRecord(
        identity=identity,
        run_id=run_id,
        record_schema_version=RECORD_SCHEMA_VERSION,
        campaign_id=campaign_id,
        scenario_hash=scenario_hash,
        macro_step_seconds=macro_step_seconds,
        working_tree_dirty=working_tree_dirty,
        solver_versions=dict(solver_versions or {}),
        package_versions=dict(package_versions or {}),
        provenance=dict(provenance or {}),
        rerun_command=rerun_command,
        entry_point=entry_point,
    )


def register_run(record: ExperimentRunRecord) -> ExperimentRunRecord:
    """Persist a new ``created`` run record and its first transition.

    Raises:
        ValueError: if ``record`` is not in the ``created`` state.
    """
    if record.execution_status != STATUS_CREATED:
        raise ValueError(
            "register_run requires a record with execution_status='created'"
        )
    with session_scope() as db:
        create_experiment_run(db, record.to_persistence_dict())
        append_experiment_run_transition(
            db,
            run_id=record.run_id,
            from_status=None,
            to_status=STATUS_CREATED,
            reason="run_registered",
        )
    return record


def start_run(run_id: str) -> ExperimentRunRecord:
    """Transition a ``created`` run to ``running`` before execution starts."""
    return _transition(run_id, STATUS_RUNNING, reason="execution_started")


def complete_run(
    run_id: str,
    *,
    completed_at_utc: str,
    manifest_hash: Optional[str] = None,
    artifact_hashes: Optional[dict[str, str]] = None,
    metric_results: Optional[dict[str, Any]] = None,
    service_curve_refs: Optional[list[str]] = None,
) -> ExperimentRunRecord:
    """Mark a running run ``completed`` and persist its result references."""
    return _transition(
        run_id,
        STATUS_COMPLETED,
        completed_at_utc=completed_at_utc,
        manifest_hash=manifest_hash,
        artifact_hashes=artifact_hashes,
        metric_results=metric_results,
        service_curve_refs=service_curve_refs,
        reason="execution_completed",
    )


def fail_run(
    run_id: str,
    *,
    completed_at_utc: str,
    failure_category: str,
    error_message: Optional[str] = None,
    manifest_hash: Optional[str] = None,
    artifact_hashes: Optional[dict[str, str]] = None,
    metric_results: Optional[dict[str, Any]] = None,
    service_curve_refs: Optional[list[str]] = None,
) -> ExperimentRunRecord:
    """Mark a run ``failed`` while preserving observed evidence.

    Failed records remain inspectable: the caller can supply whatever manifest
    hash, artifact hashes and metric results were observed before failure.
    """
    if not failure_category and not error_message:
        raise ValueError("fail_run requires a failure category or error message")
    return _transition(
        run_id,
        STATUS_FAILED,
        completed_at_utc=completed_at_utc,
        failure_category=failure_category,
        error_message=error_message,
        manifest_hash=manifest_hash,
        artifact_hashes=artifact_hashes,
        metric_results=metric_results,
        service_curve_refs=service_curve_refs,
        reason="execution_failed",
    )


def _transition(
    run_id: str,
    target_status: str,
    *,
    completed_at_utc: Optional[str] = None,
    failure_category: Optional[str] = None,
    error_message: Optional[str] = None,
    metric_results: Optional[dict[str, Any]] = None,
    artifact_hashes: Optional[dict[str, str]] = None,
    manifest_hash: Optional[str] = None,
    service_curve_refs: Optional[list[str]] = None,
    reason: Optional[str] = None,
) -> ExperimentRunRecord:
    """Load, validate and persist one lifecycle transition."""
    with session_scope() as db:
        row = get_experiment_run(db, run_id)
        if row is None:
            raise KeyError(f"Experiment run {run_id!r} not found")
        current = ExperimentRunRecord.from_persistence_row(row)
        updated = current.with_status(
            target_status,
            completed_at_utc=completed_at_utc,
            failure_category=failure_category,
            error_message=error_message,
            metric_results=metric_results,
            artifact_hashes=artifact_hashes,
            manifest_hash=manifest_hash,
            service_curve_refs=service_curve_refs,
        )
        update_experiment_run(
            db,
            run_id,
            {
                "execution_status": updated.execution_status,
                "completed_at_utc": updated.completed_at_utc,
                "failure_category": updated.failure_category,
                "error_message": updated.error_message,
                "metric_results": updated.metric_results,
                "service_curve_refs": updated.service_curve_refs,
                "artifact_hashes": updated.artifact_hashes,
                "manifest_hash": updated.manifest_hash,
                "field_states": updated.field_states,
            },
        )
        append_experiment_run_transition(
            db,
            run_id=run_id,
            from_status=current.execution_status,
            to_status=target_status,
            reason=reason,
        )
    return updated


def get_run_record(run_id: str) -> Optional[ExperimentRunRecord]:
    """Return a run record, or ``None`` when it does not exist."""
    with session_scope(commit=False) as db:
        row = get_experiment_run(db, run_id)
        if row is None:
            return None
        return ExperimentRunRecord.from_persistence_row(row)


def list_run_records(
    *,
    limit: int = 50,
    offset: int = 0,
    status: Optional[str] = None,
    campaign_id: Optional[str] = None,
) -> tuple[list[ExperimentRunRecord], int]:
    """Return one bounded page of run records plus the total count."""
    with session_scope(commit=False) as db:
        rows = list_experiment_runs(
            db,
            limit=limit,
            offset=offset,
            status=status,
            campaign_id=campaign_id,
        )
        records = [ExperimentRunRecord.from_persistence_row(row) for row in rows]
        total = count_experiment_runs(db, status=status, campaign_id=campaign_id)
    return records, total


def get_run_lifecycle(run_id: str) -> list[dict[str, Any]]:
    """Return the append-only lifecycle history for a run."""
    with session_scope(commit=False) as db:
        transitions = list_experiment_run_transitions(db, run_id)
        return [
            {
                "from_status": item.from_status,
                "to_status": item.to_status,
                "reason": item.reason,
                "occurred_at_utc": item.occurred_at_utc.isoformat(),
            }
            for item in transitions
        ]
