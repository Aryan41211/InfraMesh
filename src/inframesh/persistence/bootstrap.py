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
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from inframesh.persistence.database import DATABASE_URL, engine

# Importing the models registers their tables on Base.metadata.
from inframesh.persistence.models import Base

logger = logging.getLogger(__name__)

# Repository root relative to src/inframesh/persistence/bootstrap.py.
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPOSITORY_ROOT / "alembic.ini"

# Tables required before the API can serve its read/write routes. Derived
# from the ORM metadata so a new model cannot silently be omitted.
REQUIRED_TABLES = frozenset(Base.metadata.tables)


def _alembic_config() -> Config:
    """Build an Alembic config pointing at the active database URL."""
    if not ALEMBIC_INI.is_file():
        raise FileNotFoundError(f"Alembic configuration not found: {ALEMBIC_INI}")
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", DATABASE_URL)
    return config


def upgrade_database() -> None:
    """Apply all pending Alembic migrations to the configured database.

    Raises:
        FileNotFoundError: If the Alembic configuration file is missing.
        alembic.util.exc.CommandError: If a migration fails.
        sqlalchemy.exc.SQLAlchemyError: If the database cannot be reached.

    Migration failures are deliberately propagated so API startup fails
    visibly instead of serving requests against an incomplete schema.
    """
    config = _alembic_config()

    logger.info("Applying Alembic migrations to the configured database")
    command.upgrade(config, "head")
    logger.info("Database schema is up to date")


def database_is_ready() -> bool:
    """Return whether schema, columns and Alembic revision are all current.

    Table presence alone is insufficient: a partially migrated or stale
    database can pass that check and fail at request time. This check is
    deliberately conservative and never raises for an unreachable database;
    the API translates ``False`` into a 503 readiness response.
    """
    expected_heads = frozenset(
        ScriptDirectory.from_config(_alembic_config()).get_heads()
    )
    try:
        with engine.connect() as connection:
            inspector = inspect(connection)
            existing_tables = set(inspector.get_table_names())
            if not REQUIRED_TABLES.issubset(existing_tables):
                return False
            if "alembic_version" not in existing_tables:
                return False

            for table_name in REQUIRED_TABLES:
                actual_columns = {
                    column["name"] for column in inspector.get_columns(table_name)
                }
                expected_columns = {
                    column.name for column in Base.metadata.tables[table_name].columns
                }
                if not expected_columns.issubset(actual_columns):
                    return False

            versions = {
                row[0]
                for row in connection.execute(
                    text("SELECT version_num FROM alembic_version")
                )
            }
            return versions == expected_heads
    except SQLAlchemyError:
        logger.exception("Database readiness check failed")
        return False
