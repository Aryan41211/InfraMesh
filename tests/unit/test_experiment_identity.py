"""Tests for experiment identity and provenance integrity."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from inframesh.experiments.identity import (
    METRIC_VERSION,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_FAILED,
    STATUS_RUNNING,
    build_identity,
    compute_artifact_hashes,
    compute_file_hash,
    merge_identity_into_provenance,
)
from inframesh.experiments.reproducibility import build_provenance


def _make_identity(**overrides: Any) -> dict[str, Any]:
    base = dict(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        policy_id="dependency_aware",
        config_hash="a" * 64,
        code_revision="b" * 40,
        random_seed=42,
        simulation_horizon_seconds=172800,
        metric_version=METRIC_VERSION,
        started_at_utc="2026-12-02T00:00:00+00:00",
        completed_at_utc="2026-12-02T00:30:00+00:00",
        execution_status=STATUS_COMPLETED,
        artifact_hashes={"experiment_report.json": "c" * 64},
    )
    base.update(overrides)
    return base


def test_identity_defaults_to_running_status() -> None:
    """A newly built identity starts in the running state."""
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
    )
    assert identity.execution_status == STATUS_RUNNING
    assert identity.completed_at_utc is None
    assert not identity.is_complete
    assert not identity.is_successful


def test_identity_to_dict_is_json_serialisable() -> None:
    """to_dict must produce a plain, JSON-serialisable structure."""
    identity = build_identity(**_make_identity())
    data = identity.to_dict()
    assert json.dumps(data) is not None
    assert data["benchmark_id"] == "ieee30-net3"
    assert data["scenario_id"] == "power_water_cascade_coupled"
    assert data["policy_id"] == "dependency_aware"
    assert data["execution_status"] == STATUS_COMPLETED
    assert data["artifact_hashes"] == {"experiment_report.json": "c" * 64}


def test_identity_properties_reflect_terminal_state() -> None:
    """is_complete and is_successful reflect the execution status."""
    completed = build_identity(**_make_identity(execution_status=STATUS_COMPLETED))
    assert completed.is_complete
    assert completed.is_successful

    failed = build_identity(**_make_identity(execution_status=STATUS_FAILED))
    assert failed.is_complete
    assert not failed.is_successful

    running = build_identity(**_make_identity(execution_status=STATUS_RUNNING))
    assert not running.is_complete
    assert not running.is_successful

    created = build_identity(**_make_identity(execution_status=STATUS_CREATED))
    assert not created.is_complete
    assert not created.is_successful


def test_identity_accepts_unknown_seed() -> None:
    """A non-deterministic/unknown seed is representable explicitly."""
    identity = build_identity(**_make_identity(random_seed=None))
    assert identity.random_seed is None


def test_identity_rejects_invalid_execution_status() -> None:
    """Only created, running, completed, and failed are valid statuses."""
    with pytest.raises(ValueError):
        build_identity(
            benchmark_id="ieee30-net3",
            scenario_id="power_water_cascade_coupled",
            config_hash="a" * 64,
            random_seed=42,
            simulation_horizon_seconds=172800,
            execution_status="unknown",  # type: ignore[arg-type]
        )


def test_identity_rejects_non_positive_horizon() -> None:
    """The simulation horizon must be strictly positive."""
    with pytest.raises(ValueError):
        build_identity(
            benchmark_id="ieee30-net3",
            scenario_id="power_water_cascade_coupled",
            config_hash="a" * 64,
            random_seed=42,
            simulation_horizon_seconds=0,
        )


def test_identity_metric_version_defaults() -> None:
    """The metric version defaults to the module constant."""
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
    )
    assert identity.metric_version == METRIC_VERSION


def test_compute_file_hash_returns_sha256(tmp_path: Path) -> None:
    """compute_file_hash returns a 64-char lowercase hex digest."""
    file_path = tmp_path / "artefact.txt"
    file_path.write_text("deterministic content", encoding="utf-8")
    digest = compute_file_hash(file_path)
    assert len(digest) == 64
    assert all(c in "0123456789abcdef" for c in digest)


def test_compute_file_hash_is_deterministic(tmp_path: Path) -> None:
    """Identical file contents produce identical hashes."""
    file_path = tmp_path / "artefact.txt"
    file_path.write_text("same content", encoding="utf-8")
    first = compute_file_hash(file_path)
    second = compute_file_hash(file_path)
    assert first == second


def test_compute_file_hash_changes_with_content(tmp_path: Path) -> None:
    """Different file contents produce different hashes."""
    file_path = tmp_path / "artefact.txt"
    file_path.write_text("content one", encoding="utf-8")
    first = compute_file_hash(file_path)
    file_path.write_text("content two", encoding="utf-8")
    second = compute_file_hash(file_path)
    assert first != second


def test_compute_artifact_hashes_hashes_top_level_files_only(tmp_path: Path) -> None:
    """Only regular files directly in the directory are hashed."""
    (tmp_path / "report.json").write_text("{}", encoding="utf-8")
    (tmp_path / "provenance.json").write_text("{}", encoding="utf-8")
    subdir = tmp_path / "subdir"
    subdir.mkdir()
    (subdir / "nested.txt").write_text("nested", encoding="utf-8")

    hashes = compute_artifact_hashes(tmp_path)
    assert set(hashes.keys()) == {"report.json", "provenance.json"}
    assert "nested.txt" not in hashes
    assert all(len(h) == 64 for h in hashes.values())


def test_compute_artifact_hashes_respects_include_list(tmp_path: Path) -> None:
    """When include is provided, only listed files are hashed."""
    (tmp_path / "report.json").write_text("{}", encoding="utf-8")
    (tmp_path / "provenance.json").write_text("{}", encoding="utf-8")

    hashes = compute_artifact_hashes(tmp_path, include=["report.json"])
    assert set(hashes.keys()) == {"report.json"}


def test_compute_artifact_hashes_on_missing_directory_is_empty() -> None:
    """A non-existent directory yields an empty mapping."""
    assert compute_artifact_hashes("/nonexistent/dir") == {}


def test_merge_identity_into_provenance_embeds_identity() -> None:
    """merge_identity_into_provenance stores identity under experiment_identity."""
    provenance = {"schema_version": 1, "config_hash": "a" * 64}
    identity = build_identity(**_make_identity())
    merged = merge_identity_into_provenance(provenance, identity)

    assert "experiment_identity" in merged
    assert merged["experiment_identity"]["benchmark_id"] == "ieee30-net3"
    assert merged["experiment_identity"]["scenario_id"] == "power_water_cascade_coupled"
    assert merged["experiment_identity"]["policy_id"] == "dependency_aware"
    assert merged["experiment_identity"]["execution_status"] == STATUS_COMPLETED


def test_merge_identity_promotes_scalar_fields() -> None:
    """Scalar identity fields are promoted to top-level provenance keys."""
    provenance = {}
    identity = build_identity(**_make_identity())
    merged = merge_identity_into_provenance(provenance, identity)

    assert merged["benchmark_id"] == "ieee30-net3"
    assert merged["scenario_id"] == "power_water_cascade_coupled"
    assert merged["policy_id"] == "dependency_aware"
    assert merged["config_hash"] == "a" * 64
    assert merged["random_seed"] == 42
    assert merged["simulation_horizon_seconds"] == 172800
    assert merged["metric_version"] == METRIC_VERSION
    assert merged["execution_status"] == STATUS_COMPLETED
    assert merged["artifact_hashes"] == {"experiment_report.json": "c" * 64}


def test_build_provenance_with_identity_embeds_experiment_identity() -> None:
    """build_provenance accepts an identity and embeds it in provenance."""
    provenance = build_provenance(
        config={"seed": 42, "horizon": 3600},
        inputs={},
        identity=_make_identity(),
    )
    assert "experiment_identity" in provenance
    assert provenance["experiment_identity"]["benchmark_id"] == "ieee30-net3"
    assert provenance["scenario_id"] == "power_water_cascade_coupled"
    assert provenance["policy_id"] == "dependency_aware"
    assert provenance["execution_status"] == STATUS_COMPLETED


def test_build_provenance_without_identity_is_backward_compatible() -> None:
    """Omitting identity preserves the historical provenance shape."""
    provenance = build_provenance(
        config={"seed": 42}, inputs={}
    )
    assert "experiment_identity" not in provenance
    assert "benchmark_id" not in provenance
    assert "config_hash" in provenance
    assert "git_sha" in provenance


def test_build_identity_derives_code_revision_from_git(monkeypatch: Any) -> None:
    """build_identity falls back to the current Git SHA when not supplied."""
    from inframesh.experiments import reproducibility

    monkeypatch.setattr(reproducibility, "current_git_sha", lambda: "deadbeef")
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
    )
    assert identity.code_revision == "deadbeef"


def test_build_identity_sets_started_at_utc_when_omitted() -> None:
    """started_at_utc defaults to the current UTC time."""
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
    )
    assert identity.started_at_utc.endswith("+00:00")


def test_failed_identity_is_complete_but_not_successful() -> None:
    """A failed run is terminal but not successful."""
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="power_water_cascade_coupled",
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
        execution_status=STATUS_FAILED,
        completed_at_utc="2026-12-02T00:30:00+00:00",
    )
    assert identity.is_complete
    assert not identity.is_successful


def test_policy_id_none_for_non_policy_runs() -> None:
    """Non-policy experiments record policy_id as None."""
    identity = build_identity(
        benchmark_id="ieee30-net3",
        scenario_id="no_disruption_control",
        policy_id=None,
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
    )
    assert identity.policy_id is None
