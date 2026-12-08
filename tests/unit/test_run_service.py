"""Service tests for canonical run lifecycle and persistence (P11-R1)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from inframesh.experiments.identity import (
    ExperimentIdentity,
    METRIC_VERSION,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_FAILED,
    STATUS_RUNNING,
)
from inframesh.experiments.run_record import ExperimentRunRecord
from inframesh.experiments.run_service import (
    build_run_record,
    complete_run,
    fail_run,
    get_run_lifecycle,
    get_run_record,
    list_run_records,
    register_run,
    start_run,
)
from inframesh.persistence import database
from inframesh.persistence.database import Base

START = "2026-12-08T00:00:00+00:00"
END = "2026-12-08T01:00:00+00:00"


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'service.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    yield factory
    engine.dispose()


def _record(run_id: str = "run:service:1") -> ExperimentRunRecord:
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
        execution_status=STATUS_CREATED,
        artifact_hashes={},
    )
    return ExperimentRunRecord(
        identity=identity,
        run_id=run_id,
        macro_step_seconds=3600,
        scenario_hash="scenario-hash",
        package_versions={"pytest": "8.0"},
    )


def test_build_run_record_starts_created_with_explicit_states() -> None:
    """The builder records a created run and labels unknown fields."""
    record = build_run_record(
        run_id="run:service:build",
        benchmark_id="api:default",
        scenario_id="scenario:default",
        config_hash="a" * 64,
        random_seed=None,
        horizon_seconds=3600,
        macro_step_seconds=300,
        scenario_hash="api-run",
    )

    assert record.execution_status == STATUS_CREATED
    assert record.run_id == "run:service:build"
    assert record.horizon_seconds == 3600
    assert record.field_states["random_seed"] == "unknown"
    assert record.field_states["code_revision"] == "unknown"
    assert record.field_states["completed_at_utc"] == "missing"


def test_register_persists_created_run_and_transition(isolated_db) -> None:
    register_run(_record())

    record = get_run_record("run:service:1")
    assert record is not None
    assert record.execution_status == STATUS_CREATED
    assert get_run_lifecycle("run:service:1") == [
        {
            "from_status": None,
            "to_status": STATUS_CREATED,
            "reason": "run_registered",
            "occurred_at_utc": get_run_lifecycle("run:service:1")[0][
                "occurred_at_utc"
            ],
        }
    ]


def test_successful_lifecycle_persists_results(isolated_db) -> None:
    register_run(_record())
    start_run("run:service:1")
    completed = complete_run(
        "run:service:1",
        completed_at_utc=END,
        manifest_hash="manifest-hash",
        artifact_hashes={"service_curve.json": "c" * 64},
        metric_results={"resilience": 0.75},
    )

    assert completed.execution_status == STATUS_COMPLETED
    stored = get_run_record("run:service:1")
    assert stored is not None
    assert stored.execution_status == STATUS_COMPLETED
    assert stored.completed_at_utc == END
    assert stored.manifest_hash == "manifest-hash"
    assert stored.artifact_hashes == {"service_curve.json": "c" * 64}
    assert stored.metric_results == {"resilience": 0.75}
    assert stored.field_states["artifact_hashes"] == "present"
    assert [item["to_status"] for item in get_run_lifecycle("run:service:1")] == [
        STATUS_CREATED,
        STATUS_RUNNING,
        STATUS_COMPLETED,
    ]


def test_failed_run_remains_inspectable(isolated_db) -> None:
    register_run(_record())
    start_run("run:service:1")
    failed = fail_run(
        "run:service:1",
        completed_at_utc=END,
        failure_category="RuntimeError",
        error_message="solver did not converge",
        artifact_hashes={"partial.json": "d" * 64},
    )

    assert failed.execution_status == STATUS_FAILED
    stored = get_run_record("run:service:1")
    assert stored is not None
    assert stored.execution_status == STATUS_FAILED
    assert stored.failure_category == "RuntimeError"
    assert stored.error_message == "solver did not converge"
    assert stored.artifact_hashes == {"partial.json": "d" * 64}


def test_created_run_can_fail_before_start(isolated_db) -> None:
    register_run(_record())
    failed = fail_run(
        "run:service:1",
        completed_at_utc=END,
        failure_category="ValidationError",
        error_message="invalid request",
    )
    assert failed.execution_status == STATUS_FAILED


def test_invalid_transition_does_not_mutate_record(isolated_db) -> None:
    register_run(_record())
    with pytest.raises(ValueError):
        complete_run("run:service:1", completed_at_utc=END)

    stored = get_run_record("run:service:1")
    assert stored is not None
    assert stored.execution_status == STATUS_CREATED
    assert [item["to_status"] for item in get_run_lifecycle("run:service:1")] == [
        STATUS_CREATED
    ]


def test_missing_run_raises_key_error(isolated_db) -> None:
    with pytest.raises(KeyError):
        start_run("run:service:missing")


def test_register_requires_created_status(isolated_db) -> None:
    running = _record().with_status(STATUS_RUNNING)
    with pytest.raises(ValueError, match="created"):
        register_run(running)


def test_list_records_is_paginated_and_filterable(isolated_db) -> None:
    for index in range(3):
        register_run(_record(f"run:service:{index}"))
    start_run("run:service:2")

    first_page, total = list_run_records(limit=2, offset=0)
    second_page, _ = list_run_records(limit=2, offset=2)
    running, running_total = list_run_records(limit=10, status=STATUS_RUNNING)

    assert total == 3
    assert len(first_page) == 2
    assert len(second_page) == 1
    assert running_total == 1
    assert running[0].run_id == "run:service:2"
