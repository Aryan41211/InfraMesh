"""Recovery strategy comparison for the power->water cascade experiment.

Compares the existing recovery policies (FIFO, shortest-duration,
criticality-first, dependency-aware) on a multi-task repair scenario
derived from the power->water cascade. Uses the existing
recovery.Scheduler and recovery.policy modules — no new scheduling
algorithm is introduced.

The scenario models multiple simultaneous failures following the power
outage at bus 10:

* Line 12 repair (electrical): restores power to bus 10 and pump 335.
* Pump 335 restart (water): depends on line 12 power restoration.
* Water pipe inspection (water): independent repair.
* Transformer inspection (electrical): independent repair.

With multiple repair crews, different policies produce different
schedules, affecting makespan and total downtime.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from inframesh.domain.ids import AssetId
from inframesh.recovery.policy import (
    CriticalityFirstPolicy,
    DependencyAwarePolicy,
    FIFOPolicy,
    PolicyType,
    ShortestDurationPolicy,
)
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairTask
from inframesh.recovery.scheduler import Scheduler, ScheduleResult


# ---------------------------------------------------------------------------
# Scenario definition
# ---------------------------------------------------------------------------


@dataclass
class RepairScenario:
    """Definition of a multi-task repair scenario.

    Attributes:
        name: scenario name.
        tasks: list of repair tasks.
        resources: list of repair resources.
        depot_distances_km: travel distance matrix between depots.
    """

    name: str
    tasks: list[RepairTask]
    resources: list[RepairResource]
    depot_distances_km: dict[str, dict[str, float]] = field(
        default_factory=dict
    )


def _build_power_water_scenario() -> RepairScenario:
    """Build the power->water repair scenario.

    Models failures following the power outage at bus 10 (line 12
    removed at t=6h). Tasks:

    1. Line 12 repair (electrical, criticality 0.9): restores power to
       bus 10. Duration 4 h. No precedence.
    2. Pump 335 restart (water, criticality 0.8): depends on line 12
       power restoration. Duration 2 h. Precedence: task 1.
    3. Water pipe inspection (water, criticality 0.6): independent.
       Duration 6 h. No precedence.
    4. Transformer inspection (electrical, criticality 0.7): independent.
       Duration 3 h. No precedence.

    Resources: two electrical crews and one water crew, all at the same
    depot (zero travel time between them).

    All failures occur at t=6 h (when the outage begins).
    """
    failure_time = 6.0

    electrical_skill = Skill(name="electrical", proficiency=1.0)
    water_skill = Skill(name="water", proficiency=1.0)

    task_line12 = RepairTask(
        task_id="task:line_12_repair",
        asset_id=AssetId.from_source("pandapower:line", "idx:12"),
        required_skill="electrical",
        duration_hours=4.0,
        precedence_tasks=[],
        asset_criticality=0.9,
        failure_time_hours=failure_time,
    )
    task_pump335 = RepairTask(
        task_id="task:pump_335_restart",
        asset_id=AssetId.from_source("wntr:pump", "335"),
        required_skill="water",
        duration_hours=2.0,
        precedence_tasks=["task:line_12_repair"],
        asset_criticality=0.8,
        failure_time_hours=failure_time,
    )
    task_pipe = RepairTask(
        task_id="task:water_pipe_inspection",
        asset_id=AssetId.from_source("wntr:pipe", "pipe_101"),
        required_skill="water",
        duration_hours=6.0,
        precedence_tasks=[],
        asset_criticality=0.6,
        failure_time_hours=failure_time,
    )
    task_transformer = RepairTask(
        task_id="task:transformer_inspection",
        asset_id=AssetId.from_source("pandapower:transformer", "trafo_1"),
        required_skill="electrical",
        duration_hours=3.0,
        precedence_tasks=[],
        asset_criticality=0.7,
        failure_time_hours=failure_time,
    )

    tasks = [task_line12, task_pump335, task_pipe, task_transformer]

    resources = [
        RepairResource(
            resource_id="crew:elec_1",
            skill=electrical_skill,
            depot_id="depot:main",
        ),
        RepairResource(
            resource_id="crew:elec_2",
            skill=electrical_skill,
            depot_id="depot:main",
        ),
        RepairResource(
            resource_id="crew:water_1",
            skill=water_skill,
            depot_id="depot:main",
        ),
    ]

    return RepairScenario(
        name="power_water_cascade_repair",
        tasks=tasks,
        resources=resources,
    )


# ---------------------------------------------------------------------------
# Policy comparison
# ---------------------------------------------------------------------------


@dataclass
class PolicyComparisonResult:
    """Result of comparing recovery policies on one scenario.

    Attributes:
        scenario_name: name of the scenario.
        policy_results: mapping of policy type to ScheduleResult.
        best_policy_by_makespan: policy with shortest makespan.
        best_policy_by_downtime: policy with least total downtime.
        best_policy_by_utilization: policy with highest avg resource
            utilization.
    """

    scenario_name: str
    policy_results: dict[PolicyType, ScheduleResult]
    best_policy_by_makespan: Optional[PolicyType] = None
    best_policy_by_downtime: Optional[PolicyType] = None
    best_policy_by_utilization: Optional[PolicyType] = None


def compare_recovery_policies(
    scenario: Optional[RepairScenario] = None,
) -> PolicyComparisonResult:
    """Compare all recovery policies on the given scenario.

    Runs FIFO, shortest-duration, criticality-first, and dependency-aware
    policies on the same tasks and resources, then compares makespan,
    total downtime, and resource utilization.

    Args:
        scenario: repair scenario. Defaults to the power->water cascade
            scenario.

    Returns:
        A PolicyComparisonResult with per-policy results and rankings.
    """
    if scenario is None:
        scenario = _build_power_water_scenario()

    policies = [
        FIFOPolicy(),
        ShortestDurationPolicy(),
        CriticalityFirstPolicy(),
        DependencyAwarePolicy(),
    ]

    policy_results: dict[PolicyType, ScheduleResult] = {}

    for policy in policies:
        # Each policy needs fresh task/resource objects; the scheduler
        # records assignments on both, so sharing them would contaminate
        # the paired comparison.
        scheduler = Scheduler(
            policy=policy,
            resources=[
                RepairResource.from_dict(resource.to_dict())
                for resource in scenario.resources
            ],
            depot_distances_km=scenario.depot_distances_km,
        )
        for task in scenario.tasks:
            scheduler.add_task(RepairTask.from_dict(task.to_dict()))
        result = scheduler.schedule()
        policy_results[policy.policy_type] = result

    # Determine best policy by each metric.
    best_makespan = min(
        policy_results.keys(),
        key=lambda pt: policy_results[pt].makespan_hours,
    )
    best_downtime = min(
        policy_results.keys(),
        key=lambda pt: policy_results[pt].total_downtime_hours,
    )
    best_utilization = max(
        policy_results.keys(),
        key=lambda pt: sum(
            policy_results[pt].resource_utilization.values()
        )
        / len(policy_results[pt].resource_utilization),
    )

    return PolicyComparisonResult(
        scenario_name=scenario.name,
        policy_results=policy_results,
        best_policy_by_makespan=best_makespan,
        best_policy_by_downtime=best_downtime,
        best_policy_by_utilization=best_utilization,
    )


def format_comparison_report(
    result: PolicyComparisonResult,
) -> str:
    """Format a human-readable comparison report."""
    lines = [
        "=" * 70,
        f"RECOVERY POLICY COMPARISON: {result.scenario_name}",
        "=" * 70,
        "",
        f"{'Policy':<24} {'Makespan (h)':>14} {'Downtime (h)':>14} {'Avg Util.':>10}",
        "-" * 70,
    ]

    for pt, sr in result.policy_results.items():
        n_res = len(sr.resource_utilization)
        avg_util = (
            sum(sr.resource_utilization.values()) / n_res if n_res > 0 else 0.0
        )
        lines.append(
            f"{pt.value:<24} {sr.makespan_hours:>14.2f} "
            f"{sr.total_downtime_hours:>14.2f} {avg_util:>10.3f}"
        )

    lines.extend(
        [
            "",
            "Best by makespan:    "
            f"{result.best_policy_by_makespan.value if result.best_policy_by_makespan else 'N/A'}",
            "Best by downtime:    "
            f"{result.best_policy_by_downtime.value if result.best_policy_by_downtime else 'N/A'}",
            "Best by utilization: "
            f"{result.best_policy_by_utilization.value if result.best_policy_by_utilization else 'N/A'}",
            "",
            "Per-policy schedules:",
            "-" * 70,
        ]
    )

    for pt, sr in result.policy_results.items():
        lines.append(f"  {pt.value}:")
        for schedule in sr.policy_result.schedules:
            lines.append(
                f"    {schedule.task_id:<32} "
                f"{schedule.resource_id:<16} "
                f"t={schedule.start_time_hours:>6.1f}-{schedule.completion_time_hours:>6.1f} "
                f"({schedule.duration_hours:>4.1f}h)"
            )
        lines.append("")

    return "\n".join(lines)
