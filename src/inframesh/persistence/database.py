"""Database engine and session management for durable persistence.

Uses SQLite as the prototype storage backend (ADR-008). The database URL is
configurable via the ``INFRAMESH_DATABASE_URL`` environment variable; the
default is a file-based SQLite database next to the repository root.

Run metadata and manifest hashes are persisted so that a simulation run
survives an API restart. Large solver output files remain in the existing
file-based artifact structure; the database stores references only.

Schema changes are applied exclusively by Alembic through
``inframesh.persistence.bootstrap``; this module intentionally does not call
``Base.metadata.create_all``.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Generator, Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.environ.get("INFRAMESH_DATABASE_URL", "sqlite:///./inframesh.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session and ensure it is closed after use.

    Kept for FastAPI dependency-injection consumers. Routes that open their
    own session should use :func:`session_scope` instead so the transaction
    boundary is explicit.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope(*, commit: bool = True) -> Iterator[Session]:
    """Own one database transaction and always close the session.

    Args:
        commit: Commit on clean exit. ``False`` is for read-only units of
            work and rolls back instead.

    Any exception from the caller rolls the transaction back before being
    re-raised. Repository functions only flush; this helper is the single
    commit boundary for API routes.
    """
    db = SessionLocal()
    try:
        yield db
        if commit:
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
