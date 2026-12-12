"""Performance tests for the shared experiment execution service.

Measures database write overhead, provenance serialization overhead,
and artifact hashing overhead to verify the unified execution layer does
not materially degrade simulation performance.

These are baseline measurements only — no performance improvement is
claimed without comparable baseline data.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_CREATED,
    build_identity,
    compute_artifact_hashes,
    stable_hash,
)
from inframesh.experiments.run_record import ExperimentRunRecord
from inframesh.experiments.run_service import (
    build_run_record,
    complete_run,
    fail_run,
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
    engine = create_engine(f"sqlite:///{(tmp_path / 'perf.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    yield factory
    engine.dispose()


def _record(run_id: str = "run:perf:1") -> ExperimentRunRecord:
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        policy_id=None,
        config_hash="a" * 64,
        code_revision="b" * 40,
        random_seed=42,
        simulation_horizon_seconds=172800,
        started_at_utc=START,
        execution_status=STATUS_CREATED,
    )
    return ExperimentRunRecord(
        identity=identity,
        run_id=run_id,
        macro_step_seconds=3600,
        scenario_hash="scenario-hash",
        provenance={
            "schema_version": 1,
            "git_sha": "c" * 40,
            "config_hash": "d" * 64,
            "runtime": {"python": "3.12.10", "packages": {}},
        },
    )


def _elapsed_seconds(func):
    """Run func and return elapsed seconds."""
    start = time.perf_counter()
    func()
    return time.perf_counter() - start


def test_database_write_overhead_register_start_complete(isolated_db):
    """Measure full lifecycle: register -> start -> complete."""

    def run_cycle():
        record = build_run_record(
            run_id="run:perf:cycle",
            benchmark_id="ieee30-net3",
            scenario_id="power_water_cascade_coupled",
            config_hash="a" * 64,
            random_seed=42,
            horizon_seconds=172800,
            macro_step_seconds=3600,
            scenario_hash="scenario-hash",
        )
        register_run(record)
        start_run("run:perf:cycle")
        complete_run(
            "run:perf:cycle",
            completed_at_utc=END,
            manifest_hash="manifest-hash",
            artifact_hashes={"out.json": "e" * 64},
            metric_results={"resilience": 0.75},
        )

    elapsed = _elapsed_seconds(run_cycle)
    # Full lifecycle (3 DB transactions) should complete well under 1 second
    assert elapsed < 1.0, f"Lifecycle took {elapsed:.3f}s"


def test_database_write_overhead_register_start_fail(isolated_db):
    """Measure full failure lifecycle: register -> start -> fail."""

    def run_cycle():
        record = build_run_record(
            run_id="run:perf:fail",
            benchmark_id="ieee30-net3",
            scenario_id="power_water_cascade_coupled",
            config_hash="a" * 64,
            random_seed=42,
            horizon_seconds=172800,
        )
        register_run(record)
        start_run("run:perf:fail")
        fail_run(
            "run:perf:fail",
            completed_at_utc=END,
            failure_category="SolverError",
            error_message="solver did not converge",
        )

    elapsed = _elapsed_seconds(run_cycle)
    assert elapsed < 1.0, f"Failure lifecycle took {elapsed:.3f}s"


def test_provenance_serialization_overhead():
    """Measure provenance dict construction overhead."""

    def build():
        config = {
            "horizon_seconds": 172800,
            "macro_step_seconds": 3600,
            "seed": 42,
            "outage_time_seconds": 21600,
            "repair_time_seconds": 108000,
            "demand_model": "PDD",
        }
        from inframesh.experiments.reproducibility import build_provenance

        build_provenance(
            config=config,
            inputs={"events": ["e1", "e2"]},
            environment={"PYTHONHASHSEED": "0"},
            rerun_command="python -m cli --output /tmp",
            entry_point="cli:main",
        )

    elapsed = _elapsed_seconds(build)
    assert elapsed < 1.0, f"Provenance construction took {elapsed:.3f}s"


def test_config_hash_overhead():
    """Measure stable_hash overhead for configuration hashing."""

    def hash_config():
        config = {
            "horizon_seconds": 172800,
            "macro_step_seconds": 3600,
            "seed": 42,
            "outage_time_seconds": 21600,
            "repair_time_seconds": 108000,
            "nested": {"a": [1, 2, 3], "b": {"c": "d"}},
        }
        stable_hash(config)

    elapsed = _elapsed_seconds(hash_config)
    assert elapsed < 1.0, f"Config hashing took {elapsed:.3f}s"


def test_artifact_hashing_overhead(tmp_path):
    """Measure artifact content hashing overhead for multiple files."""

    for i in range(10):
        (tmp_path / f"artefact_{i}.json").write_text(
            json.dumps({"index": i, "data": "x" * 1000})
        )

    def hash_artefacts():
        compute_artifact_hashes(tmp_path)

    elapsed = _elapsed_seconds(hash_artefacts)
    assert elapsed < 1.0, f"Artifact hashing took {elapsed:.3f}s"


def test_large_configuration_serialization():
    """Measure serialization of large configuration dictionaries."""

    def serialize():
        config = {
            "horizon_seconds": 172800,
            "macro_step_seconds": 3600,
            "seed": 42,
            "parameters": {f"param_{i}": i * 0.1 for i in range(1000)},
            "nested": {f"group_{i}": {"sub": j} for i, j in zip(range(100), range(100))},
        }
        stable_hash(config)

    elapsed = _elapsed_seconds(serialize)
    assert elapsed < 1.0, f"Large config serialization took {elapsed:.3f}s"


def test_repeated_database_queries(isolated_db):
    """Measure overhead of repeated read queries on run records."""

    # Pre-populate records
    for i in range(50):
        record = build_run_record(
            run_id=f"run:perf:query:{i}",
            benchmark_id="ieee30-net3",
            scenario_id="power_water_cascade_coupled",
            config_hash="a" * 64,
            random_seed=42,
            horizon_seconds=172800,
        )
        register_run(record)

    def query_all():
        records, total = list_run_records(limit=100, offset=0)
        assert total == 50

    elapsed = _elapsed_seconds(query_all)
    assert elapsed < 1.0, f"Read query took {elapsed:.3f}s"
