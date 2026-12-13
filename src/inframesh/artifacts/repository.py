"""Artifact registry repository layer for P11-R3.

Provides CRUD operations for the ``artifact_manifest`` table. All operations
use a SQLAlchemy session and deliberately do not commit: the caller owns the
transaction boundary through ``inframesh.persistence.database.session_scope``.

The repository is deliberately thin: it maps between the canonical
artifact dictionaries and the SQLAlchemy models without adding business
logic. The service layer retains responsibility for validation, error
formatting and business rules.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from inframesh.persistence.database import SessionLocal
from inframesh.persistence.models import ArtifactManifest


def get_session() -> Session:
    """Return a new SQLAlchemy session. Callers must close it."""
    return SessionLocal()


def create_artifact(
    db: Session, artifact_data: dict[str, Any]
) -> ArtifactManifest:
    """Create and persist a new artifact manifest record.

    The caller owns the transaction boundary; this function flushes only.

    Raises:
        sqlalchemy.exc.IntegrityError: if the ``(run_id, logical_name)``
            uniqueness constraint is violated (i.e. the same logical name
            is already registered for the same run).
    """
    artifact = ArtifactManifest(**artifact_data)
    db.add(artifact)
    db.flush()
    db.refresh(artifact)
    return artifact


def get_artifact(db: Session, artifact_id: str) -> Optional[ArtifactManifest]:
    """Retrieve an artifact manifest by stable ``artifact_id``."""
    return (
        db.query(ArtifactManifest)
        .filter(ArtifactManifest.artifact_id == artifact_id)
        .first()
    )


def get_artifact_by_run_and_name(
    db: Session, run_id: str, logical_name: str
) -> Optional[ArtifactManifest]:
    """Retrieve an artifact manifest by run ID and logical name.

    Used to enforce the no-overwrite rule: if a record already exists for
    the same ``(run_id, logical_name)`` pair, registration must be rejected.
    """
    return (
        db.query(ArtifactManifest)
        .filter(
            ArtifactManifest.run_id == run_id,
            ArtifactManifest.logical_name == logical_name,
        )
        .first()
    )


def list_artifacts_by_run(
    db: Session, run_id: str
) -> list[ArtifactManifest]:
    """List all artifact manifests for one experiment run, ordered by
    creation time newest-first."""
    return (
        db.query(ArtifactManifest)
        .filter(ArtifactManifest.run_id == run_id)
        .order_by(ArtifactManifest.created_at_utc.desc())
        .all()
    )


def list_artifacts_by_campaign(
    db: Session, campaign_id: str
) -> list[ArtifactManifest]:
    """List all artifact manifests for one campaign, ordered by
    creation time newest-first."""
    return (
        db.query(ArtifactManifest)
        .filter(ArtifactManifest.campaign_id == campaign_id)
        .order_by(ArtifactManifest.created_at_utc.desc())
        .all()
    )


def update_integrity_status(
    db: Session,
    artifact_id: str,
    integrity_status: str,
) -> Optional[ArtifactManifest]:
    """Update the integrity status of an existing artifact manifest.

    Only the ``integrity_status`` field may be updated. All other fields
    are immutable after registration.

    Returns ``None`` when the artifact does not exist.
    """
    artifact = get_artifact(db, artifact_id)
    if artifact is None:
        return None
    artifact.integrity_status = integrity_status
    db.flush()
    db.refresh(artifact)
    return artifact


def count_artifacts_by_run(
    db: Session, run_id: str
) -> int:
    """Return the number of artifact manifests for one experiment run."""
    return (
        db.query(ArtifactManifest)
        .filter(ArtifactManifest.run_id == run_id)
        .count()
    )


def count_artifacts_by_campaign(
    db: Session, campaign_id: str
) -> int:
    """Return the number of artifact manifests for one campaign."""
    return (
        db.query(ArtifactManifest)
        .filter(ArtifactManifest.campaign_id == campaign_id)
        .count()
    )
