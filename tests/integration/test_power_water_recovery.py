"""Fast unit tests for experiments/power_water/recovery.py.

These tests do not run the full scheduler. They verify the scenario
definition, report formatting, and comparison logic structure.
"""

from __future__ import annotations

from inframesh.experiments.power_water.recovery import (
    _build_power_water_scenario,
    compare_recovery_policies,
    format_comparison_report,
)
from inframesh.recovery.policy import PolicyType


def test_scenario_has_tasks_and_resources():
    """The power-water scenario has tasks and resources defined."""
    scenario = _build_power_water_scenario()
    assert scenario.name == "power_water_cascade_repair"
    assert len(scenario.tasks) == 4
    assert len(scenario.resources) == 3


def test_scenario_task_precedence():
    """Pump 335 restart depends on line 12 repair."""
    scenario = _build_power_water_scenario()
    task_map = {t.task_id: t for t in scenario.tasks}
    pump_task = task_map["task:pump_335_restart"]
    line_task = task_map["task:line_12_repair"]
    assert "task:line_12_repair" in pump_task.precedence_tasks
    assert line_task.precedence_tasks == []


def test_scenario_resources_have_skills():
    """Resources have electrical and water skills."""
    scenario = _build_power_water_scenario()
    skills = {r.skill.name for r in scenario.resources}
    assert "electrical" in skills
    assert "water" in skills


def test_compare_all_policies():
    """All four recovery policies can be compared."""
    result = compare_recovery_policies()
    assert set(result.policy_results.keys()) == {
        PolicyType.FIFO,
        PolicyType.SHORTEST_DURATION,
        PolicyType.CRITICALITY_FIRST,
        PolicyType.DEPENDENCY_AWARE,
    }


def test_comparison_has_best_policies():
    """Comparison identifies best policy by each metric."""
    result = compare_recovery_policies()
    assert result.best_policy_by_makespan is not None
    assert result.best_policy_by_downtime is not None
    assert result.best_policy_by_utilization is not None


def test_comparison_results_well_formed():
    """All ScheduleResults have non-negative makespan and downtime."""
    result = compare_recovery_policies()
    for pt, sr in result.policy_results.items():
        assert sr.makespan_hours >= 0.0
        assert sr.total_downtime_hours >= 0.0
        assert sr.all_tasks_completed
        assert len(sr.resource_utilization) == 3


def test_format_report_contains_policy_names():
    """The formatted report contains all policy names."""
    result = compare_recovery_policies()
    report = format_comparison_report(result)
    for pt in PolicyType:
        assert pt.value in report
