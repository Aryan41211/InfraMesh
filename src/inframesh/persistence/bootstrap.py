"""Alembic-backed database bootstrap helpers.

Alembic is the single authoritative schema mechanism for InfraMesh. This
module exposes a small programmatic entry point so the API can bring a new
installation up to the latest revision at startup without relying on a manual
``alembic upgrade head`` step or a competing ``create_all`` code path.
"""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from inframesh.persistence.database import DATABASE_URL, engine

logger = logging.getLogger(__name__)

# Repository root relative to src/inframesh/persistence/bootstrap.py.
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPOSITORY_ROOT / "alembic.ini"

# Tables required before the API can serve its read/write routes.
REQUIRED_TABLES = frozenset(
    {"adapters", "assets", "scenarios", "simulation_runs"}
)


def upgrade_database() -> None:
    """Apply all pending Alembic migrations to the configured database.

    Raises:
        FileNotFoundError: If the Alembic configuration file is missing.
        alembic.util.exc.CommandError: If a migration fails.
        sqlalchemy.exc.SQLAlchemyError: If the database cannot be reached.

    Migration failures are deliberately propagated so API startup fails
    visibly instead of serving requests against an incomplete schema.
    """
    if not ALEMBIC_INI.is_file():
        raise FileNotFoundError(f"Alembic configuration not found: {ALEMBIC_INI}")

    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", DATABASE_URL)

    logger.info("Applying Alembic migrations to the configured database")
    command.upgrade(config, "head")
    logger.info("Database schema is up to date")


def database_is_ready() -> bool:
    """Return whether every table required by the API exists."""
    with engine.connect() as connection:
        existing_tables = set(inspect(connection).get_table_names())
    return REQUIRED_TABLES.issubset(existing_tables)
