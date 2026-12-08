"""Real-process restart persistence tests for canonical experiment runs (P11-R1).

Each test spawns a genuine Python subprocess with an isolated SQLite database.
The subprocess:

1. pre-migrates the database to the current Alembic head,
2. starts the API, submits a simulation run, and brings it to a terminal state,
3. cleanly stops the API (TestClient context exit),
4. simulates a process restart by dropping the in-memory ``_runs`` store,
5. starts the API again against the *same* database file,
6. retrieves the run from durable storage only.

This proves a run survives a real API restart and is retrievable from the
canonical ``experiment_runs`` table, not from in-memory state.

Successful and failed runs are both covered.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Probe script executed in a fresh subprocess. ``INFRAMESH_DATABASE_URL`` and
# ``PROBE_MODE`` are passed through the subprocess environment so that the
# inframesh database engine binds to the isolated temp DB before any
# inframesh module is imported.
PROBE_TEMPLATE = r'''
import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.api.routes.simulations import _adapters, _runs
from inframesh.persistence.bootstrap import upgrade_database

MODE = os.environ.get("PROBE_MODE", "success")
DB_URL = os.environ["INFRAMESH_DATABASE_URL"]

result = {"run_id": None, "status": None, "retrieved_after_restart": False,
          "canonical_retrieved_after_restart": False, "listed_after_restart": False,
          "error": None}


def main() -> None:
    # 1. Pre-migrate the isolated database to the current head.
    upgrade_database()

    run_id = None
    try:
        with TestClient(app) as client:
            if MODE == "success":
                resp = client.post(
                    "/api/v1/simulations/run",
                    params={"horizon_seconds": 600, "macro_step_seconds": 300},
                )
                assert resp.status_code == 200, resp.text
                body = resp.json()
                run_id = body["run_id"]
                status = body["status"]
                assert status == "completed", status

                # Retrieve while the first API instance is still alive
                # (may be served from in-memory _runs).
                g = client.get(f"/api/v1/simulations/{run_id}")
                assert g.status_code == 200, g.text
                assert g.json()["status"] == "completed"

                # Canonical record is readable while the first instance is up.
                c = client.get(f"/api/v1/experiments/{run_id}")
                assert c.status_code == 200, c.text
                assert c.json()["run_id"] == run_id
                assert c.json()["identity"]["execution_status"] == "completed"

            elif MODE == "failed":
                from inframesh.experiments.power_water.config import (  # noqa: E501
                    ExperimentConfig,
                )
                from inframesh.experiments.power_water.fixtures import (
                    build_water_network,
                )

                config = ExperimentConfig(
                    horizon_seconds=4 * 3600,
                    macro_step_seconds=3600,
                    outage_time_seconds=1 * 3600,
                    repair_time_seconds=3 * 3600,
                    seed=7,
                )
                water = build_water_network(config)

                def _failing_water_runner(*args, **kwargs):
                    raise RuntimeError("injected water solver failure")

                water.solver_runner = _failing_water_runner

                try:
                    _adapters["water"] = water
                    resp = client.post(
                        "/api/v1/simulations/run",
                        params={
                            "horizon_seconds": config.horizon_seconds,
                            "macro_step_seconds": config.macro_step_seconds,
                            "seed": config.seed,
                        },
                    )
                    assert resp.status_code == 400, resp.text
                    detail = resp.json()["detail"]
                    assert "run_id" in detail
                    run_id = detail["run_id"]
                    status = detail.get("status", "failed")
                finally:
                    _adapters.pop("water", None)

                assert run_id is not None
                assert status == "failed"

                # Retrieve the failed run while the first instance is up.
                g = client.get(f"/api/v1/simulations/{run_id}")
                assert g.status_code == 200, g.text
                assert g.json()["status"] == "failed"

                # Canonical record for a failed run remains inspectable.
                c = client.get(f"/api/v1/experiments/{run_id}")
                assert c.status_code == 200, c.text
                assert c.json()["identity"]["execution_status"] == "failed"
                assert c.json()["failure_category"] is not None
            else:
                raise ValueError(f"unknown PROBE_MODE {MODE!r}")

        result["run_id"] = run_id
        result["status"] = status

        # ---- Simulated process restart: drop in-memory state only. ----
        _runs.clear()
        _adapters.clear()

        # 2. Restart the API against the SAME database file.
        with TestClient(app) as client2:
            # The in-memory store is empty now, so this must be served from
            # durable storage.
            g2 = client2.get(f"/api/v1/simulations/{run_id}")
            assert g2.status_code == 200, g2.text
            assert g2.json()["run_id"] == run_id
            assert g2.json()["status"] == status
            result["retrieved_after_restart"] = True

            c2 = client2.get(f"/api/v1/experiments/{run_id}")
            assert c2.status_code == 200, c2.text
            assert c2.json()["run_id"] == run_id
            assert c2.json()["identity"]["execution_status"] == status
            result["canonical_retrieved_after_restart"] = True

            # Bounded canonical list must include the restarted run.
            l2 = client2.get("/api/v1/experiments/", params={"limit": 10})
            assert l2.status_code == 200, l2.text
            listed = l2.json()["items"]
            assert any(item["run_id"] == run_id for item in listed)
            assert l2.json()["limit"] == 10
            result["listed_after_restart"] = True

    except BaseException as exc:  # noqa: BLE001 - report all failures
        result["error"] = f"{type(exc).__name__}: {exc}"
        import traceback
        result["traceback"] = traceback.format_exc()

    print(json.dumps(result))
    sys.exit(1 if result.get("error") else 0)


main()
'''


def _run_probe(mode: str, tmp_path: Path) -> dict:
    """Write and run the probe script in a subprocess with an isolated DB."""
    db_path = tmp_path / f"restart_{mode}.db"
    env = dict(os.environ)
    env["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["PROBE_MODE"] = mode

    script = tmp_path / f"probe_{mode}.py"
    script.write_text(PROBE_TEMPLATE)

    completed = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"probe ({mode}) exited {completed.returncode}\n"
            f"stdout: {completed.stdout}\nstderr: {completed.stderr}"
        )
    return json.loads(completed.stdout)


def test_successful_run_survives_restart(tmp_path):
    """A completed run persists and is retrievable after a real restart."""
    result = _run_probe("success", tmp_path)
    assert result["status"] == "completed"
    assert result["retrieved_after_restart"] is True
    assert result["canonical_retrieved_after_restart"] is True
    assert result["listed_after_restart"] is True


def test_failed_run_survives_restart(tmp_path):
    """A failed run persists, stays inspectable, and is retrievable after a
    real restart."""
    result = _run_probe("failed", tmp_path)
    assert result["status"] == "failed"
    assert result["retrieved_after_restart"] is True
    assert result["canonical_retrieved_after_restart"] is True
    assert result["listed_after_restart"] is True
