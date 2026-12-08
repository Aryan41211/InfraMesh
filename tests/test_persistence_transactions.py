"""Transaction-ownership tests for the persistence layer.

The repository must only flush records. The caller owns the transaction and
uses ``session_scope`` so that a successful unit of work commits exactly once
and a failed unit of work rolls back completely.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from inframesh.persistence import database
from inframesh.persistence.database import Base, session_scope
from inframesh.persistence.models import SimulationRun
from inframesh.persistence.repository import create_run
from inframesh.simulation.run_manifest import RunManifest


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    """Bind session_scope to a throwaway SQLite database."""
    engine = create_engine(f"sqlite:///{(tmp_path / 'transactions.db').as_posix()}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(
        bind=engine, autocommit=False, autoflush=False
    )
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    yield session_factory
    engine.dispose()


def _run_data(run_id: str) -> dict:
    """Build a minimal valid persisted run payload."""
    manifest = RunManifest(
        run_id=run_id,
        scenario_id="scenario:transactions",
        scenario_version="1.0",
        scenario_hash="hash:transactions",
    )
    return manifest.to_dict()


def _count_runs(session_factory, run_id: str) -> int:
    with session_factory() as db:
        return db.query(SimulationRun).filter_by(run_id=run_id).count()


def test_session_scope_commits_successful_unit(isolated_db) -> None:
    """A successful session_scope block persists all of its writes."""
    with session_scope() as db:
        create_run(db, _run_data("run:tx:commit"))

    assert _count_runs(isolated_db, "run:tx:commit") == 1


def test_session_scope_rolls_back_failed_unit(isolated_db) -> None:
    """An exception inside session_scope discards every pending write."""
    with pytest.raises(RuntimeError, match="boom"):
        with session_scope() as db:
            create_run(db, _run_data("run:tx:rollback"))
            raise RuntimeError("boom")

    assert _count_runs(isolated_db, "run:tx:rollback") == 0


def test_read_only_session_does_not_persist(isolated_db) -> None:
    """Read-only callers can leave the session without committing."""
    with session_scope(commit=False) as db:
        create_run(db, _run_data("run:tx:read-only"))

    assert _count_runs(isolated_db, "run:tx:read-only") == 0


def test_repository_flush_does_not_commit(isolated_db) -> None:
    """Repository creators flush but never own the transaction boundary."""
    with isolated_db() as db:
        create_run(db, _run_data("run:tx:flush-only"))
        assert db.query(SimulationRun).filter_by(run_id="run:tx:flush-only").count() == 1
        db.rollback()

    assert _count_runs(isolated_db, "run:tx:flush-only") == 0


def test_list_runs_supports_bounded_pagination(isolated_db) -> None:
    """list_runs honours limit/offset and rejects invalid bounds."""
    from inframesh.persistence.repository import list_runs

    with session_scope() as db:
        for run_id in ("run:page:0", "run:page:1", "run:page:2"):
            create_run(db, _run_data(run_id))

    with isolated_db() as db:
        assert len(list_runs(db, limit=2)) == 2
        assert len(list_runs(db, limit=2, offset=2)) == 1
        with pytest.raises(ValueError):
            list_runs(db, limit=0)
        with pytest.raises(ValueError):
            list_runs(db, offset=-1)
