"""Restart-persistence tests for recovery API execution.

Verifies that recovery scheduling and policy-comparison executions create
canonical ExperimentRunRecords that survive a simulated application restart.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


SCHEDULE_PROBE_TEMPLATE = r'''
import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.persistence.bootstrap import upgrade_database
from inframesh.persistence.database import session_scope
from inframesh.experiments.run_service import get_run_record

DB_URL = os.environ["INFRAMESH_DATABASE_URL"]
RUN_ID_FILE = os.environ["RUN_ID_FILE"]


def main_probe() -> None:
    upgrade_database()

    client = TestClient(app)

    payload = {
        "tasks": [
            {
                "task_id": "task:line_12_repair",
                "asset_id": "asset:pandapower:line:idx:12",
                "required_skill": "electrical",
                "duration_hours": 4.0,
                "precedence_tasks": [],
                "asset_criticality": 0.9,
                "failure_time_hours": 6.0,
            },
            {
                "task_id": "task:pump_335_restart",
                "asset_id": "asset:wntr:pump:335",
                "required_skill": "water",
                "duration_hours": 2.0,
                "precedence_tasks": ["task:line_12_repair"],
                "asset_criticality": 0.8,
                "failure_time_hours": 6.0,
            },
        ],
        "resources": [
            {
                "resource_id": "crew:elec_1",
                "skill": {"name": "electrical", "proficiency": 1.0},
                "quantity": 1,
                "depot_id": "depot:main",
            },
            {
                "resource_id": "crew:water_1",
                "skill": {"name": "water", "proficiency": 1.0},
                "quantity": 1,
                "depot_id": "depot:main",
            },
        ],
        "policy": "fifo",
        "depot_distances_km": {"depot:main": {"depot:main": 0.0}},
    }

    response = client.post("/api/v1/recovery/schedule", json=payload)
    assert response.status_code == 200, f"Schedule failed: {response.text}"
    data = response.json()
    run_id = data["run_id"]

    Path(RUN_ID_FILE).write_text(run_id, encoding="utf-8")

    # Verify the record exists while the first session is alive.
    with session_scope(commit=False) as db:
        record = get_run_record(run_id)
        assert record is not None, f"Run {run_id} not found after recovery schedule"
        assert record.execution_status == "completed"

    print(json.dumps({
        "run_id": run_id,
        "status": "completed",
        "persisted": True,
        "makespan_hours": data["makespan_hours"],
    }))


main_probe()
'''

COMPARE_PROBE_TEMPLATE = r'''
import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.persistence.bootstrap import upgrade_database
from inframesh.persistence.database import session_scope
from inframesh.experiments.run_service import get_run_record

DB_URL = os.environ["INFRAMESH_DATABASE_URL"]
RUN_ID_FILES = os.environ["RUN_ID_FILES"]  # JSON-encoded dict of policy->file


def main_probe() -> None:
    upgrade_database()

    client = TestClient(app)

    payload = {
        "tasks": [
            {
                "task_id": "task:line_12_repair",
                "asset_id": "asset:pandapower:line:idx:12",
                "required_skill": "electrical",
                "duration_hours": 4.0,
                "precedence_tasks": [],
                "asset_criticality": 0.9,
                "failure_time_hours": 6.0,
            },
            {
                "task_id": "task:pump_335_restart",
                "asset_id": "asset:wntr:pump:335",
                "required_skill": "water",
                "duration_hours": 2.0,
                "precedence_tasks": ["task:line_12_repair"],
                "asset_criticality": 0.8,
                "failure_time_hours": 6.0,
            },
        ],
        "resources": [
            {
                "resource_id": "crew:elec_1",
                "skill": {"name": "electrical", "proficiency": 1.0},
                "quantity": 1,
                "depot_id": "depot:main",
            },
            {
                "resource_id": "crew:water_1",
                "skill": {"name": "water", "proficiency": 1.0},
                "quantity": 1,
                "depot_id": "depot:main",
            },
        ],
        "policies": ["fifo", "shortest_duration", "criticality_first"],
        "depot_distances_km": {"depot:main": {"depot:main": 0.0}},
    }

    response = client.post("/api/v1/recovery/compare", json=payload)
    assert response.status_code == 200, f"Compare failed: {response.text}"
    data = response.json()
    assert "policies" in data

    run_id_files = json.loads(RUN_ID_FILES)

    # Verify each policy run has a canonical record and write run_ids to files.
    with session_scope(commit=False) as db:
        for policy_name, file_path in run_id_files.items():
            result = data["policies"][policy_name]
            run_id = result["run_id"]
            Path(file_path).write_text(run_id, encoding="utf-8")
            record = get_run_record(run_id)
            assert record is not None, f"Run {run_id} not found after recovery compare"
            assert record.execution_status == "completed"

    print(json.dumps({
        "run_ids": list(run_id_files.values()),
        "status": "completed",
        "persisted": True,
    }))


main_probe()
'''


def test_recovery_schedule_survives_restart(tmp_path: Path) -> None:
    """A recovery schedule execution creates a canonical record retrievable after restart."""
    db_path = tmp_path / "recovery_restart.db"
    run_id_file = tmp_path / "run_id.txt"

    env = dict(os.environ)
    env["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["RUN_ID_FILE"] = str(run_id_file)

    script = tmp_path / "recovery_schedule_restart_probe.py"
    script.write_text(SCHEDULE_PROBE_TEMPLATE)

    completed = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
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
    restart_probe = tmp_path / "recovery_schedule_restart_verify.py"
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
        "campaign_id": record.campaign_id if record else None,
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
        timeout=300,
    )
    if completed2.returncode != 0:
        raise AssertionError(
            f"restart probe exited {completed2.returncode}\n"
            f"stdout: {completed2.stdout}\nstderr: {completed2.stderr}"
        )

    restart_result = json.loads(completed2.stdout)
    assert restart_result["found"] is True, f"Run {run_id} not found after restart"
    assert restart_result["status"] == "completed"
    assert restart_result["benchmark_id"] == "api:recovery"
    assert restart_result["scenario_id"] == "recovery:fifo"
    assert restart_result["config_hash"] is not None
    assert restart_result["has_provenance"] is True


def test_recovery_compare_survives_restart(tmp_path: Path) -> None:
    """Recovery policy comparison creates canonical records retrievable after restart."""
    db_path = tmp_path / "recovery_compare_restart.db"
    run_id_files = {
        "fifo": str(tmp_path / "run_id_fifo.txt"),
        "shortest_duration": str(tmp_path / "run_id_sd.txt"),
        "criticality_first": str(tmp_path / "run_id_cf.txt"),
    }

    env = dict(os.environ)
    env["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["RUN_ID_FILES"] = json.dumps(run_id_files)

    script = tmp_path / "recovery_compare_restart_probe.py"
    script.write_text(COMPARE_PROBE_TEMPLATE)

    completed = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"probe exited {completed.returncode}\n"
            f"stdout: {completed.stdout}\nstderr: {completed.stderr}"
        )

    result = json.loads(completed.stdout)
    assert result["status"] == "completed"
    assert result["persisted"] is True

    # ---- Simulated restart: verify each policy run is retrievable. ----
    for policy_name, file_path in run_id_files.items():
        run_id = Path(file_path).read_text(encoding="utf-8").strip()

        verify_probe = tmp_path / f"recovery_compare_restart_verify_{policy_name}.py"
        verify_probe.write_text(r'''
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
        "campaign_id": record.campaign_id if record else None,
    }

print(json.dumps(result))
''')

        env2 = dict(os.environ)
        env2["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        env2["RUN_ID_FILE"] = file_path

        completed2 = subprocess.run(
            [sys.executable, str(verify_probe)],
            env=env2,
            capture_output=True,
            text=True,
            timeout=300,
        )
        if completed2.returncode != 0:
            raise AssertionError(
                f"verify probe for {policy_name} exited {completed2.returncode}\n"
                f"stdout: {completed2.stdout}\nstderr: {completed2.stderr}"
            )

        verify_result = json.loads(completed2.stdout)
        assert verify_result["found"] is True, f"Run {run_id} not found after restart"
        assert verify_result["status"] == "completed"
        assert verify_result["campaign_id"] is not None
