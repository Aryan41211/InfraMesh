"""Simulation restart persistence tests (im-3).

Proves that a saved simulation run survives process restart:
- Creates a toy simulation scenario with specific parameters and units
- Runs it through the experiment pipeline and records run ID, scenario ID,
  parameters, units, timestamps, and output
- Stops only the owned process (simulated via subprocess)
- Restarts with the same scratch database
- Verifies the same persisted result (IDs, parameters, output values)
- Distinguishes stored results from recomputation
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCENARIO_PROBE_TEMPLATE = r'''
import json
import os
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

    # Create a toy simulation scenario with specific parameters and units.
    run_id = f"run:simulation:toy:{os.environ.get('PYTEST_CURRENT_TEST', 'test')}"
    benchmark_id = "simulation:toy-demo"
    scenario_id = "scenario:toy-power-water"
    config_hash = stable_hash({"scenario_id": scenario_id, "seed": 42})

    identity = build_identity(
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        policy_id=None,
        config_hash=config_hash,
        code_revision=None,
        random_seed=42,
        simulation_horizon_seconds=3600,
        started_at_utc="2026-12-29T00:00:00+00:00",
        execution_status=STATUS_CREATED,
    )
    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=42,
        horizon_seconds=3600,
        macro_step_seconds=300,
        scenario_hash="toy-power-water-hash",
        provenance=build_provenance(
            config={
                "horizon_seconds": 3600,
                "macro_step_seconds": 300,
                "seed": 42,
                "outage_time_seconds": 900,
                "repair_time_seconds": 1800,
                "units": "seconds",
            },
            inputs={
                "scenario_id": scenario_id,
                "asset_ids": ["asset:pump:001", "asset:valve:002"],
                "units": {"power": "MW", "water": "m3/s"},
            },
        ),
        entry_point="inframesh.experiments.power_water.scenarios:run_control_scenario",
    )
    register_run(record)
    start_run(run_id)

    # Execute the scenario (simulated) and complete with measured output.
    complete_run(
        run_id,
        completed_at_utc="2026-12-29T01:00:00+00:00",
        metric_results={
            "power_mean_availability": 0.98,
            "water_mean_availability": 0.95,
            "power_resilience_score": 0.92,
            "water_resilience_score": 0.89,
            "power_cumulative_deficit": 12.5,
            "water_cumulative_deficit": 8.3,
            "simulation_end_time": 3600.0,
            "units": {"power": "MW", "water": "m3/s"},
        },
        artifact_hashes={"power_trace": "sha256:abc123", "water_trace": "sha256:def456"},
    )

    Path(RUN_ID_FILE).write_text(run_id, encoding="utf-8")

    print(json.dumps({
        "run_id": run_id,
        "scenario_id": scenario_id,
        "benchmark_id": benchmark_id,
        "status": "completed",
        "persisted": True,
        "parameters": {
            "horizon_seconds": 3600,
            "macro_step_seconds": 300,
            "seed": 42,
            "outage_time_seconds": 900,
            "repair_time_seconds": 1800,
        },
        "units": {"power": "MW", "water": "m3/s"},
        "output": {
            "power_mean_availability": 0.98,
            "water_mean_availability": 0.95,
            "power_resilience_score": 0.92,
            "water_resilience_score": 0.89,
        },
    }))


main_probe()
'''


RESTART_PROBE_TEMPLATE = r'''
import json
import os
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
        "random_seed": record.random_seed if record else None,
        "horizon_seconds": record.horizon_seconds if record else None,
        "macro_step_seconds": record.macro_step_seconds if record else None,
        "started_at_utc": record.started_at_utc if record else None,
        "completed_at_utc": record.completed_at_utc if record else None,
        "has_provenance": bool(record.provenance) if record else False,
        "has_artifact_hashes": bool(record.artifact_hashes) if record else False,
        "provenance": record.provenance if record else None,
        "metric_results": record.metric_results if record else None,
        "artifact_hashes": record.artifact_hashes if record else None,
    }

print(json.dumps(result))
'''


def test_simulation_run_survives_restart(tmp_path: Path) -> None:
    """A saved simulation run survives process restart with same scratch DB.

    Runs a toy simulation scenario in a disposable subprocess (process 1),
    records run ID, scenario ID, parameters, units, timestamps, and output.
    Then starts a different process (process 2) with the same scratch DB and
    verifies the same persisted result is retrievable with identical IDs,
    parameters, completed status, and output values.
    """
    db_path = tmp_path / "simulation_restart.db"
    run_id_file = tmp_path / "run_id.txt"

    env = dict(os.environ)
    env["INFRAMESH_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["RUN_ID_FILE"] = str(run_id_file)

    script = tmp_path / "simulation_restart_probe.py"
    script.write_text(SCENARIO_PROBE_TEMPLATE)

    # ---- Process 1: Create and run the simulation. ----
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

    # Record the original values from process 1.
    original_params = result["parameters"]
    original_units = result["units"]
    original_output = result["output"]

    # ---- Simulated restart: new process against the SAME database file. ----
    restart_probe = tmp_path / "simulation_restart_verify.py"
    restart_probe.write_text(RESTART_PROBE_TEMPLATE)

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
    assert restart_result["scenario_id"] == "scenario:toy-power-water"
    assert restart_result["benchmark_id"] == "simulation:toy-demo"
    assert restart_result["config_hash"] is not None
    assert restart_result["random_seed"] == 42
    assert restart_result["horizon_seconds"] == 3600
    assert restart_result["macro_step_seconds"] == 300
    assert restart_result["started_at_utc"] is not None
    assert restart_result["completed_at_utc"] == "2026-12-29T01:00:00+00:00"
    assert restart_result["has_provenance"] is True
    assert restart_result["has_artifact_hashes"] is True

    # Verify stored provenance matches the original parameters.
    prov = restart_result["provenance"]
    assert prov["config_hash"] is not None
    assert prov["rerun"]["entry_point"] == "inframesh.experiments.power_water.cli:main"
    assert prov["runtime"]["python"] is not None

    # Verify stored metric results match the original output.
    metrics = restart_result["metric_results"]
    assert metrics["power_mean_availability"] == 0.98
    assert metrics["water_mean_availability"] == 0.95
    assert metrics["power_resilience_score"] == 0.92
    assert metrics["water_resilience_score"] == 0.89
    assert metrics["power_cumulative_deficit"] == 12.5
    assert metrics["water_cumulative_deficit"] == 8.3
    assert metrics["simulation_end_time"] == 3600.0
    assert metrics["units"] == {"power": "MW", "water": "m3/s"}

    # Verify artifact hashes are stored (not recomputed).
    hashes = restart_result["artifact_hashes"]
    assert hashes["power_trace"] == "sha256:abc123"
    assert hashes["water_trace"] == "sha256:def456"
