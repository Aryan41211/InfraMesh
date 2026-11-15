"""Unit tests for experiments/power_water/multi_pump.py.

These tests do not run the hydraulic solver. They cover scenario
generation, validation, event translation, and ranking. Solver-backed
scenario execution is covered by tests/integration/test_multi_pump_outages.py.
"""

from __future__ import annotations

import pytest

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import get_benchmark_setup
from inframesh.experiments.power_water.generic_runner import DomainMetrics
from inframesh.experiments.power_water.multi_pump import (
    PumpOutage,
    ScenarioResult,
    ScenarioSpec,
    _events_from_scenario,
    rank_scenarios_by_water_resilience,
    run_scenario_matrix,
    standard_pump_scenarios,
    validate_scenario,
)
from inframesh.simulation.event import EventType


def _config() -> ExperimentConfig:
    return ExperimentConfig(
        horizon_seconds=48 * 3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=42,
    )


def test_pump_outage_rejects_non_increasing_times():
    with pytest.raises(ValueError, match="repair_time_seconds"):
        PumpOutage("335", 10 * 3600, 10 * 3600)
    with pytest.raises(ValueError, match="repair_time_seconds"):
        PumpOutage("335", 12 * 3600, 10 * 3600)


def test_single_pump_matrix_contains_control_and_one_outage():
    setup = get_benchmark_setup("ieee30-net3")
    scenarios = standard_pump_scenarios(setup, _config())
    ids = [scenario.scenario_id for scenario in scenarios]

    assert ids == ["all-operational", "single-outage-335"]
    assert scenarios[0].is_control is True
    assert scenarios[0].pump_outages == ()
    outage = scenarios[1].pump_outages[0]
    assert outage.pump_label == "335"
    assert outage.outage_time_seconds == 6 * 3600
    assert outage.repair_time_seconds == 30 * 3600


def test_multi_pump_matrix_contains_independent_simultaneous_and_sequential():
    setup = get_benchmark_setup("ieee30-ky4-multi")
    scenarios = standard_pump_scenarios(setup, _config())
    by_id = {scenario.scenario_id: scenario for scenario in scenarios}

    assert set(by_id) == {
        "all-operational",
        "single-outage-Pump_2",
        "single-outage-Pump_1",
        "simultaneous-outage-all",
        "sequential-outage",
    }

    independent = {
        by_id["single-outage-Pump_2"].pump_outages[0].pump_label,
        by_id["single-outage-Pump_1"].pump_outages[0].pump_label,
    }
    assert independent == {"~@Pump-1", "~@Pump-2"}

    simultaneous = by_id["simultaneous-outage-all"].pump_outages
    assert {outage.pump_label for outage in simultaneous} == {
        "~@Pump-1",
        "~@Pump-2",
    }
    assert all(
        outage.outage_time_seconds == 6 * 3600 for outage in simultaneous
    )
    assert all(
        outage.repair_time_seconds == 30 * 3600 for outage in simultaneous
    )

    sequential = by_id["sequential-outage"].pump_outages
    assert sequential[0].pump_label == "~@Pump-2"
    assert sequential[0].outage_time_seconds == 6 * 3600
    assert sequential[1].pump_label == "~@Pump-1"
    assert sequential[1].outage_time_seconds == 18 * 3600
    assert all(
        outage.repair_time_seconds == 30 * 3600 for outage in sequential
    )


def test_matrix_scenario_ids_are_unique():
    setup = get_benchmark_setup("ieee30-ky4-multi")
    scenarios = standard_pump_scenarios(setup, _config())
    ids = [scenario.scenario_id for scenario in scenarios]
    assert len(ids) == len(set(ids))


def test_validate_rejects_unmapped_pump_label():
    setup = get_benchmark_setup("ieee30-net3")
    scenario = ScenarioSpec(
        scenario_id="bad-pump",
        description="unknown pump",
        pump_outages=(PumpOutage("not-a-pump", 6 * 3600, 12 * 3600),),
    )
    with pytest.raises(ValueError, match="not mapped by the setup"):
        validate_scenario(setup, scenario, _config())


def test_validate_rejects_empty_scenario_without_control_flag():
    setup = get_benchmark_setup("ieee30-net3")
    scenario = ScenarioSpec(scenario_id="empty", description="no events")
    with pytest.raises(ValueError, match="has no events"):
        validate_scenario(setup, scenario, _config())


def test_validate_allows_explicit_control_scenario():
    setup = get_benchmark_setup("ieee30-net3")
    scenario = ScenarioSpec(
        scenario_id="control", description="control", is_control=True
    )
    validate_scenario(setup, scenario, _config())


def test_validate_rejects_repair_beyond_horizon():
    setup = get_benchmark_setup("ieee30-net3")
    config = _config()
    scenario = ScenarioSpec(
        scenario_id="too-long",
        description="repair after horizon",
        pump_outages=(
            PumpOutage("335", 6 * 3600, config.horizon_seconds + 3600),
        ),
    )
    with pytest.raises(ValueError, match="exceeds horizon"):
        validate_scenario(setup, scenario, config)


def test_validate_rejects_overlapping_outages_for_same_pump():
    setup = get_benchmark_setup("ieee30-net3")
    scenario = ScenarioSpec(
        scenario_id="overlap",
        description="overlapping outages",
        pump_outages=(
            PumpOutage("335", 6 * 3600, 20 * 3600),
            PumpOutage("335", 10 * 3600, 24 * 3600),
        ),
    )
    with pytest.raises(ValueError, match="overlapping outages"):
        validate_scenario(setup, scenario, _config())


def test_validate_accepts_sequential_outages_for_same_pump():
    setup = get_benchmark_setup("ieee30-net3")
    scenario = ScenarioSpec(
        scenario_id="sequential-same-pump",
        description="non-overlapping outages",
        pump_outages=(
            PumpOutage("335", 6 * 3600, 10 * 3600),
            PumpOutage("335", 12 * 3600, 18 * 3600),
        ),
    )
    validate_scenario(setup, scenario, _config())


def test_events_from_scenario_translates_outages_to_water_events():
    scenario = ScenarioSpec(
        scenario_id="translation",
        description="two pumps",
        pump_outages=(
            PumpOutage("~@Pump-1", 6 * 3600, 30 * 3600),
            PumpOutage("~@Pump-2", 12 * 3600, 30 * 3600),
        ),
    )
    events = _events_from_scenario(scenario)

    assert len(events) == 4
    disruptions = [event for event in events if event[1] == EventType.WATER_DISRUPTION]
    repairs = [event for event in events if event[1] == EventType.REPAIR_COMPLETE]
    assert len(disruptions) == 2
    assert len(repairs) == 2
    assert {event[3]["element_key"] for event in disruptions} == {
        "~@Pump-1",
        "~@Pump-2",
    }
    assert all(event[2] == "water" for event in events)
    assert all(event[3]["element_type"] == "pump" for event in events)
    assert sorted(event[0] for event in disruptions) == [6 * 3600, 12 * 3600]


def _result(scenario_id: str, resilience: float) -> ScenarioResult:
    metrics = DomainMetrics(
        service_id="water",
        mean_availability=resilience,
        min_availability=resilience,
        max_deficit=round(1.0 - resilience, 4),
        average_deficit=round(1.0 - resilience, 4),
        cumulative_deficit=0.0,
        resilience_score=resilience,
        t90_seconds=None,
        t90_recovered=False,
    )
    scenario = ScenarioSpec(scenario_id=scenario_id, description=scenario_id)
    return ScenarioResult(
        scenario=scenario,
        water=metrics,
        power=metrics,
        water_curve=object(),
        events_processed=1,
        manifest_hash="hash",
    )


def test_rank_scenarios_puts_most_severe_first():
    results = [
        _result("control", 1.0),
        _result("partial", 0.6),
        _result("severe", 0.3),
        _result("mild", 0.9),
    ]
    ranked = rank_scenarios_by_water_resilience(results)
    assert [r.scenario.scenario_id for r in ranked] == [
        "severe",
        "partial",
        "mild",
        "control",
    ]


def test_run_scenario_matrix_rejects_invalid_scenario_before_solving():
    setup = get_benchmark_setup("ieee30-net3")
    scenario = ScenarioSpec(
        scenario_id="bad",
        description="unmapped pump",
        pump_outages=(PumpOutage("nope", 6 * 3600, 12 * 3600),),
    )
    with pytest.raises(ValueError, match="not mapped"):
        run_scenario_matrix(setup, _config(), [scenario])
