"""Clean-install database bootstrap tests.

These tests run in fresh subprocesses so each gets a new ``INFRAMESH_DATABASE_URL``
before the application modules are imported. No migration is run manually: the
code under test must create the schema from an empty database file.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPOSITORY_ROOT / "src"


def run_with_clean_database(tmp_path: Path, name: str, script: str) -> str:
    """Run ``script`` against a brand-new isolated SQLite database."""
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


def test_bootstrap_creates_schema_from_empty_database(tmp_path: Path) -> None:
    """upgrade_database() applies all revisions and is safe to repeat."""
    output = run_with_clean_database(
        tmp_path,
        "bootstrap.db",
        """
import sqlite3

from inframesh.persistence.bootstrap import upgrade_database
from inframesh.persistence.database import DATABASE_URL

upgrade_database()
upgrade_database()

path = DATABASE_URL.removeprefix("sqlite:///")
connection = sqlite3.connect(path)
tables = {
    row[0]
    for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    )
}
connection.close()

required = {"adapters", "assets", "scenarios", "simulation_runs", "alembic_version"}
assert required <= tables, tables
print("BOOTSTRAP_OK")
""",
    )

    assert "BOOTSTRAP_OK" in output


def test_api_startup_bootstraps_clean_database(tmp_path: Path) -> None:
    """The FastAPI lifespan prepares a new database without manual migration."""
    output = run_with_clean_database(
        tmp_path,
        "startup.db",
        """
from fastapi.testclient import TestClient

from inframesh.api.main import app

with TestClient(app) as client:
    health = client.get("/health")
    ready = client.get("/ready")
    assets = client.get("/api/v1/assets/")

assert health.status_code == 200, health.text
assert ready.status_code == 200, ready.text
assert ready.json() == {"status": "ready"}
assert assets.status_code == 200, assets.text
print("STARTUP_OK")
""",
    )

    assert "STARTUP_OK" in output
