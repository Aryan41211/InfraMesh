"""Unit tests for controlled benchmark scenarios (P11-C)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from inframesh.experiments.power_water import scenarios
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    BenchmarkSetup,
    PumpMapping,
)
from inframesh.simulation.event import EventType
from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
)


def _make_setup() -> BenchmarkSetup:
    """Build a minimal BenchmarkSetup for unit tests (no solver needed)."""
    return BenchmarkSetup(
        power_benchmark=SimpleNamespace(id="ieee-30-bus"),
        water_benchmark=SimpleNamespace(id="wntr-net3"),
        build_power=lambda config: (None, None),
        build_water=lambda config: None,
        line_index=12,
        pump_mappings=[
            PumpMapping(
                bus_index=10,
                pump_label="335",
                coupling_id="coupling:pump_335",
                pump_hydraulic_kw=227.1,
                pump_flow_m3s=0.8832627496,
                pump_head_m=26.2128,
            )
        ],
    )


def test_scenario_type_values() -> None:
    """All required Phase 11 scenario types are registered."""
    expected = {
        "no_disruption_control",
        "single_domain_power",
        "single_domain_water",
        "cross_domain_disruption",
        "multi_asset_disruption",
        "cascading_failure",
        "recovery_enabled",
    }
    actual = {e.value for e in scenarios.ScenarioType}
    assert actual == expected


def test_benchmark_id_is_composite() -> None:
    """_benchmark_id combines power and water benchmark ids."""
    setup = _make_setup()
    assert scenarios._benchmark_id(setup) == "ieee-30-bus:wntr-net3"


def test_config_hash_is_stable_and_order_independent() -> None:
    """Config hashing must not depend on dataclass field order."""
    first = scenarios._config_hash(
        ExperimentConfig(
            seed=42,
            horizon_seconds=7200,
            outage_time_seconds=3600,
            repair_time_seconds=5400,
        )
    )
    second = scenarios._config_hash(
        ExperimentConfig(
            seed=42,
            horizon_seconds=7200,
            outage_time_seconds=3600,
            repair_time_seconds=5400,
        )
    )
    assert first == second
    assert len(first) == 64

    changed = scenarios._config_hash(
        ExperimentConfig(
            seed=43,
            horizon_seconds=7200,
            outage_time_seconds=3600,
            repair_time_seconds=5400,
        )
    )
    assert changed != first


def test_scenario_result_is_successful_true_when_completed() -> None:
    """is_successful is True for a completed run with no error."""
    setup = _make_setup()
    config = ExperimentConfig()
    identity = scenarios.build_identity(
        benchmark_id="ieee-30-bus:wntr-net3",
        scenario_id="no_disruption_control",
        policy_id=None,
        config_hash="a" * 64,
        code_revision=None,
        random_seed=42,
        simulation_horizon_seconds=3600,
        execution_status=STATUS_COMPLETED,
    )
    result = scenarios.ScenarioResult(
        scenario_type=scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
        benchmark_id="ieee-30-bus:wntr-net3",
        config=config,
        mode_result=None,
        identity=identity,
    )
    assert result.is_successful is True


def test_scenario_result_is_successful_false_when_failed() -> None:
    """is_successful is False for a failed run."""
    setup = _make_setup()
    config = ExperimentConfig()
    identity = scenarios.build_identity(
        benchmark_id="ieee-30-bus:wntr-net3",
        scenario_id="no_disruption_control",
        policy_id=None,
        config_hash="a" * 64,
        code_revision=None,
        random_seed=42,
        simulation_horizon_seconds=3600,
        execution_status=STATUS_FAILED,
    )
    result = scenarios.ScenarioResult(
        scenario_type=scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
        benchmark_id="ieee-30-bus:wntr-net3",
        config=config,
        mode_result=None,
        identity=identity,
        error="boom",
    )
    assert result.is_successful is False


def test_scenario_result_is_successful_false_when_completed_but_error() -> None:
    """is_successful is False when completed but an error is recorded."""
    setup = _make_setup()
    config = ExperimentConfig()
    identity = scenarios.build_identity(
        benchmark_id="ieee-30-bus:wntr-net3",
        scenario_id="no_disruption_control",
        policy_id=None,
        config_hash="a" * 64,
        code_revision=None,
        random_seed=42,
        simulation_horizon_seconds=3600,
        execution_status=STATUS_COMPLETED,
    )
    result = scenarios.ScenarioResult(
        scenario_type=scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
        benchmark_id="ieee-30-bus:wntr-net3",
        config=config,
        mode_result=None,
        identity=identity,
        error="partial failure",
    )
    assert result.is_successful is False


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_control_scenario_success(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_control_scenario returns a successful ScenarioResult on success."""
    # Mock datetime to return fixed timestamps.
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"

    # Mock the mode result.
    mock_mode = SimpleNamespace(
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
    )
    mock_run_coupled.return_value = mock_mode

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_control_scenario(setup=setup, config=config)

    assert result.is_successful
    assert result.scenario_type == scenarios.ScenarioType.NO_DISRUPTION_CONTROL
    assert result.benchmark_id == "ieee-30-bus:wntr-net3"
    assert result.config.seed == 7
    assert result.mode_result is mock_mode
    assert result.identity.execution_status == STATUS_COMPLETED
    assert result.identity.scenario_id == "no_disruption_control"
    assert result.identity.policy_id is None
    assert result.identity.random_seed == 7
    assert result.identity.simulation_horizon_seconds == 7200
    assert result.error is None

    # run_coupled_scenario must be called with line_outage=False (control).
    _, kwargs = mock_run_coupled.call_args
    assert kwargs["line_outage"] is False


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_control_scenario_failure_records_error(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_control_scenario records failure identity and error on exception."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"
    mock_run_coupled.side_effect = RuntimeError("solver failed")

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_control_scenario(setup=setup, config=config)

    assert not result.is_successful
    assert result.identity.execution_status == STATUS_FAILED
    assert result.mode_result is None
    assert "solver failed" in result.error
    assert result.identity.completed_at_utc is None


def test_run_scenario_dispatches_control() -> None:
    """run_scenario dispatches to run_control_scenario for control type."""
    setup = _make_setup()
    config = ExperimentConfig()
    with patch(
        "inframesh.experiments.power_water.scenarios.run_control_scenario"
    ) as mock_control, patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        mock_control.return_value = SimpleNamespace(is_successful=True)
        result = scenarios.run_scenario(
            scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
            setup=setup,
            config=config,
        )
        assert result.is_successful is True
        mock_control.assert_called_once_with(setup=setup, config=config)


def test_run_scenario_raises_for_unimplemented() -> None:
    """run_scenario raises NotImplementedError for unimplemented types."""
    setup = _make_setup()
    config = ExperimentConfig()
    with pytest.raises(NotImplementedError):
        scenarios.run_scenario(
            scenarios.ScenarioType.CROSS_DOMAIN_DISRUPTION,
            setup=setup,
            config=config,
        )


@patch("inframesh.experiments.power_water.scenarios.run_experiment")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_single_domain_power_scenario_success(
    mock_datetime,
    mock_run_experiment,
) -> None:
    """run_single_domain_power_scenario returns isolated-mode power disruption result."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"

    mock_result = SimpleNamespace(
        isolated=SimpleNamespace(
            power=SimpleNamespace(
                mean_availability=0.85,
                resilience_score=0.85,
                cumulative_deficit=1000.0,
                t90_seconds=None,
            ),
            water=SimpleNamespace(
                mean_availability=1.0,
                resilience_score=1.0,
                cumulative_deficit=0.0,
                t90_seconds=None,
            ),
        ),
        coupled=SimpleNamespace(),
    )
    mock_run_experiment.return_value = mock_result

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_single_domain_power_scenario(setup=setup, config=config)

    assert result.is_successful
    assert result.scenario_type == scenarios.ScenarioType.SINGLE_DOMAIN_POWER
    assert result.benchmark_id == "ieee-30-bus:wntr-net3"
    assert result.mode_result is mock_result.isolated
    assert result.identity.execution_status == STATUS_COMPLETED
    assert result.identity.scenario_id == "single_domain_power"
    assert result.identity.policy_id is None
    assert result.identity.random_seed == 7
    assert result.error is None


@patch("inframesh.experiments.power_water.scenarios._run_mode")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_single_domain_water_scenario_success(
    mock_datetime,
    mock_run_mode,
) -> None:
    """run_single_domain_water_scenario returns isolated-mode water disruption result."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"

    mock_mode = SimpleNamespace(
        power=SimpleNamespace(
            mean_availability=1.0,
            resilience_score=1.0,
            cumulative_deficit=0.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=0.7,
            resilience_score=0.7,
            cumulative_deficit=2000.0,
            t90_seconds=None,
        ),
    )
    mock_run_mode.return_value = mock_mode

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_single_domain_water_scenario(setup=setup, config=config)

    assert result.is_successful
    assert result.scenario_type == scenarios.ScenarioType.SINGLE_DOMAIN_WATER
    assert result.benchmark_id == "ieee-30-bus:wntr-net3"
    assert result.mode_result is mock_mode
    assert result.identity.execution_status == STATUS_COMPLETED
    assert result.identity.scenario_id == "single_domain_water"
    assert result.identity.policy_id is None
    assert result.identity.random_seed == 7
    assert result.error is None

    # _run_mode must be called with isolated mode and no line outage.
    args, kwargs = mock_run_mode.call_args
    assert args[2] == "isolated"
    assert kwargs["line_outage"] is False
    assert len(kwargs["extra_events"]) == 2  # disruption + repair


@patch("inframesh.experiments.power_water.scenarios.run_experiment")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_single_domain_power_scenario_failure_records_error(
    mock_datetime,
    mock_run_experiment,
) -> None:
    """run_single_domain_power_scenario records failure identity and error."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"
    mock_run_experiment.side_effect = RuntimeError("power solver failed")

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_single_domain_power_scenario(setup=setup, config=config)

    assert not result.is_successful
    assert result.identity.execution_status == STATUS_FAILED
    assert result.mode_result is None
    assert "power solver failed" in result.error


def test_run_scenario_dispatches_single_domain_power() -> None:
    """run_scenario dispatches single_domain_power to the correct runner."""
    setup = _make_setup()
    config = ExperimentConfig()
    with patch(
        "inframesh.experiments.power_water.scenarios.run_single_domain_power_scenario"
    ) as mock_power, patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        mock_power.return_value = SimpleNamespace(is_successful=True)
        result = scenarios.run_scenario(
            scenarios.ScenarioType.SINGLE_DOMAIN_POWER,
            setup=setup,
            config=config,
        )
        assert result.is_successful is True
        mock_power.assert_called_once_with(setup=setup, config=config)


def test_run_scenario_dispatches_single_domain_water() -> None:
    """run_scenario dispatches single_domain_water to the correct runner."""
    setup = _make_setup()
    config = ExperimentConfig()
    with patch(
        "inframesh.experiments.power_water.scenarios.run_single_domain_water_scenario"
    ) as mock_water, patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        mock_water.return_value = SimpleNamespace(is_successful=True)
        result = scenarios.run_scenario(
            scenarios.ScenarioType.SINGLE_DOMAIN_WATER,
            setup=setup,
            config=config,
        )
        assert result.is_successful is True
        mock_water.assert_called_once_with(setup=setup, config=config)


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_multi_asset_scenario_success(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_multi_asset_scenario returns coupled-mode multi-asset disruption result."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"

    mock_mode = SimpleNamespace(
        power=SimpleNamespace(
            mean_availability=0.6,
            resilience_score=0.6,
            cumulative_deficit=3000.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=0.5,
            resilience_score=0.5,
            cumulative_deficit=4000.0,
            t90_seconds=None,
        ),
    )
    mock_run_coupled.return_value = mock_mode

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    extra_disruptions = [
        (
            3600,
            EventType.WATER_DISRUPTION,
            "water",
            "pump",
            "335",
        ),
    ]
    result = scenarios.run_multi_asset_scenario(
        setup=setup,
        config=config,
        extra_disruptions=extra_disruptions,
    )

    assert result.is_successful
    assert result.scenario_type == scenarios.ScenarioType.MULTI_ASSET_DISRUPTION
    assert result.benchmark_id == "ieee-30-bus:wntr-net3"
    assert result.mode_result is mock_mode
    assert result.identity.execution_status == STATUS_COMPLETED
    assert result.identity.scenario_id == "multi_asset_disruption"
    assert result.identity.policy_id is None
    assert result.identity.random_seed == 7
    assert result.error is None

    # run_coupled_scenario must be called with line_outage=True and extra events.
    _, kwargs = mock_run_coupled.call_args
    assert kwargs["line_outage"] is True
    assert len(kwargs["extra_events"]) == 1


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_multi_asset_scenario_failure_records_error(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_multi_asset_scenario records failure identity and error."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"
    mock_run_coupled.side_effect = RuntimeError("multi-asset solver failed")

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_multi_asset_scenario(setup=setup, config=config)

    assert not result.is_successful
    assert result.identity.execution_status == STATUS_FAILED
    assert result.mode_result is None
    assert "multi-asset solver failed" in result.error


def test_run_scenario_dispatches_multi_asset() -> None:
    """run_scenario dispatches multi_asset_disruption to the correct runner."""
    setup = _make_setup()
    config = ExperimentConfig()
    with patch(
        "inframesh.experiments.power_water.scenarios.run_multi_asset_scenario"
    ) as mock_multi, patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        mock_multi.return_value = SimpleNamespace(is_successful=True)
        result = scenarios.run_scenario(
            scenarios.ScenarioType.MULTI_ASSET_DISRUPTION,
            setup=setup,
            config=config,
        )
        assert result.is_successful is True
        mock_multi.assert_called_once_with(setup=setup, config=config)


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_cascading_failure_scenario_success(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_cascading_failure_scenario returns coupled-mode cascade result."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"

    mock_mode = SimpleNamespace(
        power=SimpleNamespace(
            mean_availability=0.5,
            resilience_score=0.5,
            cumulative_deficit=5000.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=0.4,
            resilience_score=0.4,
            cumulative_deficit=6000.0,
            t90_seconds=None,
        ),
    )
    mock_run_coupled.return_value = mock_mode

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_cascading_failure_scenario(
        setup=setup,
        config=config,
        cascade_delay_seconds=1800,
    )

    assert result.is_successful
    assert result.scenario_type == scenarios.ScenarioType.CASCADING_FAILURE
    assert result.benchmark_id == "ieee-30-bus:wntr-net3"
    assert result.mode_result is mock_mode
    assert result.identity.execution_status == STATUS_COMPLETED
    assert result.identity.scenario_id == "cascading_failure"
    assert result.identity.policy_id is None
    assert result.identity.random_seed == 7
    assert result.error is None

    # run_coupled_scenario must be called with line_outage=True and extra events.
    _, kwargs = mock_run_coupled.call_args
    assert kwargs["line_outage"] is True
    assert len(kwargs["extra_events"]) == 2  # secondary water disruption + repair


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_cascading_failure_scenario_failure_records_error(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_cascading_failure_scenario records failure identity and error."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"
    mock_run_coupled.side_effect = RuntimeError("cascade solver failed")

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_cascading_failure_scenario(setup=setup, config=config)

    assert not result.is_successful
    assert result.identity.execution_status == STATUS_FAILED
    assert result.mode_result is None
    assert "cascade solver failed" in result.error


def test_run_scenario_dispatches_cascading_failure() -> None:
    """run_scenario dispatches cascading_failure to the correct runner."""
    setup = _make_setup()
    config = ExperimentConfig()
    with patch(
        "inframesh.experiments.power_water.scenarios.run_cascading_failure_scenario"
    ) as mock_cascade, patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        mock_cascade.return_value = SimpleNamespace(is_successful=True)
        result = scenarios.run_scenario(
            scenarios.ScenarioType.CASCADING_FAILURE,
            setup=setup,
            config=config,
        )
        assert result.is_successful is True
        mock_cascade.assert_called_once_with(setup=setup, config=config)


@patch("inframesh.experiments.power_water.scenarios.Scheduler")
@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_recovery_enabled_scenario_success(
    mock_datetime,
    mock_run_coupled,
    mock_scheduler_class,
) -> None:
    """run_recovery_enabled_scenario returns recovery result with baseline comparison."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"

    baseline_mode = SimpleNamespace(
        power=SimpleNamespace(
            mean_availability=0.8,
            resilience_score=0.8,
            cumulative_deficit=3000.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=0.6,
            resilience_score=0.6,
            cumulative_deficit=4000.0,
            t90_seconds=None,
        ),
    )
    recovery_mode = SimpleNamespace(
        power=SimpleNamespace(
            mean_availability=0.85,
            resilience_score=0.85,
            cumulative_deficit=2500.0,
            t90_seconds=None,
        ),
        water=SimpleNamespace(
            mean_availability=0.75,
            resilience_score=0.75,
            cumulative_deficit=3000.0,
            t90_seconds=None,
        ),
    )
    mock_run_coupled.side_effect = [baseline_mode, recovery_mode]

    # Mock the scheduler and its schedule result.
    mock_scheduler = MagicMock()
    mock_scheduler.schedule.return_value = SimpleNamespace(
        policy_result=SimpleNamespace(
            schedules=[
                SimpleNamespace(
                    task_id="repair:line_12",
                    completion_time_hours=4.0,
                ),
                SimpleNamespace(
                    task_id="repair:pump_335",
                    completion_time_hours=6.0,
                ),
            ]
        )
    )
    mock_scheduler_class.return_value = mock_scheduler

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_recovery_enabled_scenario(
        setup=setup,
        config=config,
        policy_type=scenarios.PolicyType.DEPENDENCY_AWARE,
    )

    assert result.is_successful
    assert result.scenario_type == scenarios.ScenarioType.RECOVERY_ENABLED
    assert result.benchmark_id == "ieee-30-bus:wntr-net3"
    assert result.mode_result is recovery_mode
    assert result.baseline_mode_result is baseline_mode
    assert result.recovery_policy == "dependency_aware"
    assert result.identity.execution_status == STATUS_COMPLETED
    assert result.identity.scenario_id == "recovery_enabled"
    assert result.identity.policy_id == "dependency_aware"
    assert result.identity.random_seed == 7
    assert result.error is None

    # run_coupled_scenario called twice: baseline + recovery.
    assert mock_run_coupled.call_count == 2
    # Second call (recovery) must have extra_events (repair events).
    _, kwargs = mock_run_coupled.call_args_list[1]
    assert kwargs["line_outage"] is True
    assert len(kwargs["extra_events"]) == 2  # line repair + pump repair

    # Scheduler used with dependency_aware policy.
    mock_scheduler_class.assert_called_once()
    _, scheduler_kwargs = mock_scheduler_class.call_args
    assert scheduler_kwargs["policy"].policy_type.value == "dependency_aware"
    mock_scheduler.schedule.assert_called_once()


@patch("inframesh.experiments.power_water.scenarios.run_coupled_scenario")
@patch("inframesh.experiments.power_water.scenarios.datetime")
def test_run_recovery_enabled_scenario_failure_records_error(
    mock_datetime,
    mock_run_coupled,
) -> None:
    """run_recovery_enabled_scenario records failure identity and error."""
    mock_datetime.now.return_value.isoformat.return_value = "2026-12-02T00:00:00+00:00"
    mock_run_coupled.side_effect = RuntimeError("recovery solver failed")

    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=7200,
        outage_time_seconds=3600,
        repair_time_seconds=5400,
        seed=7,
    )
    result = scenarios.run_recovery_enabled_scenario(setup=setup, config=config)

    assert not result.is_successful
    assert result.identity.execution_status == STATUS_FAILED
    assert result.mode_result is None
    assert result.baseline_mode_result is None
    assert "recovery solver failed" in result.error


def test_run_scenario_dispatches_recovery_enabled() -> None:
    """run_scenario dispatches recovery_enabled to the correct runner."""
    setup = _make_setup()
    config = ExperimentConfig()
    with patch(
        "inframesh.experiments.power_water.scenarios.run_recovery_enabled_scenario"
    ) as mock_recovery, patch(
        "inframesh.experiments.power_water.scenarios.register_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.start_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.complete_run"
    ), patch(
        "inframesh.experiments.power_water.scenarios.fail_run"
    ):
        mock_recovery.return_value = SimpleNamespace(is_successful=True)
        result = scenarios.run_scenario(
            scenarios.ScenarioType.RECOVERY_ENABLED,
            setup=setup,
            config=config,
        )
        assert result.is_successful is True
        mock_recovery.assert_called_once_with(setup=setup, config=config)


@patch("inframesh.experiments.power_water.scenarios.build_provenance")
@patch("inframesh.experiments.power_water.scenarios.compute_artifact_hashes")
def test_write_scenario_artefacts_writes_files(
    mock_compute_hashes,
    mock_build_provenance,
    tmp_path: Path,
) -> None:
    """write_scenario_artefacts writes scenario_report.json and provenance.json."""
    mock_build_provenance.return_value = {"schema_version": 1}
    mock_compute_hashes.return_value = {"scenario_report.json": "abc123"}

    setup = _make_setup()
    config = ExperimentConfig()
    identity = scenarios.build_identity(
        benchmark_id="ieee-30-bus:wntr-net3",
        scenario_id="no_disruption_control",
        policy_id=None,
        config_hash="a" * 64,
        code_revision=None,
        random_seed=42,
        simulation_horizon_seconds=3600,
        execution_status=STATUS_COMPLETED,
    )
    result = scenarios.ScenarioResult(
        scenario_type=scenarios.ScenarioType.NO_DISRUPTION_CONTROL,
        benchmark_id="ieee-30-bus:wntr-net3",
        config=config,
        mode_result=None,
        identity=identity,
    )

    scenarios.write_scenario_artefacts(result, str(tmp_path))

    report_path = tmp_path / "scenario_report.json"
    prov_path = tmp_path / "provenance.json"
    assert report_path.exists()
    assert prov_path.exists()

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["scenario_type"] == "no_disruption_control"
    assert report["benchmark_id"] == "ieee-30-bus:wntr-net3"
    assert report["is_successful"] is True
    assert report["artifact_hashes"] == {"scenario_report.json": "abc123"}
    mock_build_provenance.assert_called_once()
