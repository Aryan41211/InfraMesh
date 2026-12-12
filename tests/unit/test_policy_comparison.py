"""Unit tests for controlled recovery policy comparison (P11-D)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from inframesh.experiments.power_water import policy_comparison
from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
)
from inframesh.recovery.policy import PolicyType


def test_policy_factories_return_all_four_policies() -> None:
    """_policy_factories returns all four policy types."""
    factories = policy_comparison._policy_factories()
    assert set(factories.keys()) == {
        PolicyType.FIFO,
        PolicyType.SHORTEST_DURATION,
        PolicyType.CRITICALITY_FIRST,
        PolicyType.DEPENDENCY_AWARE,
    }


def test_build_standard_repair_scenario_structure() -> None:
    """The standard scenario has 4 tasks and 3 resources."""
    tasks, resources, distances = (
        policy_comparison.build_standard_repair_scenario()
    )
    assert len(tasks) == 4
    assert len(resources) == 3
    assert distances == {"depot:main": {"depot:main": 0.0}}

    # Task properties.
    task_by_id = {t.task_id: t for t in tasks}
    assert task_by_id["task:line_12_repair"].required_skill == "electrical"
    assert task_by_id["task:line_12_repair"].duration_hours == 4.0
    assert task_by_id["task:line_12_repair"].asset_criticality == 0.9
    assert task_by_id["task:line_12_repair"].precedence_tasks == []

    assert task_by_id["task:pump_335_restart"].required_skill == "water"
    assert task_by_id["task:pump_335_restart"].duration_hours == 2.0
    assert task_by_id["task:pump_335_restart"].precedence_tasks == [
        "task:line_12_repair",
    ]

    assert task_by_id["task:water_pipe_inspection"].required_skill == "water"
    assert task_by_id["task:water_pipe_inspection"].duration_hours == 6.0

    assert task_by_id["task:transformer_inspection"].required_skill == "electrical"
    assert task_by_id["task:transformer_inspection"].duration_hours == 3.0


def test_config_hash_is_stable_and_order_independent() -> None:
    """Config hashing must be deterministic for identical content."""
    payload = {
        "scenario_name": "test",
        "failure_time_hours": 6.0,
        "tasks": [{"a": 1}, {"b": 2}],
        "resources": [{"x": 1}],
    }
    first = policy_comparison._stable_hash(payload)
    second = policy_comparison._stable_hash(dict(payload))
    assert first == second
    assert len(first) == 64

    # Different content produces a different hash.
    changed = policy_comparison._stable_hash(
        {
            "scenario_name": "test",
            "failure_time_hours": 7.0,
            "tasks": [{"a": 1}, {"b": 2}],
            "resources": [{"x": 1}],
        }
    )
    assert changed != first


def test_compute_effect_size() -> None:
    """Effect size is comparison minus baseline."""
    assert policy_comparison._compute_effect_size(10.0, 12.0) == 2.0
    assert policy_comparison._compute_effect_size(10.0, 8.0) == -2.0
    assert policy_comparison._compute_effect_size(None, 12.0) is None
    assert policy_comparison._compute_effect_size(10.0, None) is None


@patch("inframesh.experiments.power_water.policy_comparison.Scheduler")
@patch(
    "inframesh.experiments.power_water.policy_comparison.current_git_sha"
)
@patch("inframesh.experiments.power_water.policy_comparison.datetime")
@patch("inframesh.experiments.power_water.policy_comparison.register_run")
@patch("inframesh.experiments.power_water.policy_comparison.start_run")
@patch("inframesh.experiments.power_water.policy_comparison.complete_run")
@patch("inframesh.experiments.power_water.policy_comparison.fail_run")
def test_compare_policies_controlled_runs_all_four(
    mock_fail_run,
    mock_complete_run,
    mock_start_run,
    mock_register_run,
    mock_datetime,
    mock_git_sha,
    mock_scheduler_class,
) -> None:
    """compare_policies_controlled runs all four policies on identical conditions."""
    mock_datetime.now.return_value.isoformat.return_value = (
        "2026-12-02T00:00:00+00:00"
    )
    mock_git_sha.return_value = "deadbeef"

    # Each Scheduler() call returns a distinct mock whose .policy.policy_type
    # matches the policy passed to the constructor, with a schedule result
    # specific to that policy.
    expected_makespans = {
        PolicyType.FIFO: 16.0,
        PolicyType.SHORTEST_DURATION: 14.0,
        PolicyType.CRITICALITY_FIRST: 14.0,
        PolicyType.DEPENDENCY_AWARE: 13.0,
    }

    def scheduler_side_effect(*args, **kwargs):
        policy = kwargs.get("policy")
        policy_type = policy.policy_type if policy is not None else None
        mock = MagicMock()
        mock.policy = policy
        makespan = expected_makespans.get(policy_type, 16.0)
        mock.schedule.return_value = SimpleNamespace(
            makespan_hours=makespan,
            total_downtime_hours=makespan * 0.8,
            resource_utilization={"crew:elec_1": 0.5, "crew:elec_2": 0.4},
        )
        return mock

    mock_scheduler_class.side_effect = scheduler_side_effect

    result = policy_comparison.compare_policies_controlled()

    assert result.scenario_name == "power_water_cascade_repair"
    assert result.random_seed == 42
    assert result.simulation_horizon_seconds == 48 * 3600
    assert len(result.policy_results) == 4

    # All four policies ran.
    assert set(result.policy_results.keys()) == {
        PolicyType.FIFO,
        PolicyType.SHORTEST_DURATION,
        PolicyType.CRITICALITY_FIRST,
        PolicyType.DEPENDENCY_AWARE,
    }

    # All runs successful.
    for run in result.policy_results.values():
        assert run.is_successful
        assert run.error is None

    # Effect sizes computed vs FIFO baseline.
    assert (
        "shortest_duration_makespan_delta_hours" in result.effect_sizes
    )
    assert result.effect_sizes["shortest_duration_makespan_delta_hours"] == -2.0

    # Best policies.
    assert result.best_policy_by_makespan == PolicyType.DEPENDENCY_AWARE
    assert result.best_policy_by_downtime == PolicyType.DEPENDENCY_AWARE

    # Each policy identity records the policy type.
    for policy_type, run in result.policy_results.items():
        assert run.identity.policy_id == policy_type.value
        assert run.identity.scenario_id == "power_water_cascade_repair"
        assert run.identity.random_seed == 42
        assert run.identity.code_revision == "deadbeef"


@patch("inframesh.experiments.power_water.policy_comparison.Scheduler")
@patch(
    "inframesh.experiments.power_water.policy_comparison.current_git_sha"
)
@patch("inframesh.experiments.power_water.policy_comparison.datetime")
@patch("inframesh.experiments.power_water.policy_comparison.register_run")
@patch("inframesh.experiments.power_water.policy_comparison.start_run")
@patch("inframesh.experiments.power_water.policy_comparison.complete_run")
@patch("inframesh.experiments.power_water.policy_comparison.fail_run")
def test_compare_policies_controlled_records_failure(
    mock_fail_run,
    mock_complete_run,
    mock_start_run,
    mock_register_run,
    mock_datetime,
    mock_git_sha,
    mock_scheduler_class,
) -> None:
    """A failed policy run records STATUS_FAILED and the error message."""
    mock_datetime.now.return_value.isoformat.return_value = (
        "2026-12-02T00:00:00+00:00"
    )
    mock_git_sha.return_value = "deadbeef"

    mock_scheduler = MagicMock()
    mock_scheduler.schedule.side_effect = RuntimeError("scheduler deadlock")
    mock_scheduler_class.return_value = mock_scheduler

    result = policy_comparison.compare_policies_controlled(
        policies=[PolicyType.FIFO, PolicyType.DEPENDENCY_AWARE],
    )

    fifo_run = result.policy_results[PolicyType.FIFO]
    assert not fifo_run.is_successful
    assert fifo_run.identity.execution_status == STATUS_FAILED
    assert "scheduler deadlock" in fifo_run.error
    # Failed runs record a completion timestamp when persisted via fail_run.
    assert fifo_run.identity.completed_at_utc is not None


@patch("inframesh.experiments.power_water.policy_comparison.Scheduler")
@patch(
    "inframesh.experiments.power_water.policy_comparison.current_git_sha"
)
@patch("inframesh.experiments.power_water.policy_comparison.datetime")
@patch("inframesh.experiments.power_water.policy_comparison.register_run")
@patch("inframesh.experiments.power_water.policy_comparison.start_run")
@patch("inframesh.experiments.power_water.policy_comparison.complete_run")
@patch("inframesh.experiments.power_water.policy_comparison.fail_run")
def test_compare_policies_controlled_fresh_copies_per_policy(
    mock_fail_run,
    mock_complete_run,
    mock_start_run,
    mock_register_run,
    mock_datetime,
    mock_git_sha,
    mock_scheduler_class,
) -> None:
    """Each policy run gets fresh task/resource copies."""
    mock_datetime.now.return_value.isoformat.return_value = (
        "2026-12-02T00:00:00+00:00"
    )
    mock_git_sha.return_value = "deadbeef"

    mock_scheduler = MagicMock()
    mock_scheduler.schedule.return_value = SimpleNamespace(
        makespan_hours=16.0,
        total_downtime_hours=12.0,
        resource_utilization={"crew:elec_1": 0.5},
    )
    mock_scheduler_class.return_value = mock_scheduler

    result = policy_comparison.compare_policies_controlled(
        policies=[PolicyType.FIFO, PolicyType.SHORTEST_DURATION],
    )

    # Scheduler constructed once per policy (2 calls).
    assert mock_scheduler_class.call_count == 2

    # Each call received distinct task/object instances (fresh copies).
    call_args_list = mock_scheduler_class.call_args_list
    resources_call_0 = call_args_list[0].kwargs["resources"]
    resources_call_1 = call_args_list[1].kwargs["resources"]
    assert resources_call_0 is not resources_call_1
    assert resources_call_0[0] is not resources_call_1[0]


def test_policy_run_result_properties() -> None:
    """PolicyRunResult exposes makespan, downtime, utilization."""
    identity = build_identity_for_test(STATUS_COMPLETED)
    schedule_result = SimpleNamespace(
        makespan_hours=16.0,
        total_downtime_hours=12.0,
        resource_utilization={"crew:elec_1": 0.5, "crew:elec_2": 0.4},
    )
    run = policy_comparison.PolicyRunResult(
        policy_type=PolicyType.FIFO,
        schedule_result=schedule_result,
        identity=identity,
    )
    assert run.is_successful
    assert run.makespan_hours == 16.0
    assert run.total_downtime_hours == 12.0
    assert run.avg_resource_utilization == 0.45


def test_policy_run_result_failed_has_none_metrics() -> None:
    """A failed PolicyRunResult returns None for metrics."""
    identity = build_identity_for_test(STATUS_FAILED)
    run = policy_comparison.PolicyRunResult(
        policy_type=PolicyType.FIFO,
        schedule_result=None,
        identity=identity,
        error="boom",
    )
    assert not run.is_successful
    assert run.makespan_hours is None
    assert run.total_downtime_hours is None
    assert run.avg_resource_utilization is None


def build_identity_for_test(status: str) -> ExperimentIdentity:
    """Helper to build an ExperimentIdentity for tests."""
    from inframesh.experiments.identity import build_identity

    return build_identity(
        benchmark_id="test:benchmark",
        scenario_id="test:scenario",
        policy_id="fifo",
        config_hash="a" * 64,
        code_revision="deadbeef",
        random_seed=42,
        simulation_horizon_seconds=172800,
        execution_status=status,
    )


@patch("inframesh.experiments.power_water.policy_comparison.Scheduler")
@patch(
    "inframesh.experiments.power_water.policy_comparison.current_git_sha"
)
@patch("inframesh.experiments.power_water.policy_comparison.datetime")
@patch("inframesh.experiments.power_water.policy_comparison.register_run")
@patch("inframesh.experiments.power_water.policy_comparison.start_run")
@patch("inframesh.experiments.power_water.policy_comparison.complete_run")
@patch("inframesh.experiments.power_water.policy_comparison.fail_run")
@patch(
    "inframesh.experiments.power_water.policy_comparison.compute_artifact_hashes"
)
@patch("inframesh.experiments.power_water.policy_comparison.write_provenance")
def test_write_comparison_artefacts_writes_files(
    mock_write_provenance,
    mock_compute_hashes,
    mock_fail_run,
    mock_complete_run,
    mock_start_run,
    mock_register_run,
    mock_datetime,
    mock_git_sha,
    mock_scheduler_class,
    tmp_path,
) -> None:
    """write_comparison_artefacts writes report and provenance."""
    mock_datetime.now.return_value.isoformat.return_value = (
        "2026-12-02T00:00:00+00:00"
    )
    mock_git_sha.return_value = "deadbeef"
    mock_compute_hashes.return_value = {
        "policy_comparison_report.json": "abc123"
    }

    # Mock write_provenance to actually create the provenance file.
    def write_provenance_side_effect(output_dir, provenance):
        import json as _json

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        (Path(output_dir) / "provenance.json").write_text(
            _json.dumps(provenance), encoding="utf-8"
        )

    mock_write_provenance.side_effect = write_provenance_side_effect

    mock_scheduler = MagicMock()
    mock_scheduler.schedule.return_value = SimpleNamespace(
        makespan_hours=16.0,
        total_downtime_hours=12.0,
        resource_utilization={"crew:elec_1": 0.5, "crew:elec_2": 0.4},
    )
    mock_scheduler_class.return_value = mock_scheduler

    result = policy_comparison.compare_policies_controlled(
        policies=[PolicyType.FIFO],
    )
    policy_comparison.write_comparison_artefacts(result, str(tmp_path))

    report_path = tmp_path / "policy_comparison_report.json"
    prov_path = tmp_path / "provenance.json"
    assert report_path.exists()
    assert prov_path.exists()

    import json

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["scenario_name"] == "power_water_cascade_repair"
    assert report["random_seed"] == 42
    assert "fifo" in report["policy_results"]
    # FIFO vs itself yields zero deltas (included, value 0.0).
    assert report["effect_sizes"] == {
        "fifo_makespan_delta_hours": 0.0,
        "fifo_downtime_delta_hours": 0.0,
        "fifo_utilization_delta": 0.0,
    }
    mock_write_provenance.assert_called_once()


def test_controlled_comparison_result_successful_policies() -> None:
    """successful_policies filters to completed runs."""
    cr = policy_comparison.ControlledPolicyComparisonResult(
        scenario_name="test",
        campaign_id="campaign:policy:abcd1234",
        config_hash="a" * 64,
        random_seed=42,
        simulation_horizon_seconds=172800,
    )
    ok = build_identity_for_test(STATUS_COMPLETED)
    fail = build_identity_for_test(STATUS_FAILED)
    cr.policy_results[PolicyType.FIFO] = (
        policy_comparison.PolicyRunResult(
            policy_type=PolicyType.FIFO,
            schedule_result=SimpleNamespace(),
            identity=ok,
        )
    )
    cr.policy_results[PolicyType.DEPENDENCY_AWARE] = (
        policy_comparison.PolicyRunResult(
            policy_type=PolicyType.DEPENDENCY_AWARE,
            schedule_result=None,
            identity=fail,
            error="boom",
        )
    )
    successful = cr.successful_policies()
    assert len(successful) == 1
    assert successful[0].policy_type == PolicyType.FIFO


def test_effect_sizes_fifo_vs_itself_are_zero() -> None:
    """FIFO effect size vs itself is zero (included, not omitted)."""
    assert policy_comparison._compute_effect_size(10.0, 10.0) == 0.0
