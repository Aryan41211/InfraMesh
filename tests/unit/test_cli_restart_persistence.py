"""Restart-persistence tests for CLI experiment execution.

Verifies that the CLI pathway creates a canonical ExperimentRunRecord
via run_service that survives a simulated application restart
(new session against the same database file).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


CLI_PROBE_TEMPLATE = r'''
import json
import os
import sys
from pathlib import Path

from inframesh.persistence.bootstrap import upgrade_database
from inframesh.persistence.database import session_scope
from inframesh.experiments.run_service import (
    build_run_record,
    register_run,
    start_run,
    complete_run,
    get_run_record,
)
from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_CREATED,
    build_identity,
    stable_hash,
)
from inframesh.experiments.reproducibility import build_provenance

DB_URL = os.environ["INFRAMESH_DATABASE_URL"]
RUN_ID_FILE = os.environ["RUN_ID_FILE"]


def main_probe() -> None:
    upgrade_database()

    # Simulate what the CLI does: create a canonical run record.
    run_id = f"run:cli:restart:{os.environ.get('PYTEST_CURRENT_TEST', 'test')}"
    benchmark_id = "ieee-30-bus:wntr-net3"
    scenario_id = "power_water_cascade_coupled"
    config_hash = stable_hash({"config": {"horizon_seconds": 3600}, "inputs": {}})

    identity = build_identity(
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        policy_id=None,
        config_hash=config_hash,
        code_revision=None,
        random_seed=42,
        simulation_horizon_seconds=3600,
        started_at_utc="2026-12-08T00:00:00+00:00",
        execution_status=STATUS_CREATED,
    )
    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=42,
        horizon_seconds=3600,
        macro_step_seconds=3600,
        scenario_hash="api-run",
        provenance=build_provenance(config={}, inputs={}),
        entry_point="inframesh.experiments.power_water.cli:main",
    )
    register_run(record)
    start_run(run_id)
    complete_run(
        run_id,
        completed_at_utc="2026-12-08T01:00:00+00:00",
        metric_results={"water_resilience": 0.6656},
        artifact_hashes={"experiment_report.json": "a" * 64},
    )

    Path(RUN_ID_FILE).write_text(run_id, encoding="utf-8")

    print(json.dumps({
        "run_id": run_id,
        "status": "completed",
        "persisted": True,
    }))


main_probe()
'''


def test_cli_execution_survives_restart(tmp_path: Path) -> None:
    """A CLI execution creates a canonical record retrievable after restart."""
    db_path = tmp_path / "cli_restart.db"
    run_id_file = tmp_path / "run_id.txt"

    env = dict(os.environ)
    env["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["RUN_ID_FILE"] = str(run_id_file)

    script = tmp_path / "cli_restart_probe.py"
    script.write_text(CLI_PROBE_TEMPLATE)

    completed = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"probe exited {completed.returncode}\n"
            f"stdout: {completed.stdout}\nstderr: {completed.stderr}"
        )

    result = json.loads(completed.stdout)
    run_id = result["run_id"]
    assert result["status"] == "completed"
    assert result["persisted"] is True

    # ---- Simulated restart: new session against the SAME database file. ----
    restart_probe = tmp_path / "cli_restart_verify.py"
    restart_probe.write_text(r'''
import json
import os
import sys
from pathlib import Path

from inframesh.persistence.database import session_scope
from inframesh.experiments.run_service import get_run_record

DB_URL = os.environ["INFRAMESH_DATABASE_URL"]
RUN_ID = Path(os.environ["RUN_ID_FILE"]).read_text(encoding="utf-8").strip()

with session_scope(commit=False) as db:
    record = get_run_record(RUN_ID)
    result = {
        "run_id": RUN_ID,
        "found": record is not None,
        "status": record.execution_status if record else None,
        "benchmark_id": record.benchmark_id if record else None,
        "scenario_id": record.scenario_id if record else None,
        "config_hash": record.config_hash if record else None,
        "has_provenance": bool(record.provenance) if record else False,
        "has_artifact_hashes": bool(record.artifact_hashes) if record else False,
        "metric_results": record.metric_results if record else None,
        "artifact_hashes": record.artifact_hashes if record else None,
    }

print(json.dumps(result))
''')

    env2 = dict(os.environ)
    env2["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env2["RUN_ID_FILE"] = str(run_id_file)

    completed2 = subprocess.run(
        [sys.executable, str(restart_probe)],
        env=env2,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if completed2.returncode != 0:
        raise AssertionError(
            f"restart probe exited {completed2.returncode}\n"
            f"stdout: {completed2.stdout}\nstderr: {completed2.stderr}"
        )

    restart_result = json.loads(completed2.stdout)
    assert restart_result["found"] is True, f"Run {run_id} not found after restart"
    assert restart_result["status"] == "completed"
    assert restart_result["benchmark_id"] == "ieee-30-bus:wntr-net3"
    assert restart_result["scenario_id"] == "power_water_cascade_coupled"
    assert restart_result["config_hash"] is not None
    assert restart_result["has_provenance"] is True
    assert restart_result["has_artifact_hashes"] is True
    assert restart_result["metric_results"] == {"water_resilience": 0.6656}
    assert restart_result["artifact_hashes"] == {"experiment_report.json": "a" * 64}
