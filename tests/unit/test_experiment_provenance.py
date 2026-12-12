"""Tests for experiment provenance artefacts."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from inframesh.experiments import reproducibility
from inframesh.experiments.power_water import cli
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.metrics.service_curve import ServiceCurvePoint


def _result() -> SimpleNamespace:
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
        water_curve=SimpleNamespace(
            points=[ServiceCurvePoint(simulation_time=0.0, availability=1.0)]
        ),
        manifest_hash="hash",
    )
    return SimpleNamespace(
        config=ExperimentConfig(),
        isolated=mode,
        coupled=mode,
        water_additional_deficit=1.0,
        water_resilience_loss=0.1,
        cascade_summary="synthetic test result",
    )


def test_git_probe_distinguishes_empty_success_from_failure(
    monkeypatch: Any,
) -> None:
    """A successful empty Git result must not be reported as unavailable."""
    success = subprocess.CompletedProcess(
        args=["git"], returncode=0, stdout="", stderr=""
    )
    monkeypatch.setattr(
        reproducibility,
        "subprocess",
        SimpleNamespace(
            run=lambda *_args, **_kwargs: success,
            SubprocessError=subprocess.SubprocessError,
        ),
    )
    assert reproducibility._git("status", "--porcelain") == ""

    failure = subprocess.CompletedProcess(
        args=["git"], returncode=1, stdout="", stderr="fatal"
    )
    monkeypatch.setattr(
        reproducibility,
        "subprocess",
        SimpleNamespace(
            run=lambda *_args, **_kwargs: failure,
            SubprocessError=subprocess.SubprocessError,
        ),
    )
    assert reproducibility._git("status", "--porcelain") is None

    def raise_timeout(*_args: Any, **_kwargs: Any) -> None:
        raise subprocess.TimeoutExpired(cmd="git", timeout=15)

    monkeypatch.setattr(
        reproducibility,
        "subprocess",
        SimpleNamespace(
            run=raise_timeout,
            SubprocessError=subprocess.SubprocessError,
        ),
    )
    assert reproducibility._git("status", "--porcelain") is None


def test_working_tree_dirty_distinguishes_clean_from_unavailable(
    monkeypatch: Any,
) -> None:
    """A clean checkout is False; only a failed Git probe is None."""
    monkeypatch.setattr(reproducibility, "_git", lambda *_args: "")
    assert reproducibility.working_tree_dirty() is False

    monkeypatch.setattr(
        reproducibility, "_git", lambda *_args: " M src/inframesh/module.py"
    )
    assert reproducibility.working_tree_dirty() is True

    monkeypatch.setattr(reproducibility, "_git", lambda *_args: None)
    assert reproducibility.working_tree_dirty() is None


def test_config_hash_is_stable_and_order_independent() -> None:
    """Config hashing must not depend on dictionary insertion order."""
    first = reproducibility.build_provenance(
        config={"seed": 42, "horizon": 3600},
        inputs={"dataset": "synthetic", "version": 1},
    )
    second = reproducibility.build_provenance(
        config={"horizon": 3600, "seed": 42},
        inputs={"version": 1, "dataset": "synthetic"},
    )
    assert first["config_hash"] == second["config_hash"]

    changed = reproducibility.build_provenance(
        config={"seed": 43, "horizon": 3600},
        inputs={"dataset": "synthetic", "version": 1},
    )
    assert changed["config_hash"] != first["config_hash"]


def test_provenance_records_code_and_rerun_contract() -> None:
    """Provenance must identify code, configuration and a rerun command."""
    provenance = reproducibility.build_provenance(
        config=ExperimentConfig(),
        inputs={"experiment_config": "ExperimentConfig"},
        environment={"PYTHONHASHSEED": "0"},
        rerun_command="python -m example.experiment --seed 42",
    )
    assert isinstance(provenance["git_sha"], str | None)
    assert isinstance(provenance["working_tree_dirty"], bool | None)
    assert len(provenance["config_hash"]) == 64
    assert provenance["generated_at_utc"].endswith("+00:00")
    assert provenance["rerun"]["command"].startswith("python -m example")
    assert provenance["runtime"]["environment"] == {"PYTHONHASHSEED": "0"}
    assert "wntr" in provenance["runtime"]["packages"]
    assert provenance["source_dataset_hashes"] == {}


def test_write_provenance_creates_json_artefact(tmp_path: Path) -> None:
    """Provenance is written as a standalone, sorted JSON artefact."""
    provenance = reproducibility.build_provenance(
        config={"seed": 1}, inputs={}
    )
    path = reproducibility.write_provenance(tmp_path, provenance)
    assert path == tmp_path / "provenance.json"
    assert json.loads(path.read_text(encoding="utf-8")) == provenance


def test_dependency_lock_snapshot_uses_available_lock(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The run directory receives the active requirements file when present."""
    monkeypatch.setattr(reproducibility, "REPOSITORY_ROOT", tmp_path)
    lock = tmp_path / "requirements.txt"
    lock.write_text("pandapower==3.5.6\n", encoding="utf-8")

    destination = reproducibility.write_dependency_lock_snapshot(
        tmp_path / "artefacts"
    )

    assert destination is not None
    assert destination.read_text(encoding="utf-8") == lock.read_text(
        encoding="utf-8"
    )


def test_dependency_lock_snapshot_is_honest_when_missing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """No invented lock file is created when the repository has none."""
    monkeypatch.setattr(reproducibility, "REPOSITORY_ROOT", tmp_path)
    assert reproducibility.write_dependency_lock_snapshot(tmp_path) is None


def test_cli_writes_provenance_for_standard_run(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The standard CLI report embeds and writes reproducibility metadata."""
    monkeypatch.setattr(cli, "run_experiment", lambda config: _result())
    monkeypatch.setattr(cli, "register_run", lambda record: None)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)
    exit_code = cli.main(["--output", str(tmp_path)])
    assert exit_code == 0

    report = json.loads(
        (tmp_path / "experiment_report.json").read_text(encoding="utf-8")
    )
    standalone = json.loads(
        (tmp_path / "provenance.json").read_text(encoding="utf-8")
    )
    assert report["provenance"] == standalone
    assert standalone["git_sha"]
    assert standalone["config_hash"]
    assert standalone["rerun"]["entry_point"] == (
        "inframesh.experiments.power_water.cli:main"
    )


def test_cli_report_contains_manifest_hashes_and_seed(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The experiment report exposes manifest identity and the effective seed."""
    def run_with_config(config: ExperimentConfig) -> SimpleNamespace:
        result = _result()
        result.config = config
        return result

    monkeypatch.setattr(cli, "run_experiment", run_with_config)
    monkeypatch.setattr(cli, "register_run", lambda record: None)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)

    exit_code = cli.main(["--seed", "7", "--output", str(tmp_path)])

    assert exit_code == 0
    report = json.loads(
        (tmp_path / "experiment_report.json").read_text(encoding="utf-8")
    )
    assert report["config"]["seed"] == 7
    assert report["manifest_hashes"] == {
        "isolated": "hash",
        "coupled": "hash",
    }
    assert report["provenance"]["git_sha"] is not None
    assert report["provenance"]["config_hash"]


def test_cli_rerun_command_records_effective_arguments(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The artefact rerun command must reproduce the arguments actually used."""
    monkeypatch.setattr(cli, "run_experiment", lambda config: _result())
    monkeypatch.setattr(cli, "register_run", lambda record: None)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)

    exit_code = cli.main(
        [
            "--horizon-hours",
            "4",
            "--macro-step-minutes",
            "45",
            "--outage-hour",
            "1",
            "--repair-hour",
            "3",
            "--seed",
            "7",
            "--output",
            str(tmp_path),
        ]
    )

    assert exit_code == 0
    report = json.loads(
        (tmp_path / "experiment_report.json").read_text(encoding="utf-8")
    )
    command = report["provenance"]["rerun"]["command"]
    assert "--horizon-hours 4" in command
    assert "--macro-step-minutes 45" in command
    assert "--outage-hour 1" in command
    assert "--repair-hour 3" in command
    assert "--seed 7" in command
    assert f"--output {tmp_path}" in command


def test_uncertainty_cli_writes_provenance(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """The uncertainty report records its own seed and rerun command."""
    uncertainty = SimpleNamespace(
        n_trials=2,
        n_successful=2,
        n_failed=0,
        master_seed=7,
        mean_water_resilience=0.7,
        median_water_resilience=0.7,
        std_water_resilience=0.01,
        var_water_resilience=0.0001,
        se_water_resilience=0.007,
        min_water_resilience=0.69,
        max_water_resilience=0.71,
        q5_water_resilience=0.692,
        q25_water_resilience=0.697,
        q75_water_resilience=0.703,
        q95_water_resilience=0.708,
        iqr_water_resilience=0.006,
        ci_95_water_resilience=(0.68, 0.72),
        probability_below_0_5=0.0,
        probability_below_0_7=0.5,
        probability_below_0_9=1.0,
        ci_95_prob_below_0_5=(0.0, 0.0),
        ci_95_prob_below_0_7=(0.0, 1.0),
        ci_95_prob_below_0_9=(1.0, 1.0),
        baseline_resilience=0.8,
        baseline_mean_service=0.9,
    )
    monkeypatch.setattr(
        cli,
        "run_uncertainty_quantification",
        lambda **kwargs: uncertainty,
    )
    monkeypatch.setattr(cli, "register_run", lambda record: None)
    monkeypatch.setattr(cli, "start_run", lambda run_id: None)
    monkeypatch.setattr(cli, "complete_run", lambda run_id, **kwargs: None)
    monkeypatch.setattr(cli, "fail_run", lambda run_id, **kwargs: None)
    exit_code = cli.main(
        ["uncertainty", "--samples", "2", "--seed", "7", "--output", str(tmp_path)]
    )
    assert exit_code == 0

    report = json.loads(
        (tmp_path / "uncertainty_report.json").read_text(encoding="utf-8")
    )
    provenance = json.loads(
        (tmp_path / "provenance.json").read_text(encoding="utf-8")
    )
    assert report["provenance"] == provenance
    assert provenance["rerun"]["command"].startswith(
        "python -m inframesh.experiments.power_water.cli uncertainty"
    )
    assert "--samples 2" in provenance["rerun"]["command"]
    assert provenance["runtime"]["packages"]["wntr"]
