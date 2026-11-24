"""Readiness checks must verify schema revision and required columns."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPOSITORY_ROOT / "src"


def _run_isolated(tmp_path: Path, name: str, script: str) -> str:
    database_path = tmp_path / name
    env = os.environ.copy()
    env["INFRAMESH_DATABASE_URL"] = "sqlite:///" + database_path.as_posix()
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(SRC_DIR)
        if not existing_pythonpath
        else os.pathsep.join([str(SRC_DIR), existing_pythonpath])
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPOSITORY_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_readiness_accepts_current_head(tmp_path: Path) -> None:
    """A migrated database at the Alembic head is ready."""
    output = _run_isolated(
        tmp_path,
        "ready.db",
        """
from inframesh.persistence.bootstrap import database_is_ready, upgrade_database

upgrade_database()
assert database_is_ready() is True
print('READY_OK')
""",
    )
    assert "READY_OK" in output


def test_readiness_rejects_stale_revision(tmp_path: Path) -> None:
    """A database on an unknown revision is not ready."""
    output = _run_isolated(
        tmp_path,
        "stale.db",
        """
import sqlite3

from inframesh.persistence.bootstrap import database_is_ready, upgrade_database
from inframesh.persistence.database import DATABASE_URL

upgrade_database()
path = DATABASE_URL.removeprefix('sqlite:///')
connection = sqlite3.connect(path)
connection.execute(
    "UPDATE alembic_version SET version_num = 'not-a-real-revision'"
)
connection.commit()
connection.close()
assert database_is_ready() is False
print('STALE_REJECTED')
""",
    )
    assert "STALE_REJECTED" in output


def test_readiness_rejects_missing_column(tmp_path: Path) -> None:
    """A database missing a required column is not ready even at head."""
    output = _run_isolated(
        tmp_path,
        "missing-column.db",
        """
import sqlite3

from inframesh.persistence.bootstrap import database_is_ready, upgrade_database
from inframesh.persistence.database import DATABASE_URL

upgrade_database()
path = DATABASE_URL.removeprefix('sqlite:///')
connection = sqlite3.connect(path)
connection.execute('ALTER TABLE assets DROP COLUMN properties')
connection.commit()
connection.close()
assert database_is_ready() is False
print('MISSING_COLUMN_REJECTED')
""",
    )
    assert "MISSING_COLUMN_REJECTED" in output
