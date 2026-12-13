"""SQLAlchemy models for durable persistence.

Models mirror the canonical domain model (run, scenario, asset, adapter) and
the run manifest. All tables are versioned; schema changes require a new
Alembic migration.

Run inputs are immutable and results are append-only, mirroring the run-manifest
design (simulation/run_manifest.py).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SimulationRun(Base):
    """Persistent record of one simulation run.

    Mirrors :class:`inframesh.simulation.run_manifest.RunManifest` so that
    run metadata and the manifest hash survive an API restart.
    """

    __tablename__ = "simulation_runs"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    scenario_id: Mapped[str] = mapped_column(String, nullable=False)
    scenario_version: Mapped[str] = mapped_column(String, nullable=False)
    scenario_hash: Mapped[str] = mapped_column(String, nullable=False)
    dataset_ids: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    dataset_hashes: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    model_schema_version: Mapped[str] = mapped_column(String, nullable=False)
    adapter_versions: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    solver_versions: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    coordinator_version: Mapped[str] = mapped_column(String, nullable=False)
    configuration_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    seed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    simulation_start_time: Mapped[float] = mapped_column(Float, nullable=False)
    simulation_end_time: Mapped[float] = mapped_column(Float, nullable=False)
    macro_step_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    artefact_manifest: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    status: Mapped[str] = mapped_column(String, nullable=False)
    error_class: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    dependency_evaluations: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    failed_ports: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    ports_reduced_availability: Mapped[Optional[dict[str, float]]] = mapped_column(
        JSON, nullable=True
    )
    coupling_evaluations: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    coupling_definitions: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(
        JSON, nullable=True
    )
    service_history: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(
        JSON, nullable=True
    )
    unconsumed_coupling_conditions: Mapped[
        Optional[list[dict[str, Any]]]
    ] = mapped_column(JSON, nullable=True)
    condition_application_results: Mapped[
        Optional[list[dict[str, Any]]]
    ] = mapped_column(JSON, nullable=True)
    condition_summary: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    manifest_schema_version: Mapped[str] = mapped_column(String, nullable=False)
    manifest_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )


class Scenario(Base):
    """Persistent record of one scenario definition."""

    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    scenario_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    version: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(String, nullable=False)
    events: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    horizon_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    macro_step_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    seed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    provenance: Mapped[str] = mapped_column(String, nullable=False)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )


class Asset(Base):
    """Persistent record of one infrastructure asset."""

    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    asset_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    domain: Mapped[str] = mapped_column(String, nullable=False)
    asset_type: Mapped[str] = mapped_column(String, nullable=False)
    label: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    provenance: Mapped[str] = mapped_column(String, nullable=False)
    source_dataset: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    source_native_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    properties: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )


class AdapterRegistry(Base):
    """Persistent record of one registered domain adapter."""

    __tablename__ = "adapters"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    solver_name: Mapped[str] = mapped_column(String, nullable=False)
    domain: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    port_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )


class ExperimentRun(Base):
    """Canonical persistent evidence for one experiment run (P11-R1).

    Mirrors :class:`inframesh.experiments.run_record.ExperimentRunRecord`.
    Identity fields live alongside execution, reproducibility, result and
    provenance metadata so a run remains inspectable across process restarts.
    Large solver output stays on disk; this table stores hashes and
    references only.
    """

    __tablename__ = "experiment_runs"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    record_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    run_id: Mapped[str] = mapped_column(
        String, unique=True, index=True, nullable=False
    )
    campaign_id: Mapped[Optional[str]] = mapped_column(
        String, index=True, nullable=True
    )

    # Identity
    benchmark_id: Mapped[str] = mapped_column(String, nullable=False)
    benchmark_version: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    scenario_id: Mapped[str] = mapped_column(String, nullable=False)
    scenario_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    policy_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    metric_version: Mapped[str] = mapped_column(String, nullable=False)

    # Controls
    config_hash: Mapped[str] = mapped_column(String, nullable=False)
    code_revision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    working_tree_dirty: Mapped[Optional[bool]] = mapped_column(
        Boolean, nullable=True
    )
    random_seed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    horizon_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    macro_step_seconds: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )
    dependency_config_hash: Mapped[Optional[str]] = mapped_column(
        String, nullable=True
    )

    # Inputs / reproducibility
    resource_constraints_hash: Mapped[Optional[str]] = mapped_column(
        String, nullable=True
    )
    input_dataset_hashes: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False
    )
    solver_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    package_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # Execution
    execution_status: Mapped[str] = mapped_column(
        String, index=True, nullable=False
    )
    started_at_utc: Mapped[str] = mapped_column(String, nullable=False)
    completed_at_utc: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    failure_category: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    # Outputs
    metric_results: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    service_curve_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    artifact_hashes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    manifest_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    # Provenance
    rerun_command: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    entry_point: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    provenance_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    model_schema_version: Mapped[str] = mapped_column(String, nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # Evidence/state bookkeeping
    field_states: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    retry_of_run_id: Mapped[Optional[str]] = mapped_column(
        String, index=True, nullable=True
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now, onupdate=_utc_now
    )


class ExperimentRunTransition(Base):
    """Append-only lifecycle transition for an experiment run."""

    __tablename__ = "experiment_run_transitions"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    to_status: Mapped[str] = mapped_column(String, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    occurred_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )


class ArtifactManifest(Base):
    """Canonical, persistent record for one experiment artifact.

    Mirrors the artifact integrity contract defined in
    docs/research/phase11/P11_R3_ARTIFACT_INTEGRITY_CONTRACT.md.

    Every artifact is associated with exactly one canonical experiment run
    (via ``run_id``) and has a stable, globally unique ``artifact_id``.
    Artifact content is content-addressed by SHA-256; identical bytes may
    share a hash but must have distinct artifact identities.

    The ``(run_id, logical_name)`` uniqueness constraint prevents silent
    overwrite: registering the same logical name twice for the same run is
    rejected. A changed artifact receives a new ``artifact_id`` (new
    logical name or new run).

    Large artifact content stays on disk; this table stores metadata and
    content hashes only.
    """

    __tablename__ = "artifact_manifest"

    artifact_id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("experiment_runs.run_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_id: Mapped[Optional[str]] = mapped_column(
        String, index=True, nullable=True
    )

    # Artifact identity
    artifact_type: Mapped[str] = mapped_column(String, nullable=False)
    logical_name: Mapped[str] = mapped_column(String, nullable=False)
    storage_path: Mapped[str] = mapped_column(String, nullable=False)
    media_type: Mapped[str] = mapped_column(String, nullable=False)

    # Integrity metadata
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String, nullable=False)
    hash_algorithm: Mapped[str] = mapped_column(
        String, nullable=False, default="sha256"
    )

    # Timing
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now
    )

    # Integrity verification status
    integrity_status: Mapped[str] = mapped_column(
        String, nullable=False, default="verified"
    )

    # Provenance (copied from originating run, never inferred)
    config_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    code_revision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    random_seed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    metric_version: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    source_pathway: Mapped[str] = mapped_column(String, nullable=False)

    # Uniqueness constraint prevents silent overwrite of (run_id, logical_name)
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "logical_name",
            name="uq_artifact_manifest_run_logical_name",
        ),
    )
