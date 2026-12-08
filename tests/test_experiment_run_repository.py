"""Repository tests for canonical experiment run records (P11-R1)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from inframesh.experiments.identity import (
    ExperimentIdentity,
    METRIC_VERSION,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_RUNNING,
)
from inframesh.experiments.run_record import ExperimentRunRecord
from inframesh.persistence.database import Base
from inframesh.persistence.repository import (
    append_experiment_run_transition,
    count_experiment_runs,
    create_experiment_run,
    get_experiment_run,
    list_experiment_run_transitions,
    list_experiment_runs,
    update_experiment_run,
)

START = "2026-12-08T00:00:00+00:00"
END = "2026-12-08T01:00:00+00:00"


@pytest.fixture
def session_factory(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'runs.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    yield factory
    engine.dispose()


def _record(run_id: str, status: str = STATUS_CREATED) -> ExperimentRunRecord:
    identity = ExperimentIdentity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        policy_id=None,
        config_hash="a" * 64,
        code_revision="b" * 40,
        random_seed=42,
        simulation_horizon_seconds=172800,
        metric_version=METRIC_VERSION,
        started_at_utc=START,
        completed_at_utc=None,
        execution_status=status,
        artifact_hashes={},
    )
    return ExperimentRunRecord(
        identity=identity,
        run_id=run_id,
        macro_step_seconds=3600,
        scenario_hash="scenario-hash",
        package_versions={"pytest": "8.0"},
    )


def test_create_get_and_count(session_factory) -> None:
    with session_factory() as db:
        create_experiment_run(db, _record("run:repo:1").to_persistence_dict())
        db.commit()

    with session_factory() as db:
        row = get_experiment_run(db, "run:repo:1")
        assert row is not None
        assert row.execution_status == STATUS_CREATED
        assert count_experiment_runs(db) == 1
        assert count_experiment_runs(db, status=STATUS_CREATED) == 1
        assert count_experiment_runs(db, status=STATUS_COMPLETED) == 0


def test_list_is_newest_first_and_paginated(session_factory) -> None:
    base = datetime(2026, 12, 8, tzinfo=timezone.utc)
    with session_factory() as db:
        for index in range(3):
            data = _record(f"run:repo:page:{index}").to_persistence_dict()
            data["created_at_utc"] = base + timedelta(minutes=index)
            create_experiment_run(db, data)
        db.commit()

    with session_factory() as db:
        first = list_experiment_runs(db, limit=2, offset=0)
        second = list_experiment_runs(db, limit=2, offset=2)
        assert [row.run_id for row in first] == [
            "run:repo:page:2",
            "run:repo:page:1",
        ]
        assert [row.run_id for row in second] == ["run:repo:page:0"]

    with pytest.raises(ValueError):
        with session_factory() as db:
            list_experiment_runs(db, limit=0)


def test_identity_fields_are_immutable(session_factory) -> None:
    with session_factory() as db:
        create_experiment_run(db, _record("run:repo:immutable").to_persistence_dict())
        db.commit()

    with session_factory() as db:
        with pytest.raises(ValueError, match="immutable"):
            update_experiment_run(db, "run:repo:immutable", {"config_hash": "c" * 64})
        with pytest.raises(ValueError, match="immutable"):
            update_experiment_run(
                db, "run:repo:immutable", {"retry_of_run_id": "run:other"}
            )


def test_mutable_lifecycle_update(session_factory) -> None:
    with session_factory() as db:
        create_experiment_run(db, _record("run:repo:update").to_persistence_dict())
        db.commit()

    with session_factory() as db:
        updated = update_experiment_run(
            db,
            "run:repo:update",
            {
                "execution_status": STATUS_RUNNING,
                "completed_at_utc": None,
                "field_states": {"completed_at_utc": "missing"},
            },
        )
        assert updated is not None
        assert updated.execution_status == STATUS_RUNNING
        db.commit()

    with session_factory() as db:
        row = get_experiment_run(db, "run:repo:update")
        assert row is not None
        assert row.execution_status == STATUS_RUNNING
        # Identity was not touched.
        assert row.config_hash == "a" * 64


def test_update_missing_run_returns_none(session_factory) -> None:
    with session_factory() as db:
        assert (
            update_experiment_run(db, "run:repo:missing", {"execution_status": STATUS_RUNNING})
            is None
        )


def test_transitions_are_append_only_and_ordered(session_factory) -> None:
    with session_factory() as db:
        create_experiment_run(db, _record("run:repo:audit").to_persistence_dict())
        append_experiment_run_transition(
            db, run_id="run:repo:audit", from_status=None, to_status=STATUS_CREATED
        )
        append_experiment_run_transition(
            db,
            run_id="run:repo:audit",
            from_status=STATUS_CREATED,
            to_status=STATUS_RUNNING,
            reason="execution_started",
        )
        append_experiment_run_transition(
            db,
            run_id="run:repo:audit",
            from_status=STATUS_RUNNING,
            to_status=STATUS_COMPLETED,
            reason="execution_completed",
        )
        db.commit()

    with session_factory() as db:
        transitions = list_experiment_run_transitions(db, "run:repo:audit")
        assert [item.to_status for item in transitions] == [
            STATUS_CREATED,
            STATUS_RUNNING,
            STATUS_COMPLETED,
        ]
