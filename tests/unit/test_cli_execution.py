"""CLI execution tests — verify canonical experiment run records for CLI entry points.

These tests exercise the power->water cascade CLI and uncertainty subcommand,
confirming that each execution creates one canonical ExperimentRunRecord via
the shared experiment execution service.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from inframesh.experiments.power_water import cli
from inframesh.experiments.power_water.config import ExperimentConfig


def _mock_result() -> SimpleNamespace:
    """Build a lightweight experiment result for artefact tests."""
    mode = SimpleNamespace(
        power=SimpleNamespace(
            mean_availability=1.0,
            resilience_score=1.0,
            cumulative_deficit=0.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=1.0,
            resilience_score=1.0,
            cumulative_deficit=0.0,
            t90_seconds=None,
        ),
        water_curve=SimpleNamespace(points=[]),
        manifest_hash="hash",
    )
    return SimpleNamespace(
        config=ExperimentConfig(
            horizon_seconds=7200,  # 2 hours
            macro_step_seconds=3600,
            outage_time_seconds=3600,  # 1 hour
            repair_time_seconds=5400,  # 1.5 hours
            seed=42,
            output_dir="/tmp",
        ),
        isolated=mode,
        coupled=mode,
        water_additional_deficit=1.0,
        water_resilience_loss=0.1,
        cascade_summary="test cascade",
    )


def test_successful_cli_execution_creates_canonical_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Successful CLI execution creates exactly one canonical run record."""
    monkeypatch.setattr(cli, "run_experiment", lambda config: _mock_result())

    register_calls: list = []
    start_calls: list = []
    complete_calls: list = []

    def capture_register(record):
        register_calls.append(record)
        return record

    def capture_start(run_id):
        start_calls.append(run_id)
        return None

    def capture_complete(run_id, **kwargs):
        complete_calls.append((run_id, kwargs))
        return None

    monkeypatch.setattr(cli, "register_run", capture_register)
    monkeypatch.setattr(cli, "start_run", capture_start)
    monkeypatch.setattr(cli, "complete_run", capture_complete)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)

    exit_code = cli.main(["--output", str(tmp_path)])

    assert exit_code == 0
    assert len(register_calls) == 1
    assert len(start_calls) == 1
    assert len(complete_calls) == 1

    record = register_calls[0]
    assert record.run_id.startswith("run:cli:")
    assert record.benchmark_id == "ieee-30-bus:wntr-net3"
    assert record.scenario_id == "power_water_cascade_coupled"
    assert record.random_seed == 42
    assert record.horizon_seconds > 0
    assert record.execution_status == "created"


def test_cli_output_includes_run_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """CLI prints the stable run ID in its output."""
    monkeypatch.setattr(cli, "run_experiment", lambda config: _mock_result())
    monkeypatch.setattr(cli, "register_run", lambda record: None)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)

    exit_code = cli.main(["--output", str(tmp_path)])

    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Run ID:" in captured.out
    # The run ID follows the "Run ID:" label
    for line in captured.out.splitlines():
        if line.startswith("Run ID:"):
            run_id = line.split("Run ID:", 1)[1].strip()
            assert run_id.startswith("run:cli:")
            break
    else:
        pytest.fail("CLI output does not contain 'Run ID:'")


def test_failed_cli_execution_preserves_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed CLI execution preserves the canonical run record with failure info."""

    def failing_run(config):
        raise RuntimeError("injected solver failure")

    monkeypatch.setattr(cli, "run_experiment", failing_run)

    register_calls: list = []
    fail_calls: list = []

    def capture_register(record):
        register_calls.append(record)
        return record

    def capture_fail(run_id, **kwargs):
        fail_calls.append((run_id, kwargs))
        return None

    monkeypatch.setattr(cli, "register_run", capture_register)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", capture_fail)

    exit_code = cli.main(["--output", str(tmp_path)])

    assert exit_code == 1
    assert len(register_calls) == 1
    assert len(fail_calls) == 1

    run_id, kwargs = fail_calls[0]
    assert run_id == register_calls[0].run_id
    assert kwargs["failure_category"] == "ExperimentError"
    assert "injected solver failure" in kwargs["error_message"]
    assert kwargs["completed_at_utc"] is not None


def test_uncertainty_cli_creates_canonical_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uncertainty CLI subcommand creates one canonical run record."""

    def fake_uq(**kwargs):
        return SimpleNamespace(
            n_trials=2,
            n_successful=2,
            n_failed=0,
            master_seed=7,
            mean_water_resilience=0.7,
            median_water_resilience=0.7,
            std_water_resilience=0.0,
            var_water_resilience=0.0,
            se_water_resilience=0.0,
            min_water_resilience=0.7,
            max_water_resilience=0.7,
            q5_water_resilience=0.7,
            q25_water_resilience=0.7,
            q75_water_resilience=0.7,
            q95_water_resilience=0.7,
            iqr_water_resilience=0.0,
            ci_95_water_resilience=(0.7, 0.7),
            probability_below_0_5=0.0,
            ci_95_prob_below_0_5=(0.0, 0.0),
            probability_below_0_7=0.0,
            ci_95_prob_below_0_7=(0.0, 0.0),
            probability_below_0_9=0.0,
            ci_95_prob_below_0_9=(0.0, 0.0),
            baseline_resilience=0.8,
            baseline_mean_service=0.9,
        )

    monkeypatch.setattr(cli, "run_uncertainty_quantification", fake_uq)

    register_calls: list = []
    complete_calls: list = []

    def capture_register(record):
        register_calls.append(record)
        return record

    def capture_complete(run_id, **kwargs):
        complete_calls.append((run_id, kwargs))
        return None

    monkeypatch.setattr(cli, "register_run", capture_register)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", capture_complete)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)

    exit_code = cli.main(
        ["uncertainty", "--samples", "2", "--seed", "7", "--output", str(tmp_path)]
    )

    assert exit_code == 0
    assert len(register_calls) == 1
    assert len(complete_calls) == 1

    record = register_calls[0]
    assert record.run_id.startswith("run:cli:uncertainty:")
    assert record.scenario_id == "power_water_cascade_uncertainty"
    assert record.random_seed == 7

    run_id, kwargs = complete_calls[0]
    assert run_id == record.run_id
    assert "mean_water_resilience" in kwargs["metric_results"]


def test_cli_repeated_execution_produces_separate_run_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Repeated CLI executions produce separate run IDs (no record collapse)."""
    monkeypatch.setattr(cli, "run_experiment", lambda config: _mock_result())

    register_calls: list = []
    monkeypatch.setattr(cli, "register_run", lambda record: register_calls.append(record) or record)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)

    for _ in range(3):
        cli.main(["--output", str(tmp_path)])

    run_ids = [record.run_id for record in register_calls]
    assert len(run_ids) == 3
    assert len(set(run_ids)) == 3  # All distinct
