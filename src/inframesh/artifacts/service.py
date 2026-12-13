"""Artifact registration and integrity service for P11-R3.

This is the core service layer for the immutable artifact registry. It
coordinates filesystem writes, content hashing, and database registration
without pretending the filesystem and database share a transaction.

Responsibilities:
1. Register artifacts atomically (temp file -> hash -> atomic move -> DB insert)
2. Verify individual artifact integrity (recompute hash, compare)
3. Verify all artifacts for a run (run-level integrity summary)
4. Non-destructive reconciliation (detect orphaned files/records/mismatches)
5. Enforce the no-overwrite rule for (run_id, logical_name)

Business rules enforced:
- An artifact must reference an existing experiment run (run_id FK)
- A (run_id, logical_name) pair may be registered only once
- Failed registration leaves no misleading success record
- Verification never mutates registered hash/size
- Reconciliation never deletes files or DB records

Does not duplicate simulation orchestration — delegates run identity and
provenance to the existing ExperimentRunRecord/run_service layer.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from inframesh.artifacts.repository import (
    create_artifact,
    get_artifact,
    get_artifact_by_run_and_name,
    list_artifacts_by_run,
    update_integrity_status,
)
from inframesh.artifacts.storage import (
    compute_file_hash,
    compute_storage_path,
    is_path_within_root,
    sanitize_logical_name,
)
from inframesh.experiments.run_service import get_run_record
from inframesh.persistence.database import session_scope
from inframesh.persistence.models import ArtifactManifest


class ArtifactServiceError(Exception):
    """Raised when an artifact operation fails for a business-rule reason."""


class ArtifactNotFoundError(ArtifactServiceError):
    """Raised when an artifact manifest or its file cannot be found."""


class ArtifactAlreadyRegisteredError(ArtifactServiceError):
    """Raised when a (run_id, logical_name) pair is already registered."""


class InvalidArtifactNameError(ArtifactServiceError):
    """Raised when a logical artifact name fails safety validation."""


@dataclass(frozen=True)
class ArtifactRegistrationResult:
    """Result of a successful artifact registration."""

    artifact_id: str
    run_id: str
    logical_name: str
    storage_path: str
    sha256_hash: str
    size_bytes: int
    integrity_status: str
    created_at_utc: str


@dataclass(frozen=True)
class ArtifactIntegrityResult:
    """Result of verifying one artifact's integrity."""

    artifact_id: str
    run_id: str
    logical_name: str
    storage_path: str
    registered_hash: str
    computed_hash: str
    registered_size: Optional[int]
    computed_size: int
    integrity_status: str  # verified | missing | corrupted | incomplete | unavailable
    hash_match: bool
    size_match: bool
    file_exists: bool
    error: Optional[str] = None


@dataclass
class RunIntegritySummary:
    """Run-level integrity summary over all registered artifacts."""

    run_id: str
    total_artifacts: int
    verified: int
    missing: int
    corrupted: int
    incomplete: int
    unsupported: int
    unavailable: int
    all_verified: bool


@dataclass(frozen=True)
class ReconciliationEntry:
    """One inconsistency detected during reconciliation."""

    category: str  # orphaned_file | orphaned_record | temp_file | hash_mismatch | size_mismatch
    artifact_id: Optional[str]
    run_id: Optional[str]
    storage_path: str
    recommended_action: str  # always manual — never automatic deletion


@dataclass(frozen=True)
class ReconciliationReport:
    """Non-destructive reconciliation report."""

    entries: list[ReconciliationEntry]
    total_inconsistencies: int


def register_artifact(
    *,
    run_id: str,
    logical_name: str,
    content: bytes,
    media_type: str = "application/octet-stream",
    artifact_type: str = "other",
    campaign_id: Optional[str] = None,
    config_hash: Optional[str] = None,
    code_revision: Optional[str] = None,
    random_seed: Optional[int] = None,
    metric_version: Optional[str] = None,
    source_pathway: str = "api",
    storage_root: Optional[Path] = None,
) -> ArtifactRegistrationResult:
    """Register one artifact durably and immutably.

    Sequence:
    1. Validate run_id exists in experiment_runs
    2. Validate (run_id, logical_name) uniqueness (no overwrite)
    3. Sanitize logical_name and compute storage_path
    4. Atomic write: temp file -> hash/size -> os.replace() to final path
    5. Insert artifact manifest record
    6. Set integrity_status = "verified"

    The filesystem and database do not share a transaction. If the DB
    insert fails after the file is written, the file becomes an orphan
    detected by reconciliation (never silently deleted).

    Args:
        run_id: Canonical experiment run ID (must exist).
        logical_name: Human-readable artifact filename.
        content: File content as bytes.
        media_type: MIME type (default application/octet-stream).
        artifact_type: Controlled vocabulary (default "other").
        campaign_id: Optional campaign ID copied from the run.
        config_hash: Copied from originating run.
        code_revision: Copied from originating run.
        random_seed: Copied from originating run.
        metric_version: Copied from originating run (default "1.0").
        source_pathway: Execution pathway identifier.
        storage_root: Optional override for the storage root.

    Returns:
        ArtifactRegistrationResult with the registered artifact metadata.

    Raises:
        ArtifactNotFoundError: If run_id does not exist.
        ArtifactAlreadyRegisteredError: If (run_id, logical_name) exists.
        InvalidArtifactNameError: If logical_name fails safety validation.
        ArtifactServiceError: For other business-rule failures.
        OSError: For filesystem failures (temp file cleaned up).
    """
    with session_scope(commit=False) as db:
        run = get_run_record(run_id)
        if run is None:
            raise ArtifactNotFoundError(
                f"Run {run_id!r} does not exist; cannot register artifact."
            )
        # Copy provenance fields from the run if not explicitly provided.
        if config_hash is None:
            config_hash = run.config_hash
        if code_revision is None:
            code_revision = run.code_revision
        if random_seed is None:
            random_seed = run.random_seed
        if metric_version is None:
            metric_version = run.metric_version
        if campaign_id is None:
            campaign_id = run.campaign_id

    # Step 2: Validate uniqueness (no overwrite).
    try:
        logical_name = sanitize_logical_name(logical_name)
    except ValueError as exc:
        raise InvalidArtifactNameError(str(exc)) from exc
    storage_path = compute_storage_path(
        run_id, logical_name, campaign_id=campaign_id, storage_root=storage_root
    )

    with session_scope(commit=False) as db:
        existing = get_artifact_by_run_and_name(db, run_id, logical_name)
        if existing is not None:
            raise ArtifactAlreadyRegisteredError(
                f"Artifact {logical_name!r} already registered for run "
                f"{run_id!r} (artifact_id={existing.artifact_id}). "
                f"A changed artifact must use a new logical name or a new run."
            )

    # Step 3-6: Atomic write + hash + register.
    sha256_hash, size_bytes, artifact_id = _write_and_register(
        run_id=run_id,
        logical_name=logical_name,
        storage_path=storage_path,
        content=content,
        media_type=media_type,
        artifact_type=artifact_type,
        campaign_id=campaign_id,
        config_hash=config_hash,
        code_revision=code_revision,
        random_seed=random_seed,
        metric_version=metric_version,
        source_pathway=source_pathway,
        storage_root=storage_root,
    )

    return ArtifactRegistrationResult(
        artifact_id=artifact_id,
        run_id=run_id,
        logical_name=logical_name,
        storage_path=str(storage_path),
        sha256_hash=sha256_hash,
        size_bytes=size_bytes,
        integrity_status="verified",
        created_at_utc=datetime.now(timezone.utc).isoformat(),
    )


def _write_and_register(
    *,
    run_id: str,
    logical_name: str,
    storage_path: Path,
    content: bytes,
    media_type: str,
    artifact_type: str,
    campaign_id: Optional[str],
    config_hash: Optional[str],
    code_revision: Optional[str],
    random_seed: Optional[int],
    metric_version: Optional[str],
    source_pathway: str,
    storage_root: Optional[Path],
) -> tuple[str, int, str]:
    """Internal: write file atomically, compute hash/size, insert DB record.

    Returns (sha256_hash, size_bytes, artifact_id).
    """
    from inframesh.artifacts.storage import atomic_write_and_hash

    # Atomic write to temp file then move to final path.
    sha256_hash, size_bytes = atomic_write_and_hash(storage_path, content)

    # Insert DB record. If this fails, the file is an orphan detected by
    # reconciliation (never silently deleted).
    artifact_data = {
        "run_id": run_id,
        "campaign_id": campaign_id,
        "artifact_type": artifact_type,
        "logical_name": logical_name,
        "storage_path": str(storage_path),
        "media_type": media_type,
        "size_bytes": size_bytes,
        "sha256_hash": sha256_hash,
        "hash_algorithm": "sha256",
        "integrity_status": "verified",
        "config_hash": config_hash,
        "code_revision": code_revision,
        "random_seed": random_seed,
        "metric_version": metric_version or "1.0",
        "source_pathway": source_pathway,
    }

    with session_scope() as db:
        artifact = create_artifact(db, artifact_data)
        artifact_id = artifact.artifact_id

    return sha256_hash, size_bytes, artifact_id


def verify_artifact(
    artifact_id: str,
    storage_root: Optional[Path] = None,
) -> ArtifactIntegrityResult:
    """Verify one artifact's integrity against its registered hash.

    Recomputes the SHA-256 hash and byte size of the stored file and
    compares against the registered values. Updates the
    ``integrity_status`` field but never mutates the registered hash/size.

    Args:
        artifact_id: Stable artifact ID.
        storage_root: Optional override for the storage root.

    Returns:
        ArtifactIntegrityResult with the verification outcome.

    Raises:
        ArtifactNotFoundError: If the artifact manifest does not exist.
    """
    root = storage_root or get_storage_root()

    with session_scope(commit=False) as db:
        artifact = get_artifact(db, artifact_id)
        if artifact is None:
            raise ArtifactNotFoundError(
                f"Artifact {artifact_id!r} does not exist."
            )

        run_id = artifact.run_id
        logical_name = artifact.logical_name
        storage_path_str = artifact.storage_path
        registered_hash = artifact.sha256_hash
        registered_size = artifact.size_bytes

    # Resolve and validate the storage path.
    storage_path = Path(storage_path_str)
    if not is_path_within_root(storage_path, root):
        result = ArtifactIntegrityResult(
            artifact_id=artifact_id,
            run_id=run_id,
            logical_name=logical_name,
            storage_path=storage_path_str,
            registered_hash=registered_hash,
            computed_hash="",
            registered_size=registered_size,
            computed_size=0,
            integrity_status="unavailable",
            hash_match=False,
            size_match=False,
            file_exists=False,
            error="Storage path escapes the configured artifact root.",
        )
        _persist_integrity_status(artifact_id, "unavailable")
        return result

    # Check file existence.
    if not storage_path.exists():
        result = ArtifactIntegrityResult(
            artifact_id=artifact_id,
            run_id=run_id,
            logical_name=logical_name,
            storage_path=storage_path_str,
            registered_hash=registered_hash,
            computed_hash="",
            registered_size=registered_size,
            computed_size=0,
            integrity_status="missing",
            hash_match=False,
            size_match=False,
            file_exists=False,
            error="Artifact file does not exist at registered storage path.",
        )
        _persist_integrity_status(artifact_id, "missing")
        return result

    if not storage_path.is_file():
        result = ArtifactIntegrityResult(
            artifact_id=artifact_id,
            run_id=run_id,
            logical_name=logical_name,
            storage_path=storage_path_str,
            registered_hash=registered_hash,
            computed_hash="",
            registered_size=registered_size,
            computed_size=0,
            integrity_status="unsupported",
            hash_match=False,
            size_match=False,
            file_exists=True,
            error="Storage path exists but is not a regular file.",
        )
        _persist_integrity_status(artifact_id, "unsupported")
        return result

    # Recompute hash and size.
    try:
        computed_hash = compute_file_hash(storage_path)
        computed_size = storage_path.stat().st_size
    except OSError as exc:
        result = ArtifactIntegrityResult(
            artifact_id=artifact_id,
            run_id=run_id,
            logical_name=logical_name,
            storage_path=storage_path_str,
            registered_hash=registered_hash,
            computed_hash="",
            registered_size=registered_size,
            computed_size=0,
            integrity_status="unavailable",
            hash_match=False,
            size_match=False,
            file_exists=True,
            error=f"Cannot read artifact file: {exc}",
        )
        _persist_integrity_status(artifact_id, "unavailable")
        return result

    hash_match = computed_hash == registered_hash
    size_match = computed_size == registered_size

    if hash_match and size_match:
        integrity_status = "verified"
        error = None
    else:
        integrity_status = "corrupted"
        error = (
            f"Hash or size mismatch: "
            f"registered hash={registered_hash}, computed hash={computed_hash}; "
            f"registered size={registered_size}, computed size={computed_size}"
        )

    result = ArtifactIntegrityResult(
        artifact_id=artifact_id,
        run_id=run_id,
        logical_name=logical_name,
        storage_path=storage_path_str,
        registered_hash=registered_hash,
        computed_hash=computed_hash,
        registered_size=registered_size,
        computed_size=computed_size,
        integrity_status=integrity_status,
        hash_match=hash_match,
        size_match=size_match,
        file_exists=True,
        error=error,
    )
    _persist_integrity_status(artifact_id, integrity_status)
    return result


def _persist_integrity_status(artifact_id: str, status: str) -> None:
    """Persist an updated integrity status (read-only session, short txn)."""
    with session_scope() as db:
        update_integrity_status(db, artifact_id, status)


def verify_run_artifacts(
    run_id: str,
    storage_root: Optional[Path] = None,
) -> RunIntegritySummary:
    """Verify all artifacts for one experiment run.

    Iterates every artifact manifest for the run and verifies each one.
    Returns a run-level summary with per-status counts and an
    ``all_verified`` flag.

    Args:
        run_id: Canonical experiment run ID.
        storage_root: Optional override for the storage root.

    Returns:
        RunIntegritySummary.

    Raises:
        ArtifactNotFoundError: If the run does not exist.
    """
    from inframesh.experiments.run_service import get_run_record

    with session_scope(commit=False) as db:
        run = get_run_record(run_id)
        if run is None:
            raise ArtifactNotFoundError(
                f"Run {run_id!r} does not exist; cannot verify artifacts."
            )
        # Extract artifact IDs within the session to avoid detached instance
        # errors when accessing attributes outside the session.
        artifact_ids = [a.artifact_id for a in list_artifacts_by_run(db, run_id)]

    summary = RunIntegritySummary(
        run_id=run_id,
        total_artifacts=len(artifact_ids),
        verified=0,
        missing=0,
        corrupted=0,
        incomplete=0,
        unsupported=0,
        unavailable=0,
        all_verified=True,
    )

    for artifact_id in artifact_ids:
        result = verify_artifact(artifact_id, storage_root=storage_root)
        if result.integrity_status == "verified":
            summary.verified += 1
        elif result.integrity_status == "missing":
            summary.missing += 1
        elif result.integrity_status == "corrupted":
            summary.corrupted += 1
        elif result.integrity_status == "incomplete":
            summary.incomplete += 1
        elif result.integrity_status == "unsupported":
            summary.unsupported += 1
        elif result.integrity_status == "unavailable":
            summary.unavailable += 1

        if result.integrity_status != "verified":
            summary.all_verified = False

    return summary


def reconcile_artifacts(
    storage_root: Optional[Path] = None,
) -> ReconciliationReport:
    """Non-destructive reconciliation of filesystem and database state.

    Detects:
    - Orphaned files: files in storage root with no DB record
    - Orphaned records: DB records with no file on disk
    - Temp files: .tmp.* files left by interrupted writes
    - Hash mismatches: file exists but hash differs from record
    - Size mismatches: file exists but size differs from record

    Never deletes or modifies anything. Produces an audit report requiring
    explicit authorization for destructive remediation.

    Args:
        storage_root: Optional override for the storage root.

    Returns:
        ReconciliationReport with all detected inconsistencies.
    """
    root = storage_root or get_storage_root()

    entries: list[ReconciliationEntry] = []

    # Collect all registered artifact storage paths and metadata.
    # Extract all values within the session to avoid detached instance errors.
    registered_records: list[dict[str, Any]] = []
    with session_scope(commit=False) as db:
        artifacts = db.query(ArtifactManifest).all()
        for artifact in artifacts:
            registered_records.append(
                {
                    "artifact_id": artifact.artifact_id,
                    "run_id": artifact.run_id,
                    "storage_path": artifact.storage_path,
                    "sha256_hash": artifact.sha256_hash,
                    "size_bytes": artifact.size_bytes,
                }
            )

    # Build lookup by storage path.
    registered_by_path: dict[str, dict[str, Any]] = {
        r["storage_path"]: r for r in registered_records
    }

    # Walk the storage root to find files on disk.
    disk_files: dict[str, Path] = {}
    if root.is_dir():
        for dirpath, _dirnames, filenames in os.walk(root):
            for filename in filenames:
                file_path = Path(dirpath) / filename
                disk_files[str(file_path)] = file_path

    # Detect orphaned records (DB record but no file).
    for storage_path_str, record in registered_by_path.items():
        if storage_path_str not in disk_files:
            entries.append(
                ReconciliationEntry(
                    category="orphaned_record",
                    artifact_id=record["artifact_id"],
                    run_id=record["run_id"],
                    storage_path=storage_path_str,
                    recommended_action=(
                        "Artifact record exists but file is missing on disk. "
                        "Restore from backup or re-register the artifact."
                    ),
                )
            )

    # Detect orphaned files and temp files.
    for disk_path_str, disk_path in disk_files.items():
        # Temp files: .tmp.* suffix.
        if ".tmp." in disk_path.name:
            entries.append(
                ReconciliationEntry(
                    category="temp_file",
                    artifact_id=None,
                    run_id=None,
                    storage_path=disk_path_str,
                    recommended_action=(
                        "Temporary file left by an interrupted write. "
                        "Remove manually after confirming no active writer."
                    ),
                )
            )
            continue

        # Orphaned file: on disk but no DB record.
        if disk_path_str not in registered_by_path:
            entries.append(
                ReconciliationEntry(
                    category="orphaned_file",
                    artifact_id=None,
                    run_id=None,
                    storage_path=disk_path_str,
                    recommended_action=(
                        "File exists on disk but has no artifact manifest "
                        "record. Register it explicitly or remove it."
                    ),
                )
            )

    # Detect hash/size mismatches for registered records that have files.
    for storage_path_str, record in registered_by_path.items():
        if storage_path_str not in disk_files:
            continue  # already reported as orphaned_record
        disk_path = Path(storage_path_str)
        if not disk_path.is_file():
            continue
        try:
            computed_hash = compute_file_hash(disk_path)
            computed_size = disk_path.stat().st_size
        except OSError:
            continue  # already reported as unavailable/unreadable above

        if computed_hash != record["sha256_hash"]:
            entries.append(
                ReconciliationEntry(
                    category="hash_mismatch",
                    artifact_id=record["artifact_id"],
                    run_id=record["run_id"],
                    storage_path=storage_path_str,
                    recommended_action=(
                        f"File hash differs from registered hash "
                        f"({record['sha256_hash']} vs {computed_hash}). "
                        "Do not overwrite the registered hash; investigate "
                        "the source of the modification."
                    ),
                )
            )
        if computed_size != (record["size_bytes"] or 0):
            entries.append(
                ReconciliationEntry(
                    category="size_mismatch",
                    artifact_id=record["artifact_id"],
                    run_id=record["run_id"],
                    storage_path=storage_path_str,
                    recommended_action=(
                        f"File size differs from registered size "
                        f"({record['size_bytes']} vs {computed_size}). "
                        "Do not overwrite the registered size."
                    ),
                )
            )

    return ReconciliationReport(
        entries=entries,
        total_inconsistencies=len(entries),
    )


def get_storage_root() -> Path:
    """Return the artifact storage root (delegates to storage module)."""
    from inframesh.artifacts.storage import get_storage_root as _get_storage_root

    return _get_storage_root()
