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

from sqlalchemy import DateTime, Float, Integer, JSON, String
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
