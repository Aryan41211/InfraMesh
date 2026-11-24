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
from .models import AdapterRegistry, Asset, Scenario, SimulationRun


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


def list_runs(db: Session) -> list[SimulationRun]:
    """List all simulation runs, most recent first."""
    return (
        db.query(SimulationRun)
        .order_by(SimulationRun.created_at_utc.desc())
        .all()
    )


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
