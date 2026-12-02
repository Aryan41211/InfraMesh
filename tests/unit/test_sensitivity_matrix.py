"""Unit tests for sensitivity matrix (P11-F)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from inframesh.experiments.power_water import sensitivity_matrix
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    BenchmarkSetup,
    PumpMapping,
)
from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
)
from inframesh.recovery.policy import PolicyType


def _make_setup() -> BenchmarkSetup:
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


def test_horizon_sensitivity_result_successful() -> None:
    """successful() filters to completed horizons."""
    setup = _make_setup()
    config = ExperimentConfig()

    ok = SimpleNamespace(is_successful=True)
    fail = SimpleNamespace(is_successful=False)
    result = sensitivity_matrix.HorizonSensitivityResult(
        horizon_results={
            43200: SimpleNamespace(is_successful=True),
            86400: SimpleNamespace(is_successful=False),
        },
        baseline_horizon=86400,
    )
    # Use ScenarioResult-like objects
    r1 = sensitivity_matrix.ScenarioResult(
        scenario_type=None,  # type: ignore[arg-type]
        benchmark_id="b",
        config=config,
        mode_result=None,
        identity=SimpleNamespace(execution_status=STATUS_COMPLETED),
    )
    r2 = sensitivity_matrix.ScenarioResult(
        scenario_type=None,  # type: ignore[arg-type]
        benchmark_id="b",
        config=config,
        mode_result=None,
        identity=SimpleNamespace(execution_status=STATUS_FAILED),
    )
    hsr = sensitivity_matrix.HorizonSensitivityResult(
        horizon_results={43200: r1, 86400: r2},
        baseline_horizon=86400,
    )
    succ = hsr.successful()
    assert len(succ) == 1
    assert 43200 in succ


def test_run_horizon_sensitivity_mocked() -> None:
    """run_horizon_sensitivity calls run_scenario per horizon with correct config."""
    setup = _make_setup()
    config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        outage_time_seconds=2 * 3600,
        repair_time_seconds=6 * 3600,
        seed=42,
    )

    results = {}
    for h in [12, 24, 48]:
        r = SimpleNamespace(
            is_successful=True,
            mode_result=SimpleNamespace(
                water=SimpleNamespace(resilience_score=0.8)
            ),
        )
        results[h * 3600] = r

    with patch(
        "inframesh.experiments.power_water.sensitivity_matrix.run_scenario"
    ) as mock_run:
        mock_run.side_effect = [
            results[12 * 3600],
            results[24 * 3600],
            results[48 * 3600],
        ]
        hsr = sensitivity_matrix.run_horizon_sensitivity(
            setup, [12, 24, 48], config=config
        )

    assert mock_run.call_count == 3
    # Check configs passed have correct horizons (passed as keyword arg).
    call_configs = [call.kwargs["config"] for call in mock_run.call_args_list]
    assert call_configs[0].horizon_seconds == 12 * 3600
    assert call_configs[1].horizon_seconds == 24 * 3600
    assert call_configs[2].horizon_seconds == 48 * 3600
    # Other params held constant.
    for c in call_configs:
        assert c.outage_time_seconds == 2 * 3600
        assert c.repair_time_seconds == 6 * 3600
        assert c.seed == 42

    succ = hsr.successful()
    assert len(succ) == 3
    assert hsr.resilience_by_horizon()[48 * 3600] == 0.8


def test_build_resources_split_crews() -> None:
    """_build_resources splits crews between electrical and water skills."""
    resources = sensitivity_matrix._build_resources(4)
    assert len(resources) == 4
    elec = [r for r in resources if r.skill.name == "electrical"]
    water = [r for r in resources if r.skill.name == "water"]
    assert len(elec) == 2
    assert len(water) == 2
    assert all(r.depot_id == "depot:main" for r in resources)


def test_build_resources_single_crew() -> None:
    """1 crew: all electrical."""
    resources = sensitivity_matrix._build_resources(1)
    assert len(resources) == 1
    assert resources[0].skill.name == "electrical"


def test_build_resources_two_crews_ensures_water() -> None:
    """2 crews: one electrical, one water."""
    resources = sensitivity_matrix._build_resources(2)
    assert len(resources) == 2
    assert any(r.skill.name == "electrical" for r in resources)
    assert any(r.skill.name == "water" for r in resources)


def test_run_resource_sensitivity_mocked() -> None:
    """run_resource_sensitivity runs all policies per crew count."""
    setup = _make_setup()

    # Mock the standard scenario builder (imported from policy_comparison).
    tasks = []
    resources = []
    depot_distances = {"depot:main": {"depot:main": 0.0}}

    with patch(
        "inframesh.experiments.power_water.policy_comparison.build_standard_repair_scenario",
        return_value=(tasks, resources, depot_distances),
    ), patch(
        "inframesh.experiments.power_water.sensitivity_matrix.Scheduler"
    ) as mock_scheduler_class:
        mock_scheduler = MagicMock()
        mock_scheduler.schedule.return_value = SimpleNamespace(
            makespan_hours=16.0,
            total_downtime_hours=12.0,
            resource_utilization={"crew:elec_1": 0.5},
        )
        mock_scheduler_class.return_value = mock_scheduler

        rsr = sensitivity_matrix.run_resource_sensitivity(
            crew_counts=[2, 4],
            scenario_name="test_scenario",
            simulation_horizon_seconds=48 * 3600,
            random_seed=7,
        )

    # Scheduler constructed once per policy per crew count = 4 * 2 = 8.
    assert mock_scheduler_class.call_count == 8
    assert set(rsr.resource_results.keys()) == {2, 4}

    for crew_count, comp in rsr.resource_results.items():
        assert comp.scenario_name == "test_scenario"
        assert comp.random_seed == 7
        assert comp.simulation_horizon_seconds == 48 * 3600
        assert len(comp.policy_results) == 4
        for run in comp.policy_results.values():
            assert run.is_successful
            assert run.identity.policy_id in {
                pt.value for pt in PolicyType
            }


def test_dependency_strength_bounding_mocked() -> None:
    """bound_dependency_strength runs isolated and coupled scenarios."""
    setup = _make_setup()
    config = ExperimentConfig()

    isolated = SimpleNamespace(
        is_successful=True,
        mode_result=SimpleNamespace(
            water=SimpleNamespace(resilience_score=1.0)
        ),
    )
    coupled = SimpleNamespace(
        is_successful=True,
        mode_result=SimpleNamespace(
            water=SimpleNamespace(resilience_score=0.6656)
        ),
    )

    with patch(
        "inframesh.experiments.power_water.sensitivity_matrix.run_scenario"
    ) as mock_run:
        mock_run.side_effect = [isolated, coupled]
        dsb = sensitivity_matrix.bound_dependency_strength(setup, config)

    assert mock_run.call_count == 2
    assert dsb.isolated_result is isolated
    assert dsb.coupled_result is coupled
    assert dsb.strength_range == (0.0, 1.0)
    assert dsb.dependency_effect() == pytest.approx(-0.3344)


def test_dependency_strength_bounding_coupled_failure() -> None:
    """If coupled fails, dependency_effect returns None."""
    setup = _make_setup()
    config = ExperimentConfig()

    isolated = SimpleNamespace(
        is_successful=True,
        mode_result=SimpleNamespace(
            water=SimpleNamespace(resilience_score=1.0)
        ),
    )

    with patch(
        "inframesh.experiments.power_water.sensitivity_matrix.run_scenario"
    ) as mock_run:
        mock_run.side_effect = [isolated, None]
        dsb = sensitivity_matrix.bound_dependency_strength(setup, config)

    assert dsb.dependency_effect() is None


def test_dependency_effect_none_when_unsuccessful() -> None:
    """dependency_effect returns None when either result is unsuccessful."""
    fail = SimpleNamespace(is_successful=False)
    ok = SimpleNamespace(is_successful=True)
    dsb = sensitivity_matrix.DependencyStrengthBounding(
        isolated_result=fail, coupled_result=ok
    )
    assert dsb.dependency_effect() is None
