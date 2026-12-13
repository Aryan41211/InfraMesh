"""Repository layer for durable persistence.

Provides CRUD operations for simulation runs, scenarios, assets and
adapter registrations. All operations use a SQLAlchemy session. Creators
flush their records but deliberately do **not** commit: the caller owns the
transaction boundary through ``database.session_scope``.

The repository is deliberately thin: it maps between the canonical
domain/manifest dictionaries and the SQLAlchemy models without adding
business logic. The API layer retains responsibility for validation,
error formatting and business rules.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import (
    AdapterRegistry,
    Asset,
    ExperimentRun,
    ExperimentRunTransition,
    Scenario,
    SimulationRun,
)


def get_session() -> Session:
    """Return a new SQLAlchemy session. Callers must close it."""
    return SessionLocal()


# ---------------------------------------------------------------------------
# Simulation runs
# ---------------------------------------------------------------------------

def create_run(db: Session, run_data: dict[str, Any]) -> SimulationRun:
    """Create and persist a new simulation run record."""
    run = SimulationRun(**run_data)
    db.add(run)
    db.flush()
    db.refresh(run)
    return run


def get_run(db: Session, run_id: str) -> Optional[SimulationRun]:
    """Retrieve a simulation run by ``run_id``."""
    return db.query(SimulationRun).filter(SimulationRun.run_id == run_id).first()


def list_runs(
    db: Session,
    *,
    limit: Optional[int] = None,
    offset: int = 0,
) -> list[SimulationRun]:
    """List simulation runs, most recent first.

    Args:
        db: active session.
        limit: maximum rows to return. ``None`` preserves the historical
            unbounded behaviour for internal callers; API callers pass a
            bounded value.
        offset: number of rows to skip.

    Raises:
        ValueError: if ``limit`` is not positive or ``offset`` is negative.
    """
    if limit is not None and limit < 1:
        raise ValueError("limit must be >= 1 when provided")
    if offset < 0:
        raise ValueError("offset must be >= 0")
    query = db.query(SimulationRun).order_by(SimulationRun.created_at_utc.desc())
    if offset:
        query = query.offset(offset)
    if limit is not None:
        query = query.limit(limit)
    return query.all()


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------

def create_scenario(db: Session, scenario_data: dict[str, Any]) -> Scenario:
    """Create and persist a new scenario record."""
    scenario = Scenario(**scenario_data)
    db.add(scenario)
    db.flush()
    db.refresh(scenario)
    return scenario


def get_scenario(db: Session, scenario_id: str) -> Optional[Scenario]:
    """Retrieve a scenario by ``scenario_id``."""
    return db.query(Scenario).filter(Scenario.scenario_id == scenario_id).first()


def list_scenarios(db: Session) -> list[Scenario]:
    """List all scenarios."""
    return db.query(Scenario).all()


# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------

def create_asset(db: Session, asset_data: dict[str, Any]) -> Asset:
    """Create and persist a new asset record."""
    asset = Asset(**asset_data)
    db.add(asset)
    db.flush()
    db.refresh(asset)
    return asset


def get_asset(db: Session, asset_id: str) -> Optional[Asset]:
    """Retrieve an asset by ``asset_id``."""
    return db.query(Asset).filter(Asset.asset_id == asset_id).first()


def list_assets(db: Session, domain: Optional[str] = None) -> list[Asset]:
    """List all assets, optionally filtered by domain."""
    query = db.query(Asset)
    if domain is not None:
        query = query.filter(Asset.domain == domain)
    return query.all()


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------

def create_adapter(db: Session, adapter_data: dict[str, Any]) -> AdapterRegistry:
    """Create and persist a new adapter registration."""
    adapter = AdapterRegistry(**adapter_data)
    db.add(adapter)
    db.flush()
    db.refresh(adapter)
    return adapter


def get_adapter(db: Session, name: str) -> Optional[AdapterRegistry]:
    """Retrieve an adapter registration by name."""
    return db.query(AdapterRegistry).filter(AdapterRegistry.name == name).first()


def list_adapters(db: Session) -> list[AdapterRegistry]:
    """List all registered adapters."""
    return db.query(AdapterRegistry).all()


# ---------------------------------------------------------------------------
# Canonical experiment run records (P11-R1)
# ---------------------------------------------------------------------------

# Lifecycle/result columns that may change after a run record is created.
# Identity, control and reproducibility columns are deliberately excluded so
# a status update can never silently rewrite run identity.
EXPERIMENT_RUN_MUTABLE_FIELDS = frozenset(
    {
        "execution_status",
        "completed_at_utc",
        "failure_category",
        "error_message",
        "metric_results",
        "service_curve_refs",
        "artifact_hashes",
        "manifest_hash",
        "field_states",
    }
)


def create_experiment_run(db: Session, run_data: dict[str, Any]) -> ExperimentRun:
    """Create a canonical experiment run record.

    The caller owns the transaction boundary; this function flushes only.
    """
    run = ExperimentRun(**run_data)
    db.add(run)
    db.flush()
    db.refresh(run)
    return run


def get_experiment_run(db: Session, run_id: str) -> Optional[ExperimentRun]:
    """Retrieve a canonical experiment run by stable ``run_id``."""
    return (
        db.query(ExperimentRun)
        .filter(ExperimentRun.run_id == run_id)
        .first()
    )


def list_experiment_runs(
    db: Session,
    *,
    limit: int = 50,
    offset: int = 0,
    status: Optional[str] = None,
    campaign_id: Optional[str] = None,
) -> list[ExperimentRun]:
    """List canonical runs newest-first with bounded pagination.

    ``limit`` is capped by the caller/API; this function enforces a positive
    value so an accidental unbounded query is not possible.
    """
    if limit < 1:
        raise ValueError("limit must be >= 1")
    query = db.query(ExperimentRun)
    if status is not None:
        query = query.filter(ExperimentRun.execution_status == status)
    if campaign_id is not None:
        query = query.filter(ExperimentRun.campaign_id == campaign_id)
    return (
        query.order_by(
            ExperimentRun.created_at_utc.desc(),
            ExperimentRun.run_id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )


def count_experiment_runs(
    db: Session, *, status: Optional[str] = None, campaign_id: Optional[str] = None
) -> int:
    """Return the number of canonical run records (optionally by status)."""
    query = db.query(ExperimentRun)
    if status is not None:
        query = query.filter(ExperimentRun.execution_status == status)
    if campaign_id is not None:
        query = query.filter(ExperimentRun.campaign_id == campaign_id)
    return query.count()


def update_experiment_run(
    db: Session, run_id: str, run_data: dict[str, Any]
) -> Optional[ExperimentRun]:
    """Apply lifecycle/result changes to an existing run record.

    Only :data:`EXPERIMENT_RUN_MUTABLE_FIELDS` may be updated. Attempting to
    change identity or control fields raises ``ValueError`` so identity is
    immutable after registration.

    Returns ``None`` when the run does not exist.
    """
    unknown = set(run_data) - EXPERIMENT_RUN_MUTABLE_FIELDS
    if unknown:
        raise ValueError(
            "Cannot mutate immutable experiment-run fields: "
            + ", ".join(sorted(unknown))
        )
    run = get_experiment_run(db, run_id)
    if run is None:
        return None
    for name, value in run_data.items():
        setattr(run, name, value)
    db.flush()
    db.refresh(run)
    return run


def append_experiment_run_transition(
    db: Session,
    *,
    run_id: str,
    from_status: Optional[str],
    to_status: str,
    reason: Optional[str] = None,
) -> ExperimentRunTransition:
    """Append one lifecycle transition (append-only audit trail)."""
    transition = ExperimentRunTransition(
        run_id=run_id,
        from_status=from_status,
        to_status=to_status,
        reason=reason,
    )
    db.add(transition)
    db.flush()
    return transition


def list_experiment_run_transitions(
    db: Session, run_id: str
) -> list[ExperimentRunTransition]:
    """List lifecycle transitions for a run in occurrence order."""
    return (
        db.query(ExperimentRunTransition)
        .filter(ExperimentRunTransition.run_id == run_id)
        .order_by(ExperimentRunTransition.occurred_at_utc.asc())
        .all()
    )
