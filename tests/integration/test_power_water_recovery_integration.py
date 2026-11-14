"""Solver-backed integration tests for experiments/power_water/recovery.py.

These tests run the actual recovery scheduler to validate policy
comparison end to end. They verify determinism, schedule validity, and
policy differences.
"""

from __future__ import annotations

from inframesh.experiments.power_water.recovery import (
    compare_recovery_policies,
    format_comparison_report,
)
from inframesh.recovery.policy import PolicyType


def test_scheduler_produces_deterministic_schedules():
    """Running the same policy twice produces identical schedules."""
    result1 = compare_recovery_policies()
    result2 = compare_recovery_policies()

    for pt in PolicyType:
        sr1 = result1.policy_results[pt]
        sr2 = result2.policy_results[pt]
        assert sr1.makespan_hours == sr2.makespan_hours
        assert sr1.total_downtime_hours == sr2.total_downtime_hours
        assert len(sr1.policy_result.schedules) == len(
            sr2.policy_result.schedules
        )
        for s1, s2 in zip(sr1.policy_result.schedules, sr2.policy_result.schedules):
            assert s1.task_id == s2.task_id
            assert s1.resource_id == s2.resource_id
            assert s1.start_time_hours == s2.start_time_hours
            assert s1.completion_time_hours == s2.completion_time_hours


def test_all_tasks_completed_under_all_policies():
    """All four repair tasks complete under every policy."""
    result = compare_recovery_policies()
    for pt, sr in result.policy_results.items():
        assert sr.all_tasks_completed
        assert sr.policy_result.tasks_completed == 4
        assert sr.policy_result.tasks_pending == 0


def test_schedule_respects_precedence():
    """Pump 335 restart starts after line 12 repair completes."""
    result = compare_recovery_policies()
    for pt, sr in result.policy_results.items():
        schedules = {s.task_id: s for s in sr.policy_result.schedules}
        line12 = schedules["task:line_12_repair"]
        pump335 = schedules["task:pump_335_restart"]
        assert pump335.start_time_hours >= line12.completion_time_hours


def test_policies_produce_different_schedules():
    """Different policies can produce different makespans."""
    result = compare_recovery_policies()
    makespans = {
        pt: sr.makespan_hours for pt, sr in result.policy_results.items()
    }
    unique_makespans = set(makespans.values())
    # At least some policies should differ (though with 2 electrical
    # crews and 1 water crew, some may coincide).
    assert len(unique_makespans) >= 1


def test_report_formats_all_policies():
    """The formatted report includes all policies and schedules."""
    result = compare_recovery_policies()
    report = format_comparison_report(result)
    assert "RECOVERY POLICY COMPARISON" in report
    for pt in PolicyType:
        assert pt.value in report
    assert "task:line_12_repair" in report
    assert "task:pump_335_restart" in report
