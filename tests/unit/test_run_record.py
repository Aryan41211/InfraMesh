"""Tests for the canonical experiment run record (P11-R1)."""

from __future__ import annotations

import pytest

from inframesh.experiments.identity import (
    ExperimentIdentity,
    METRIC_VERSION,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_FAILED,
    STATUS_RUNNING,
)
from inframesh.experiments.run_record import (
    FIELD_MISSING,
    FIELD_NOT_APPLICABLE,
    FIELD_PRESENT,
    FIELD_UNKNOWN,
    ExperimentRunRecord,
    build_retry_record,
    validate_transition,
)

START = "2026-12-08T00:00:00+00:00"
END = "2026-12-08T01:00:00+00:00"


def _identity(**overrides: object) -> ExperimentIdentity:
    base: dict[str, object] = {
        "benchmark_id": "ieee30-net3",
        "scenario_id": "power_water_cascade_coupled",
        "policy_id": None,
        "config_hash": "a" * 64,
        "code_revision": None,
        "random_seed": None,
        "simulation_horizon_seconds": 172800,
        "metric_version": METRIC_VERSION,
        "started_at_utc": START,
        "execution_status": STATUS_CREATED,
        "completed_at_utc": None,
        "artifact_hashes": {},
    }
    base.update(overrides)
    return ExperimentIdentity(**base)  # type: ignore[arg-type]


def _record(*, identity: ExperimentIdentity | None = None, **overrides: object) -> ExperimentRunRecord:
    base: dict[str, object] = {
        "identity": identity or _identity(),
        "run_id": "run:canonical-1",
        "macro_step_seconds": 3600,
        "scenario_hash": "scenario-hash",
        "package_versions": {"pytest": "8.0"},
    }
    base.update(overrides)
    return ExperimentRunRecord(**base)  # type: ignore[arg-type]


def test_created_record_exposes_explicit_field_states() -> None:
    """Optional fields distinguish missing, unknown and not applicable."""
    record = _record()

    states = record.field_states
    assert states["policy_id"] == FIELD_NOT_APPLICABLE
    assert states["code_revision"] == FIELD_UNKNOWN
    assert states["random_seed"] == FIELD_UNKNOWN
    assert states["working_tree_dirty"] == FIELD_UNKNOWN
    assert states["scenario_hash"] == FIELD_PRESENT
    assert states["completed_at_utc"] == FIELD_MISSING
    assert states["metric_results"] == FIELD_MISSING
    assert states["artifact_hashes"] == FIELD_MISSING
    assert states["input_dataset_hashes"] == FIELD_NOT_APPLICABLE


def test_missing_scenario_hash_is_missing_not_unknown() -> None:
    """A field that should be captured but was not is ``missing``."""
    record = _record(scenario_hash=None)
    assert record.field_states["scenario_hash"] == FIELD_MISSING


def test_present_values_are_reported_present() -> None:
    record = _record(
        working_tree_dirty=False,
        input_dataset_hashes={"ieee30.json": "b" * 64},
        metric_results={"resilience": 0.9},
    )
    states = record.field_states
    assert states["working_tree_dirty"] == FIELD_PRESENT
    assert states["input_dataset_hashes"] == FIELD_PRESENT
    assert states["metric_results"] == FIELD_PRESENT


def test_valid_lifecycle_path_preserves_identity() -> None:
    created = _record()
    running = created.with_status(STATUS_RUNNING)
    completed = running.with_status(
        STATUS_COMPLETED,
        completed_at_utc=END,
        artifact_hashes={"service_curve.json": "c" * 64},
        metric_results={"resilience": 0.75},
    )

    assert running.execution_status == STATUS_RUNNING
    assert completed.execution_status == STATUS_COMPLETED
    assert completed.completed_at_utc == END
    # Identity-defining fields are unchanged by lifecycle updates.
    for field_name in (
        "benchmark_id",
        "scenario_id",
        "config_hash",
        "random_seed",
        "horizon_seconds",
        "started_at_utc",
    ):
        assert getattr(completed, field_name) == getattr(created, field_name)
    assert completed.artifact_hashes == {"service_curve.json": "c" * 64}


def test_created_can_fail_before_running() -> None:
    failed = _record().with_status(
        STATUS_FAILED,
        completed_at_utc=END,
        failure_category="ValidationError",
        error_message="invalid scenario",
    )
    assert failed.execution_status == STATUS_FAILED
    assert failed.field_states["failure_category"] == FIELD_PRESENT


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (STATUS_CREATED, STATUS_COMPLETED),
        (STATUS_COMPLETED, STATUS_RUNNING),
        (STATUS_FAILED, STATUS_COMPLETED),
        (STATUS_RUNNING, STATUS_CREATED),
    ],
)
def test_invalid_transitions_are_rejected(current: str, target: str) -> None:
    with pytest.raises(ValueError):
        validate_transition(current, target)


def test_unknown_status_is_rejected() -> None:
    with pytest.raises(ValueError):
        validate_transition(STATUS_CREATED, "cancelled")


def test_terminal_status_requires_completion_timestamp() -> None:
    with pytest.raises(ValueError, match="completed_at_utc"):
        _record().with_status(STATUS_RUNNING).with_status(STATUS_COMPLETED)


def test_failed_status_requires_failure_information() -> None:
    with pytest.raises(ValueError, match="failure"):
        _record().with_status(STATUS_FAILED, completed_at_utc=END)


def test_completed_status_rejects_failure_information() -> None:
    with pytest.raises(ValueError, match="completed run"):
        _record().with_status(
            STATUS_RUNNING,
        ).with_status(
            STATUS_COMPLETED,
            completed_at_utc=END,
            failure_category="boom",
        )


def test_record_requires_non_empty_identity_fields() -> None:
    with pytest.raises(ValueError, match="config_hash"):
        _record(identity=_identity(config_hash=""))


def test_record_requires_positive_attempt_and_retry_attempt() -> None:
    with pytest.raises(ValueError, match="attempt"):
        _record(attempt=0)
    with pytest.raises(ValueError, match="retried run"):
        _record(retry_of_run_id="run:prior", attempt=1)


def test_retry_is_explicit_and_resets_results() -> None:
    completed = _record().with_status(STATUS_RUNNING).with_status(
        STATUS_COMPLETED,
        completed_at_utc=END,
        artifact_hashes={"a.json": "d" * 64},
        metric_results={"resilience": 0.8},
        manifest_hash="manifest-hash",
    )

    retry = build_retry_record(
        completed, run_id="run:canonical-2", started_at_utc="2026-12-08T02:00:00+00:00"
    )

    assert retry.run_id == "run:canonical-2"
    assert retry.execution_status == STATUS_CREATED
    assert retry.retry_of_run_id == completed.run_id
    assert retry.attempt == 2
    assert retry.metric_results == {}
    assert retry.artifact_hashes == {}
    assert retry.manifest_hash is None
    assert retry.completed_at_utc is None
    # Controls carried over for a like-for-like retry.
    assert retry.config_hash == completed.config_hash
    assert retry.horizon_seconds == completed.horizon_seconds


def test_retry_rejects_non_terminal_run() -> None:
    with pytest.raises(ValueError, match="terminal"):
        build_retry_record(
            _record(), run_id="run:canonical-2", started_at_utc=START
        )


def test_persistence_round_trip() -> None:
    completed = _record(
        campaign_id="campaign-1",
        benchmark_version="2026.1",
        solver_versions={"pandapower": "3.5.6"},
        working_tree_dirty=False,
        dependency_config_hash="e" * 64,
    ).with_status(STATUS_RUNNING).with_status(
        STATUS_COMPLETED,
        completed_at_utc=END,
        artifact_hashes={"service_curve.json": "f" * 64},
        metric_results={"resilience": 0.75},
        manifest_hash="manifest-hash",
    )

    row = completed.to_persistence_dict()
    restored = ExperimentRunRecord.from_persistence_row(row)

    assert restored == completed
    assert row["execution_status"] == STATUS_COMPLETED
    assert row["run_id"] == completed.run_id
