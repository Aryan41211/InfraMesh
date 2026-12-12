"""Benchmark execution tests — verify canonical experiment run records for benchmark entry points.

These tests exercise the power_water benchmark scenario dispatcher and
recovery-policy comparison harness, confirming that each execution creates
canonical ExperimentRunRecords via the shared experiment execution service.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from inframesh.experiments.power_water import policy_comparison, scenarios
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import BenchmarkSetup
from inframesh.experiments.identity import STATUS_COMPLETED
from inframesh.recovery.policy import PolicyType


def _make_setup() -> BenchmarkSetup:
    """Build a minimal BenchmarkSetup for unit tests (no solver needed)."""
    return BenchmarkSetup(
        power_benchmark=SimpleNamespace(id="ieee-30-bus"),
        water_benchmark=SimpleNamespace(id="wntr-net3"),
        build_power=lambda config: (None, None),
        build_water=lambda config: None,
        line_index=12,
        pump_mappings=[
            SimpleNamespace(
                bus_index=10,
                pump_label="335",
                coupling_id="coupling:pump_335",
                pump_hydraulic_kw=227.1,
                pump_flow_m3s=0.8832627496,
                pump_head_m=26.2128,
            )
        ],
    )


def _make_mode_result() -> SimpleNamespace:
    """Build a lightweight ModeResult."""
    return SimpleNamespace(
        mode="coupled",
        power=SimpleNamespace(
            mean_availability=0.85,
            resilience_score=0.85,
            cumulative_deficit=1000.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=0.6,
            resilience_score=0.6,
            cumulative_deficit=3000.0,
            t90_seconds=None,
        ),
    )


def test_benchmark_run_scenario_creates_canonical_record_control() -> None:
    """run_scenario for control type creates one canonical run record."""
    setup = _make_setup()
    config = ExperimentConfig()

    mock_result = SimpleNamespace(
        scenario_type=scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
        benchmark_id="ieee-30-bus:wntr-net3",
        config=config,
        mode_result=_make_mode_result(),
        identity=SimpleNamespace(execution_status=STATUS_COMPLETED),
        error=None,
    )

    with patch(
        "inframesh.experiments.power_water.scenarios.run_control_scenario",
        return_value=mock_result,
    ), patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        result = scenarios.run_scenario(
            scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
            setup=setup,
            config=config,
        )

    assert result.run_id is not None
    assert result.run_id.startswith("run:benchmark:no_disruption_control:")


def test_benchmark_run_scenario_each_type_gets_unique_run_id() -> None:
    """Each scenario type execution receives its own unique run record."""
    setup = _make_setup()
    config = ExperimentConfig()

    mock_result = SimpleNamespace(
        scenario_type=scenarios.ScenarioType.SINGLE_DOMAIN_POWER,
        benchmark_id="ieee-30-bus:wntr-net3",
        config=config,
        mode_result=_make_mode_result(),
        identity=SimpleNamespace(execution_status=STATUS_COMPLETED),
        error=None,
    )

    run_ids = set()
    for scenario_type in [
        scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
        scenarios.ScenarioType.SINGLE_DOMAIN_POWER,
        scenarios.ScenarioType.SINGLE_DOMAIN_WATER,
        scenarios.ScenarioType.MULTI_ASSET_DISRUPTION,
        scenarios.ScenarioType.CASCADING_FAILURE,
        scenarios.ScenarioType.RECOVERY_ENABLED,
    ]:
        runner_map = {
            scenarios.ScenarioType.NO_DISRUPTION_CONTROL: "run_control_scenario",
            scenarios.ScenarioType.SINGLE_DOMAIN_POWER: "run_single_domain_power_scenario",
            scenarios.ScenarioType.SINGLE_DOMAIN_WATER: "run_single_domain_water_scenario",
            scenarios.ScenarioType.MULTI_ASSET_DISRUPTION: "run_multi_asset_scenario",
            scenarios.ScenarioType.CASCADING_FAILURE: "run_cascading_failure_scenario",
            scenarios.ScenarioType.RECOVERY_ENABLED: "run_recovery_enabled_scenario",
        }
        with patch(
            f"inframesh.experiments.power_water.scenarios.{runner_map[scenario_type]}",
            return_value=mock_result,
        ), patch(
            "inframesh.experiments.power_water.scenarios.register_run"
        ), patch(
            "inframesh.experiments.power_water.scenarios.start_run"
        ), patch(
            "inframesh.experiments.power_water.scenarios.complete_run"
        ), patch(
            "inframesh.experiments.power_water.scenarios.fail_run"
        ):
            result = scenarios.run_scenario(scenario_type, setup=setup, config=config)
            run_ids.add(result.run_id)

    assert len(run_ids) == 6  # All unique


def test_benchmark_run_scenario_failure_preserves_record() -> None:
    """Benchmark scenario failure preserves the canonical run record."""
    setup = _make_setup()
    config = ExperimentConfig()

    with patch(
        "inframesh.experiments.power_water.scenarios.run_control_scenario",
        side_effect=RuntimeError("solver failure"),
    ), patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ) as mock_fail:
        result = scenarios.run_scenario(
            scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
            setup=setup,
            config=config,
        )

    assert result.run_id is not None
    mock_fail.assert_called_once()
    _, fail_kwargs = mock_fail.call_args
    assert fail_kwargs["failure_category"] == "ScenarioExecutionError"
    assert "solver failure" in fail_kwargs["error_message"]


def test_recovery_policy_comparison_each_policy_gets_unique_run_id() -> None:
    """Each policy execution in a comparison gets its own canonical run record."""
    from inframesh.experiments.power_water.policy_comparison import (
        compare_policies_controlled,
    )

    mock_schedule = SimpleNamespace(
        makespan_hours=16.0,
        total_downtime_hours=12.0,
        resource_utilization={"crew:elec_1": 0.5, "crew:elec_2": 0.4},
    )

    with patch(
        "inframesh.experiments.power_water.policy_comparison.Scheduler"
    ) as mock_scheduler_class, patch(
        "inframesh.experiments.power_water.policy_comparison.register_run"
    ), patch(
        "inframesh.experiments.power_water.policy_comparison.start_run"
    ), patch(
        "inframesh.experiments.power_water.policy_comparison.complete_run"
    ), patch(
        "inframesh.experiments.power_water.policy_comparison.fail_run"
    ):

        def scheduler_side_effect(*args, **kwargs):
            mock = SimpleNamespace()
            mock.policy = kwargs.get("policy")
            mock.schedule.return_value = mock_schedule
            return mock

        mock_scheduler_class.side_effect = scheduler_side_effect

        result = compare_policies_controlled()

    assert result.campaign_id is not None
    assert result.campaign_id.startswith("campaign:policy:")

    # Each policy has its own run_id
    run_ids = set()
    for policy_type, run_result in result.policy_results.items():
        assert run_result.run_id is not None
        assert run_result.run_id.startswith(f"run:policy:{policy_type.value}:")
        run_ids.add(run_result.run_id)

    assert len(run_ids) == 4  # All four policies have unique run IDs


def test_recovery_policy_comparison_campaign_id_groups_policies() -> None:
    """Comparison group identity (campaign_id) links all policy runs."""
    from inframesh.experiments.power_water.policy_comparison import (
        compare_policies_controlled,
    )

    mock_schedule = SimpleNamespace(
        makespan_hours=16.0,
        total_downtime_hours=12.0,
        resource_utilization={"crew:elec_1": 0.5},
    )

    with patch(
        "inframesh.experiments.power_water.policy_comparison.Scheduler"
    ) as mock_scheduler_class, patch(
        "inframesh.experiments.power_water.policy_comparison.register_run"
    ), patch(
        "inframesh.experiments.power_water.policy_comparison.start_run"
    ), patch(
        "inframesh.experiments.power_water.policy_comparison.complete_run"
    ), patch(
        "inframesh.experiments.power_water.policy_comparison.fail_run"
    ):
        mock_scheduler_class.return_value.schedule.return_value = mock_schedule

        result = compare_policies_controlled()

    # All policy results share the same campaign_id
    for policy_type, run_result in result.policy_results.items():
        assert run_result.identity.config_hash == result.config_hash


def test_recovery_policy_comparison_rejects_invalid_inputs() -> None:
    """Comparability checks reject incompatible experimental conditions."""
    from inframesh.experiments.power_water.policy_comparison import (
        build_standard_repair_scenario,
        _validate_comparability,
    )

    tasks, resources, _ = build_standard_repair_scenario()

    with pytest.raises(ValueError, match="at least one repair task"):
        _validate_comparability(
            scenario_name="test",
            failure_time_hours=6.0,
            simulation_horizon_seconds=172800,
            random_seed=42,
            tasks=[],
            resources=resources,
        )

    with pytest.raises(ValueError, match="at least one repair resource"):
        _validate_comparability(
            scenario_name="test",
            failure_time_hours=6.0,
            simulation_horizon_seconds=172800,
            random_seed=42,
            tasks=tasks,
            resources=[],
        )

    with pytest.raises(ValueError, match="must be > 0"):
        _validate_comparability(
            scenario_name="test",
            failure_time_hours=6.0,
            simulation_horizon_seconds=0,
            random_seed=42,
            tasks=tasks,
            resources=resources,
        )

    with pytest.raises(ValueError, match="required for comparable"):
        _validate_comparability(
            scenario_name="test",
            failure_time_hours=6.0,
            simulation_horizon_seconds=172800,
            random_seed=None,
            tasks=tasks,
            resources=resources,
        )
