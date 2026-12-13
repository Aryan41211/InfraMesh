"""Tests for the P11-R3 artifact registry service.

Covers:
- Successful artifact registration
- Duplicate registration rejection (no overwrite)
- Invalid logical name rejection (path traversal, unsafe chars, etc.)
- Missing run rejection
- Integrity verification (verified, missing, corrupted, size mismatch)
- Run-level verification summary
- Non-destructive reconciliation (orphaned files, records, temp files)
- Storage path safety (confinement, sanitization)
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from typing import Optional

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from inframesh.artifacts.repository import (
    create_artifact,
    get_artifact,
    get_artifact_by_run_and_name,
    list_artifacts_by_run,
    update_integrity_status,
)
from inframesh.artifacts.service import (
    ArtifactAlreadyRegisteredError,
    ArtifactNotFoundError,
    InvalidArtifactNameError,
    reconcile_artifacts,
    register_artifact,
    verify_run_artifacts,
    verify_artifact,
)
from inframesh.artifacts.storage import sanitize_path_component
from inframesh.persistence.database import Base
from inframesh.experiments.identity import (
    STATUS_CREATED,
    build_identity,
)
from inframesh.experiments.run_record import ExperimentRunRecord

START = "2026-12-08T00:00:00+00:00"
END = "2026-12-08T01:00:00+00:00"


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    """Isolated SQLite database with all tables created."""
    db_path = tmp_path / "artifact_test.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr("inframesh.persistence.database.SessionLocal", factory)
    monkeypatch.setattr(
        "inframesh.persistence.database.engine", engine
    )
    yield factory
    engine.dispose()


def _make_record(run_id: str = "run:test:1") -> dict:
    """Build a canonical ExperimentRunRecord persistence dict for testing."""
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        policy_id=None,
        config_hash="a" * 64,
        code_revision="b" * 40,
        random_seed=42,
        simulation_horizon_seconds=172800,
        metric_version="1.0",
        started_at_utc=START,
        completed_at_utc=None,
        execution_status=STATUS_CREATED,
        artifact_hashes={},
    )
    record = ExperimentRunRecord(
        identity=identity,
        run_id=run_id,
        record_schema_version=1,
        scenario_hash="scenario-hash",
        macro_step_seconds=3600,
        package_versions={"pytest": "8.0"},
    )
    return record.to_persistence_dict()


def _persist_record(session_factory, run_id: str = "run:test:1") -> str:
    """Persist a run record and return its run_id."""
    record_data = _make_record(run_id)
    with session_factory() as db:
        from inframesh.persistence.repository import create_experiment_run

        create_experiment_run(db, record_data)
        db.commit()
    return run_id


# ---------------------------------------------------------------------------
# Registration tests
# ---------------------------------------------------------------------------


def test_register_artifact_success(isolated_db, tmp_path):
    """Successful artifact registration creates a manifest record."""
    run_id = _persist_record(isolated_db)

    storage_root = tmp_path / "artifacts"
    result = register_artifact(
        run_id=run_id,
        logical_name="experiment_report.json",
        content=b'{"resilience": 0.6656}',
        media_type="application/json",
        artifact_type="report",
        campaign_id="campaign:test",
        config_hash="a" * 64,
        code_revision="b" * 40,
        random_seed=42,
        metric_version="1.0",
        source_pathway="cli",
        storage_root=storage_root,
    )

    assert result.run_id == run_id
    assert result.logical_name == "experiment_report.json"
    assert result.sha256_hash == hashlib_sha256(b'{"resilience": 0.6656}')
    assert result.size_bytes == len(b'{"resilience": 0.6656}')
    assert result.integrity_status == "verified"
    assert result.artifact_id is not None

    # Verify the file was written
    expected_file = _expected_file_path(
        run_id, "experiment_report.json", storage_root, campaign_id="campaign:test"
    )
    assert expected_file.is_file()
    assert expected_file.read_bytes() == b'{"resilience": 0.6656}'


def test_register_artifact_without_campaign(isolated_db, tmp_path):
    """Artifact registration works without a campaign_id (defaults to 'default')."""
    run_id = _persist_record(isolated_db)

    storage_root = tmp_path / "artifacts"
    register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"test",
        media_type="application/json",
        artifact_type="report",
        source_pathway="cli",
        storage_root=storage_root,
    )

    expected_file = _expected_file_path(run_id, "report.json", storage_root)
    assert expected_file.is_file()


def test_register_duplicate_logical_name_rejected(isolated_db, tmp_path):
    """Registering the same (run_id, logical_name) twice is rejected."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"first",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    with pytest.raises(ArtifactAlreadyRegisteredError):
        register_artifact(
            run_id=run_id,
            logical_name="report.json",
            content=b"second",
            media_type="application/json",
            artifact_type="report",
            storage_root=storage_root,
        )


def test_register_missing_run_rejected(isolated_db, tmp_path):
    """Registering an artifact for a non-existent run is rejected."""
    storage_root = tmp_path / "artifacts"

    with pytest.raises(ArtifactNotFoundError):
        register_artifact(
            run_id="run:nonexistent",
            logical_name="report.json",
            content=b"test",
            media_type="application/json",
            artifact_type="report",
            storage_root=storage_root,
        )


def test_register_invalid_logical_name_rejected(isolated_db, tmp_path):
    """Invalid logical names are rejected (traversal, absolute, null bytes, unsafe chars)."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    invalid_names = [
        "../etc/passwd",
        "/absolute/path.json",
        "name\x00with\x00null",
        "name<invalid>.json",
        "name>invalid.json",
        'name"invalid.json',
        "name|invalid.json",
        "name?invalid.json",
        "CON.json",
        "PRN.txt",
        "",  # empty
        "   ",  # whitespace only
    ]

    for bad_name in invalid_names:
        with pytest.raises((InvalidArtifactNameError, ValueError)):
            register_artifact(
                run_id=run_id,
                logical_name=bad_name,
                content=b"test",
                media_type="application/json",
                artifact_type="report",
                storage_root=storage_root,
            )


def test_register_valid_logical_names(isolated_db, tmp_path):
    """Valid logical names are accepted."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    valid_names = [
        "experiment_report.json",
        "provenance.json",
        "my-artifact.v2.json",
        "service_curve.json",
        "artifact_123.dat",
    ]

    for name in valid_names:
        result = register_artifact(
            run_id=run_id,
            logical_name=name,
            content=b"test",
            media_type="application/json",
            artifact_type="report",
            storage_root=storage_root,
        )
        assert result.logical_name == name


# ---------------------------------------------------------------------------
# Integrity verification tests
# ---------------------------------------------------------------------------


def test_verify_artifact_success(isolated_db, tmp_path):
    """Verifying an artifact whose file matches its hash returns 'verified'."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    result = register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b'{"resilience": 0.6656}',
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    verification = verify_artifact(result.artifact_id, storage_root=storage_root)
    assert verification.integrity_status == "verified"
    assert verification.hash_match is True
    assert verification.size_match is True
    assert verification.file_exists is True
    assert verification.error is None


def test_verify_artifact_file_modified(isolated_db, tmp_path):
    """Modifying a registered file produces 'corrupted' status."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    result = register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b'{"resilience": 0.6656}',
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Modify the file after registration
    file_path = _expected_file_path(run_id, "report.json", storage_root)
    file_path.write_bytes(b'{"resilience": 0.9999}')

    verification = verify_artifact(result.artifact_id, storage_root=storage_root)
    assert verification.integrity_status == "corrupted"
    assert verification.hash_match is False
    assert verification.file_exists is True
    assert "mismatch" in verification.error


def test_verify_artifact_file_deleted(isolated_db, tmp_path):
    """Deleting a registered file produces 'missing' status."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    result = register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"test",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    file_path = _expected_file_path(run_id, "report.json", storage_root)
    file_path.unlink()

    verification = verify_artifact(result.artifact_id, storage_root=storage_root)
    assert verification.integrity_status == "missing"
    assert verification.file_exists is False


def test_verify_nonexistent_artifact_rejected(isolated_db):
    """Verifying a non-existent artifact ID raises ArtifactNotFoundError."""
    with pytest.raises(ArtifactNotFoundError):
        verify_artifact("artifact:nonexistent")


# ---------------------------------------------------------------------------
# Run-level verification tests
# ---------------------------------------------------------------------------


def test_verify_run_artifacts_all_verified(isolated_db, tmp_path):
    """Run-level verification passes when all artifacts are verified."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"first",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )
    register_artifact(
        run_id=run_id,
        logical_name="provenance.json",
        content=b"second",
        media_type="application/json",
        artifact_type="provenance",
        storage_root=storage_root,
    )

    summary = verify_run_artifacts(run_id, storage_root=storage_root)
    assert summary.total_artifacts == 2
    assert summary.verified == 2
    assert summary.missing == 0
    assert summary.corrupted == 0
    assert summary.all_verified is True


def test_verify_run_artifacts_some_corrupted(isolated_db, tmp_path):
    """Run-level verification reports corrupted artifacts."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"first",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )
    register_artifact(
        run_id=run_id,
        logical_name="provenance.json",
        content=b"second",
        media_type="application/json",
        artifact_type="provenance",
        storage_root=storage_root,
    )

    # Corrupt the first file
    file_path = _expected_file_path(run_id, "report.json", storage_root)
    file_path.write_bytes(b"corrupted")

    summary = verify_run_artifacts(run_id, storage_root=storage_root)
    assert summary.total_artifacts == 2
    assert summary.verified == 1
    assert summary.corrupted == 1
    assert summary.all_verified is False


def test_verify_nonexistent_run_rejected(isolated_db):
    """Verifying artifacts for a non-existent run raises ArtifactNotFoundError."""
    with pytest.raises(ArtifactNotFoundError):
        verify_run_artifacts("run:nonexistent")


# ---------------------------------------------------------------------------
# Repository tests
# ---------------------------------------------------------------------------


def test_repository_crud(isolated_db, tmp_path):
    """Repository CRUD operations work correctly."""
    run_id = _persist_record(isolated_db)

    with isolated_db() as db:
        artifact = create_artifact(
            db,
            {
                "run_id": run_id,
                "campaign_id": "campaign:test",
                "artifact_type": "report",
                "logical_name": "report.json",
                "storage_path": str(
                    _expected_file_path(run_id, "report.json", tmp_path / "artifacts")
                ),
                "media_type": "application/json",
                "size_bytes": 10,
                "sha256_hash": "a" * 64,
                "hash_algorithm": "sha256",
                "integrity_status": "verified",
                "config_hash": "c" * 64,
                "code_revision": "d" * 40,
                "random_seed": 42,
                "metric_version": "1.0",
                "source_pathway": "cli",
            },
        )
        db.commit()
        artifact_id = artifact.artifact_id

    # Retrieve by ID
    with isolated_db() as db:
        fetched = get_artifact(db, artifact_id)
        assert fetched is not None
        assert fetched.logical_name == "report.json"
        assert fetched.run_id == run_id

    # Retrieve by run + name
    with isolated_db() as db:
        fetched = get_artifact_by_run_and_name(db, run_id, "report.json")
        assert fetched is not None
        assert fetched.artifact_id == artifact.artifact_id

    # List by run
    with isolated_db() as db:
        artifacts = list_artifacts_by_run(db, run_id)
        assert len(artifacts) == 1
        assert artifacts[0].artifact_id == artifact.artifact_id

    # Count by run
    with isolated_db() as db:
        from inframesh.artifacts.repository import count_artifacts_by_run

        count = count_artifacts_by_run(db, run_id)
        assert count == 1

    # Update integrity status
    with isolated_db() as db:
        updated = update_integrity_status(db, artifact.artifact_id, "corrupted")
        assert updated is not None
        assert updated.integrity_status == "corrupted"
        db.commit()

    # Verify status persisted
    with isolated_db() as db:
        fetched = get_artifact(db, artifact.artifact_id)
        assert fetched.integrity_status == "corrupted"


# ---------------------------------------------------------------------------
# Reconciliation tests
# ---------------------------------------------------------------------------


def test_reconciliation_orphaned_file(isolated_db, tmp_path):
    """A file on disk with no DB record is detected as orphaned."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    # Register one artifact (creates file + DB record)
    register_artifact(
        run_id=run_id,
        logical_name="registered.json",
        content=b"registered",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Create an orphaned file (on disk, no DB record)
    orphan_dir = _expected_file_path(run_id, "", storage_root).parent
    orphan_dir.mkdir(parents=True, exist_ok=True)
    orphan_file = orphan_dir / "orphaned.json"
    orphan_file.write_bytes(b"orphan")

    report = reconcile_artifacts(storage_root=storage_root)
    assert report.total_inconsistencies >= 1
    orphaned_files = [
        e for e in report.entries if e.category == "orphaned_file"
    ]
    assert len(orphaned_files) == 1
    assert orphaned_files[0].storage_path.endswith("orphaned.json")


def test_reconciliation_orphaned_record(isolated_db, tmp_path):
    """A DB record with no file is detected as an orphaned record."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    # Register an artifact (creates file + DB record)
    register_artifact(
        run_id=run_id,
        logical_name="missing.json",
        content=b"will be deleted",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Delete the file but leave the DB record
    file_path = _expected_file_path(run_id, "missing.json", storage_root)
    file_path.unlink()

    report = reconcile_artifacts(storage_root=storage_root)
    orphaned_records = [
        e for e in report.entries if e.category == "orphaned_record"
    ]
    assert len(orphaned_records) == 1
    assert orphaned_records[0].run_id == run_id


def test_reconciliation_temp_file(isolated_db, tmp_path):
    """A .tmp.* file is detected as a temp file."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    # Register one artifact
    register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"test",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Create a temp file
    temp_file = _expected_file_path(
        run_id, ".report.json.tmp.abc123", storage_root
    )
    temp_file.parent.mkdir(parents=True, exist_ok=True)
    temp_file.write_bytes(b"temp")

    report = reconcile_artifacts(storage_root=storage_root)
    temp_files = [e for e in report.entries if e.category == "temp_file"]
    assert len(temp_files) == 1


def test_reconciliation_hash_mismatch(isolated_db, tmp_path):
    """A file with modified content is detected as hash mismatch."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    result = register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"original",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Modify the file
    file_path = _expected_file_path(run_id, "report.json", storage_root)
    file_path.write_bytes(b"modified")

    report = reconcile_artifacts(storage_root=storage_root)
    hash_mismatches = [e for e in report.entries if e.category == "hash_mismatch"]
    assert len(hash_mismatches) == 1
    assert hash_mismatches[0].artifact_id == result.artifact_id


# ---------------------------------------------------------------------------
# Storage path safety tests
# ---------------------------------------------------------------------------


def test_storage_path_confinement(isolated_db, tmp_path):
    """Artifact paths are confined within the storage root."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    # Normal registration should work
    result = register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"test",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Verify the file is within the storage root
    assert result.storage_path.startswith(str(storage_root))


def test_sanitize_logical_name_rejects_traversal(isolated_db, tmp_path):
    """Path traversal names are rejected."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    with pytest.raises(InvalidArtifactNameError):
        register_artifact(
            run_id=run_id,
            logical_name="../../../etc/passwd",
            content=b"test",
            media_type="application/json",
            artifact_type="report",
            storage_root=storage_root,
        )


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def hashlib_sha256(data: bytes) -> str:
    """Compute SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def _expected_file_path(run_id: str, logical_name: str, storage_root: Path, campaign_id: Optional[str] = None) -> Path:
    """Compute the expected on-disk path for an artifact.

    Uses the same sanitization as compute_storage_path so tests match
    actual storage behavior (run_id colons are replaced on Windows).
    """
    campaign_segment = sanitize_path_component(campaign_id) if campaign_id else "default"
    return storage_root / campaign_segment / sanitize_path_component(run_id) / logical_name


# ---------------------------------------------------------------------------
# Persistence across restart (simulated)
# ---------------------------------------------------------------------------


def test_artifact_survives_new_session(isolated_db, tmp_path):
    """An artifact registered in one session is readable in another."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    # Register in "session 1"
    result = register_artifact(
        run_id=run_id,
        logical_name="persistent.json",
        content=b"persist me",
        media_type="application/json",
        artifact_type="report",
        storage_root=storage_root,
    )

    # Verify in "session 2" (new session_factory call)
    with isolated_db() as db:
        fetched = get_artifact(db, result.artifact_id)
        assert fetched is not None
        assert fetched.logical_name == "persistent.json"
        assert fetched.sha256_hash == result.sha256_hash
        assert fetched.integrity_status == "verified"

    # Verify file still exists
    file_path = _expected_file_path(run_id, "persistent.json", storage_root)
    assert file_path.is_file()
    assert file_path.read_bytes() == b"persist me"


# ---------------------------------------------------------------------------
# Integration: run_record links to artifact
# ---------------------------------------------------------------------------


def test_run_record_links_to_artifact(isolated_db, tmp_path):
    """An experiment run can have artifacts linked via run_id."""
    run_id = _persist_record(isolated_db)
    storage_root = tmp_path / "artifacts"

    # Register artifact for the run
    result = register_artifact(
        run_id=run_id,
        logical_name="report.json",
        content=b"test data",
        media_type="application/json",
        artifact_type="report",
        source_pathway="cli",
        storage_root=storage_root,
    )

    # Verify the artifact references the run
    with isolated_db() as db:
        fetched = get_artifact(db, result.artifact_id)
        assert fetched.run_id == run_id
        assert fetched.source_pathway == "cli"
        assert fetched.config_hash == "a" * 64  # copied from run record
        assert fetched.code_revision == "b" * 40
        assert fetched.random_seed == 42
        assert fetched.metric_version == "1.0"
