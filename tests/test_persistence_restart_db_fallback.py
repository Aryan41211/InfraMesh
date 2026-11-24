"""Process-restart evidence using the durable database, not the memory cache."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPOSITORY_ROOT / "src"


def test_run_survives_in_memory_state_loss(tmp_path: Path) -> None:
    """A run is retrievable from SQLite after the in-memory stores are reset."""
    database_path = tmp_path / "restart.db"
    env = os.environ.copy()
    env["INFRAMESH_DATABASE_URL"] = "sqlite:///" + database_path.as_posix()
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(SRC_DIR)
        if not existing_pythonpath
        else os.pathsep.join([str(SRC_DIR), existing_pythonpath])
    )

    script = """
from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.api.routes.simulations import _adapters, _runs

with TestClient(app) as client:
    registered = client.post('/api/v1/simulations/adapters/power')
    assert registered.status_code == 200, registered.text

    created = client.post(
        '/api/v1/simulations/run',
        params={'horizon_seconds': 600, 'macro_step_seconds': 300, 'seed': 42},
    )
    assert created.status_code == 200, created.text
    payload = created.json()
    run_id = payload['run_id']
    manifest_hash = payload['manifest_hash']
    status = payload['status']

    detail = client.get(f'/api/v1/simulations/{run_id}')
    assert detail.status_code == 200, detail.text
    assert detail.json()['manifest']['manifest_hash'] == manifest_hash

# Simulate a fresh process: the database survives, the runtime caches do not.
_runs.clear()
_adapters.clear()

with TestClient(app) as restarted:
    detail = restarted.get(f'/api/v1/simulations/{run_id}')
    assert detail.status_code == 200, detail.text
    restored = detail.json()
    assert restored['run_id'] == run_id
    assert restored['status'] == status
    assert restored['manifest']['manifest_hash'] == manifest_hash

    listed = restarted.get('/api/v1/simulations/')
    assert listed.status_code == 200, listed.text
    assert any(item['run_id'] == run_id for item in listed.json())

    conditions = restarted.get(f'/api/v1/simulations/{run_id}/conditions')
    assert conditions.status_code == 200, conditions.text

print('DB_FALLBACK_OK')
"""

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPOSITORY_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "DB_FALLBACK_OK" in result.stdout
