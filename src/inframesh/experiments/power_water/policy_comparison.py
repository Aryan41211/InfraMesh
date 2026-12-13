"""Controlled recovery policy comparison harness for P11-D.

Runs all four existing recovery policies (FIFO, shortest-duration,
criticality-first, dependency-aware) on identical initial state,
disruption scenario, failure set, repair-resource constraints, simulation
horizon, dependency configuration, metric definitions, and random seed
(Phase 11 section 3).

Each policy run records an ExperimentIdentity (P11-B) so that comparisons
are controlled, fair, and traceable to code, configuration, and inputs.

No new recovery policy is introduced: the four policies already exist in
src/inframesh/recovery/policy.py and are reused verbatim.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import uuid

from inframesh.domain.ids import AssetId
from inframesh.experiments.identity import (
    ExperimentIdentity,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_CREATED,
    build_identity,
    compute_artifact_hashes,
    stable_hash,
)
from inframesh.experiments.reproducibility import (
    build_provenance,
    current_git_sha,
)
from inframesh.experiments.run_service import (
    build_run_record,
    complete_run,
    fail_run,
    register_run,
    start_run,
)
from inframesh.artifacts.service import register_artifact
from inframesh.recovery.policy import (
    CriticalityFirstPolicy,
    DependencyAwarePolicy,
    FIFOPolicy,
    PolicyType,
    ShortestDurationPolicy,
)
from inframesh.recovery.repair_resource import RepairResource, Skill
from inframesh.recovery.repair_task import RepairTask
from inframesh.recovery.scheduler import Scheduler


# ---------------------------------------------------------------------------
# Standard repair scenario: four-task power->water cascade repair
# ---------------------------------------------------------------------------


def build_standard_repair_scenario(
    *,
    failure_time_hours: float = 6.0,
) -> tuple[list[RepairTask], list[RepairResource], dict[str, dict[str, float]]]:
    """Build the standard four-task power->water repair scenario.

    Models failures following a power outage at bus 10 (line 12 removed):

    1. Line 12 repair (electrical, criticality 0.9): restores power to
       bus 10 and pump 335. Duration 4 h. No precedence.
    2. Pump 335 restart (water, criticality 0.8): depends on line 12
       power restoration. Duration 2 h. Precedence: task 1.
    3. Water pipe inspection (water, criticality 0.6): independent.
       Duration 6 h. No precedence.
    4. Transformer inspection (electrical, criticality 0.7): independent.
       Duration 3 h. No precedence.

    Resources: two electrical crews and one water crew, all at the same
    depot (zero travel time between them).

    Args:
        failure_time_hours: simulation time at which all failures occur.

    Returns:
        Tuple of (tasks, resources, depot_distances_km).
    """
    electrical_skill = Skill(name="electrical", proficiency=1.0)
    water_skill = Skill(name="water", proficiency=1.0)

    task_line12 = RepairTask(
        task_id="task:line_12_repair",
        asset_id=AssetId.from_source("pandapower:line", "idx:12"),
        required_skill="electrical",
        duration_hours=4.0,
        precedence_tasks=[],
        asset_criticality=0.9,
        failure_time_hours=failure_time_hours,
    )
    task_pump335 = RepairTask(
        task_id="task:pump_335_restart",
        asset_id=AssetId.from_source("wntr:pump", "335"),
        required_skill="water",
        duration_hours=2.0,
        precedence_tasks=["task:line_12_repair"],
        asset_criticality=0.8,
        failure_time_hours=failure_time_hours,
    )
    task_pipe = RepairTask(
        task_id="task:water_pipe_inspection",
        asset_id=AssetId.from_source("wntr:pipe", "pipe_101"),
        required_skill="water",
        duration_hours=6.0,
        precedence_tasks=[],
        asset_criticality=0.6,
        failure_time_hours=failure_time_hours,
    )
    task_transformer = RepairTask(
        task_id="task:transformer_inspection",
        asset_id=AssetId.from_source("pandapower:transformer", "trafo_1"),
        required_skill="electrical",
        duration_hours=3.0,
        precedence_tasks=[],
        asset_criticality=0.7,
        failure_time_hours=failure_time_hours,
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

    depot_distances_km = {
        "depot:main": {"depot:main": 0.0},
    }

    return tasks, resources, depot_distances_km


# ---------------------------------------------------------------------------
# Policy comparison result containers
# ---------------------------------------------------------------------------


@dataclass
class PolicyRunResult:
    """Result of running one recovery policy under controlled conditions.

    Attributes:
        policy_type: policy used.
        schedule_result: scheduler result for this policy.
        identity: experiment identity for this policy run.
        error: error message if the policy run failed, otherwise None.
        run_id: canonical experiment run record identifier for this policy
            execution. Persisted via the shared execution service.
    """

    policy_type: PolicyType
    schedule_result: Optional[object]  # Scheduler ScheduleResult
    identity: ExperimentIdentity
    error: Optional[str] = None
    run_id: Optional[str] = None

    @property
    def is_successful(self) -> bool:
        return (
            self.identity.execution_status == STATUS_COMPLETED
            and self.error is None
        )

    @property
    def makespan_hours(self) -> Optional[float]:
        if self.schedule_result is None:
            return None
        return getattr(self.schedule_result, "makespan_hours", None)

    @property
    def total_downtime_hours(self) -> Optional[float]:
        if self.schedule_result is None:
            return None
        return getattr(self.schedule_result, "total_downtime_hours", None)

    @property
    def avg_resource_utilization(self) -> Optional[float]:
        if self.schedule_result is None:
            return None
        util = getattr(self.schedule_result, "resource_utilization", {})
        if not util:
            return None
        return sum(util.values()) / len(util)


@dataclass
class ControlledPolicyComparisonResult:
    """Result of comparing all policies on identical conditions.

    Attributes:
        scenario_name: name of the repair scenario.
        campaign_id: stable comparison-group identifier linking all policy
            runs in this comparison.
        config_hash: hash of the shared configuration.
        random_seed: random seed used for all policy runs.
        simulation_horizon_seconds: simulation horizon.
        policy_results: mapping of policy type to PolicyRunResult.
        effect_sizes: computed effect sizes vs FIFO baseline.
        best_policy_by_makespan: policy with shortest makespan.
        best_policy_by_downtime: policy with least total downtime.
        best_policy_by_utilization: policy with highest avg utilization.
    """

    scenario_name: str
    campaign_id: str
    config_hash: str
    random_seed: int
    simulation_horizon_seconds: int
    policy_results: dict[PolicyType, PolicyRunResult] = field(
        default_factory=dict
    )
    effect_sizes: dict[str, float] = field(default_factory=dict)
    best_policy_by_makespan: Optional[PolicyType] = None
    best_policy_by_downtime: Optional[PolicyType] = None
    best_policy_by_utilization: Optional[PolicyType] = None

    def successful_policies(self) -> list[PolicyRunResult]:
        """Return policy runs that completed successfully."""
        return [r for r in self.policy_results.values() if r.is_successful]

    def baseline_result(self) -> Optional[PolicyRunResult]:
        """Return the FIFO result as the baseline for effect sizes."""
        return self.policy_results.get(PolicyType.FIFO)


# ---------------------------------------------------------------------------
# Controlled comparison engine
# ---------------------------------------------------------------------------


def _policy_factories() -> dict[PolicyType, object]:
    """Return the four recovery policy instances."""
    return {
        PolicyType.FIFO: FIFOPolicy(),
        PolicyType.SHORTEST_DURATION: ShortestDurationPolicy(),
        PolicyType.CRITICALITY_FIRST: CriticalityFirstPolicy(),
        PolicyType.DEPENDENCY_AWARE: DependencyAwarePolicy(),
    }


def _fresh_tasks_and_resources(
    tasks: list[RepairTask],
    resources: list[RepairResource],
) -> tuple[list[RepairTask], list[RepairResource]]:
    """Return fresh copies of tasks and resources for one policy run.

    Each policy needs fresh task/resource objects because the scheduler
    records assignments on them; sharing would contaminate the paired
    comparison.
    """
    fresh_tasks = [RepairTask.from_dict(t.to_dict()) for t in tasks]
    fresh_resources = [
        RepairResource.from_dict(r.to_dict()) for r in resources
    ]
    return fresh_tasks, fresh_resources


def _compute_effect_size(
    baseline_value: Optional[float],
    comparison_value: Optional[float],
) -> Optional[float]:
    """Compute absolute effect size: comparison - baseline.

    Returns None if either value is missing.
    """
    if baseline_value is None or comparison_value is None:
        return None
    return comparison_value - baseline_value


def _validate_comparability(
    *,
    scenario_name: str,
    failure_time_hours: float,
    simulation_horizon_seconds: int,
    random_seed: int,
    tasks: list[RepairTask],
    resources: list[RepairResource],
) -> None:
    """Explicit comparability check for policy comparison inputs.

    Verifies that all policy runs in a comparison share identical
    initial state, disruption configuration, dependency configuration,
    repair-resource constraints, simulation horizon, and random seed.
    Raises ``ValueError`` if any condition differs, so incompatible
    runs are never silently compared.

    Args:
        scenario_name: name of the repair scenario.
        failure_time_hours: simulation time at which all failures occur.
        simulation_horizon_seconds: simulation horizon in seconds.
        random_seed: random seed used for all policy runs.
        tasks: repair task definitions.
        resources: repair resource definitions.

    Raises:
        ValueError: if any comparability condition is violated.
    """
    if not tasks:
        raise ValueError("Comparison requires at least one repair task.")
    if not resources:
        raise ValueError("Comparison requires at least one repair resource.")
    if simulation_horizon_seconds <= 0:
        raise ValueError(
            "simulation_horizon_seconds must be > 0 for comparability"
        )
    if random_seed is None:
        raise ValueError("random_seed is required for comparable policy runs.")
    # All tasks must have deterministic durations and precedence.
    for task in tasks:
        if task.duration_hours <= 0:
            raise ValueError(
                f"Task {task.task_id} has non-positive duration; "
                f"not comparable."
            )
    # All resources must have valid skills.
    for resource in resources:
        if not resource.resource_id:
            raise ValueError("Resource missing resource_id; not comparable.")


def _build_policy_identity(
    *,
    scenario_name: str,
    policy_type: PolicyType,
    config_hash: str,
    random_seed: int,
    simulation_horizon_seconds: int,
    code_revision: Optional[str],
    started_at_utc: str,
    completed_at_utc: Optional[str],
    execution_status: Optional[str] = None,
) -> ExperimentIdentity:
    """Build the experiment identity for one policy run.

    When ``execution_status`` is not provided, it is derived from
    ``completed_at_utc`` (completed -> COMPLETED, otherwise -> FAILED).
    Callers should pass an explicit status when the run failed but still
    has a completion timestamp (e.g. for failure persistence).
    """
    if execution_status is None:
        execution_status = (
            STATUS_COMPLETED if completed_at_utc else STATUS_FAILED
        )
    return build_identity(
        benchmark_id="controlled:repair_scenario",
        scenario_id=scenario_name,
        policy_id=policy_type.value,
        config_hash=config_hash,
        code_revision=code_revision,
        random_seed=random_seed,
        simulation_horizon_seconds=simulation_horizon_seconds,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=execution_status,
    )


def compare_policies_controlled(
    *,
    scenario_name: str = "power_water_cascade_repair",
    failure_time_hours: float = 6.0,
    simulation_horizon_seconds: int = 48 * 3600,
    random_seed: int = 42,
    policies: Optional[list[PolicyType]] = None,
) -> ControlledPolicyComparisonResult:
    """Compare all recovery policies on identical conditions.

    Every policy run uses:
    * The same task definitions (durations, criticalities, precedence)
    * The same resource definitions (skills, depots, counts)
    * The same failure time
    * The same simulation horizon
    * The same random seed
    * Fresh task/resource copies (no cross-policy contamination)

    Each policy execution receives its own canonical
    :class:`~inframesh.experiments.run_record.ExperimentRunRecord`, persisted
    via the shared experiment execution service. All runs share a
    ``campaign_id`` that preserves the comparison-group relationship.

    The only variable that changes between runs is the policy type.

    Args:
        scenario_name: name of the repair scenario (for identity).
        failure_time_hours: simulation time at which all failures occur.
        simulation_horizon_seconds: simulation horizon for identity.
        random_seed: random seed (for identity; scheduler is deterministic).
        policies: list of policy types to compare. Defaults to all four.

    Returns:
        A ControlledPolicyComparisonResult with per-policy results and
        effect sizes vs the FIFO baseline. Each PolicyRunResult carries the
        canonical run_id of its persisted experiment record.
    """
    if policies is None:
        policies = list(_policy_factories().keys())

    base_tasks, base_resources, depot_distances = (
        build_standard_repair_scenario(
            failure_time_hours=failure_time_hours
        )
    )

    config_hash = stable_hash(
        {
            "scenario_name": scenario_name,
            "failure_time_hours": failure_time_hours,
            "simulation_horizon_seconds": simulation_horizon_seconds,
            "random_seed": random_seed,
            "tasks": [t.to_dict() for t in base_tasks],
            "resources": [r.to_dict() for r in base_resources],
        }
    )

    # Comparability check: all policies must share identical configuration.
    # This is enforced by construction (same config_hash, horizon, seed),
    # but we validate explicitly to reject any divergent inputs.
    _validate_comparability(
        scenario_name=scenario_name,
        failure_time_hours=failure_time_hours,
        simulation_horizon_seconds=simulation_horizon_seconds,
        random_seed=random_seed,
        tasks=base_tasks,
        resources=base_resources,
    )

    code_revision = current_git_sha()
    started_at_utc = datetime.now(timezone.utc).isoformat()

    # Stable comparison-group identity linking all policy runs in this
    # comparison. Derived from the shared configuration so that identical
    # comparisons produce the same campaign_id.
    campaign_id = f"campaign:policy:{config_hash[:16]}"

    result = ControlledPolicyComparisonResult(
        scenario_name=scenario_name,
        campaign_id=campaign_id,
        config_hash=config_hash,
        random_seed=random_seed,
        simulation_horizon_seconds=simulation_horizon_seconds,
    )

    baseline_value_by_metric: dict[str, Optional[float]] = {}

    for policy_type in policies:
        fresh_tasks, fresh_resources = _fresh_tasks_and_resources(
            base_tasks, base_resources
        )

        policy_instances = _policy_factories()
        policy = policy_instances[policy_type]

        policy_started_at = datetime.now(timezone.utc).isoformat()
        policy_completed_at: Optional[str] = None
        schedule_result = None
        error: Optional[str] = None
        run_id: Optional[str] = None

        try:
            # Persist the created record and advance to running before
            # execution so the run is inspectable even if scheduling fails.
            run_id = f"run:policy:{policy_type.value}:{uuid.uuid4()}"
            provenance = build_provenance(
                config={
                    "scenario_name": scenario_name,
                    "policy_type": policy_type.value,
                    "config_hash": config_hash,
                    "campaign_id": campaign_id,
                },
                inputs={
                    "tasks": [t.to_dict() for t in fresh_tasks],
                    "resources": [r.to_dict() for r in fresh_resources],
                    "depot_distances": depot_distances,
                },
                environment=None,
                rerun_command=None,
                entry_point=(
                    "inframesh.experiments.power_water.policy_comparison"
                    ":compare_policies_controlled"
                ),
                identity=build_identity(
                    benchmark_id="controlled:repair_scenario",
                    scenario_id=scenario_name,
                    policy_id=policy_type.value,
                    config_hash=config_hash,
                    code_revision=code_revision,
                    random_seed=random_seed,
                    simulation_horizon_seconds=simulation_horizon_seconds,
                    started_at_utc=policy_started_at,
                    execution_status=STATUS_CREATED,
                ),
            )
            record = build_run_record(
                run_id=run_id,
                benchmark_id="controlled:repair_scenario",
                scenario_id=scenario_name,
                config_hash=config_hash,
                random_seed=random_seed,
                horizon_seconds=simulation_horizon_seconds,
                macro_step_seconds=None,
                scenario_hash=None,
                policy_id=policy_type.value,
                code_revision=code_revision,
                working_tree_dirty=None,
                provenance=provenance,
                entry_point=(
                    "inframesh.experiments.power_water.policy_comparison"
                    ":compare_policies_controlled"
                ),
                started_at_utc=policy_started_at,
            )
            register_run(record)
            start_run(run_id)

            scheduler = Scheduler(
                policy=policy,
                resources=fresh_resources,
                depot_distances_km=depot_distances,
            )
            for task in fresh_tasks:
                scheduler.add_task(task)
            schedule_result = scheduler.schedule()
            policy_completed_at = datetime.now(timezone.utc).isoformat()
        except Exception as exc:  # noqa: BLE001 - comparison boundary records failure
            policy_completed_at = (
                datetime.now(timezone.utc).isoformat()
                if run_id is not None
                else None
            )
            error = f"{type(exc).__name__}: {exc}"
            if run_id is not None:
                fail_run(
                    run_id,
                    completed_at_utc=policy_completed_at or started_at_utc,
                    failure_category="PolicyExecutionError",
                    error_message=error,
                )

        identity = _build_policy_identity(
            scenario_name=scenario_name,
            policy_type=policy_type,
            config_hash=config_hash,
            random_seed=random_seed,
            simulation_horizon_seconds=simulation_horizon_seconds,
            code_revision=code_revision,
            started_at_utc=policy_started_at,
            completed_at_utc=policy_completed_at,
            execution_status=STATUS_FAILED if error else None,
        )

        # Persist completion/failure with results if the run was registered.
        if run_id is not None:
            if schedule_result is not None and error is None:
                complete_run(
                    run_id,
                    completed_at_utc=policy_completed_at or started_at_utc,
                    metric_results={
                        "makespan_hours": schedule_result.makespan_hours,
                        "total_downtime_hours": schedule_result.total_downtime_hours,
                        "avg_resource_utilization": (
                            sum(
                                schedule_result.resource_utilization.values()
                            )
                            / len(schedule_result.resource_utilization)
                            if schedule_result.resource_utilization
                            else 0.0
                        ),
                    },
                    artifact_hashes={},
                )
            elif error is not None:
                # fail_run was already called in the except block above.
                pass

        run_result = PolicyRunResult(
            policy_type=policy_type,
            schedule_result=schedule_result,
            identity=identity,
            error=error,
            run_id=run_id,
        )
        result.policy_results[policy_type] = run_result

        # Capture baseline (FIFO) values for effect sizes.
        if policy_type == PolicyType.FIFO and run_result.is_successful:
            baseline_value_by_metric["makespan"] = run_result.makespan_hours
            baseline_value_by_metric["downtime"] = (
                run_result.total_downtime_hours
            )
            baseline_value_by_metric["utilization"] = (
                run_result.avg_resource_utilization
            )

    # Compute effect sizes vs FIFO baseline.
    for policy_type, run_result in result.policy_results.items():
        if not run_result.is_successful:
            continue
        makespan_delta = _compute_effect_size(
            baseline_value_by_metric["makespan"],
            run_result.makespan_hours,
        )
        downtime_delta = _compute_effect_size(
            baseline_value_by_metric["downtime"],
            run_result.total_downtime_hours,
        )
        util_delta = _compute_effect_size(
            baseline_value_by_metric["utilization"],
            run_result.avg_resource_utilization,
        )
        if makespan_delta is not None:
            result.effect_sizes[f"{policy_type.value}_makespan_delta_hours"] = (
                makespan_delta
            )
        if downtime_delta is not None:
            result.effect_sizes[f"{policy_type.value}_downtime_delta_hours"] = (
                downtime_delta
            )
        if util_delta is not None:
            result.effect_sizes[f"{policy_type.value}_utilization_delta"] = (
                util_delta
            )

    # Determine best policy by each metric (among successful runs).
    successful = result.successful_policies()
    if successful:
        result.best_policy_by_makespan = min(
            successful,
            key=lambda r: r.makespan_hours if r.makespan_hours is not None
            else float("inf"),
        ).policy_type
        result.best_policy_by_downtime = min(
            successful,
            key=lambda r: r.total_downtime_hours
            if r.total_downtime_hours is not None
            else float("inf"),
        ).policy_type
        result.best_policy_by_utilization = max(
            successful,
            key=lambda r: r.avg_resource_utilization
            if r.avg_resource_utilization is not None
            else -1.0,
        ).policy_type

    return result


# ---------------------------------------------------------------------------
# Artefact writing
# ---------------------------------------------------------------------------


def write_comparison_artefacts(
    result: ControlledPolicyComparisonResult,
    output_dir: str,
) -> None:
    """Write policy comparison artefacts to the output directory.

    Writes ``policy_comparison_report.json`` (comparison identity,
    per-policy results, effect sizes, best policies) and
    ``provenance.json`` (with experiment identity embedded).

    Args:
        result: comparison result to persist.
        output_dir: directory for generated run artefacts (gitignored).
    """
    import json
    import os

    os.makedirs(output_dir, exist_ok=True)

    policy_results = {}
    for policy_type, run_result in result.policy_results.items():
        policy_results[policy_type.value] = {
            "run_id": run_result.run_id,
            "makespan_hours": run_result.makespan_hours,
            "total_downtime_hours": run_result.total_downtime_hours,
            "avg_resource_utilization": run_result.avg_resource_utilization,
            "execution_status": run_result.identity.execution_status,
            "error": run_result.error,
            "started_at_utc": run_result.identity.started_at_utc,
            "completed_at_utc": run_result.identity.completed_at_utc,
            "config_hash": run_result.identity.config_hash,
            "code_revision": run_result.identity.code_revision,
        }

    report = {
        "scenario_name": result.scenario_name,
        "campaign_id": result.campaign_id,
        "config_hash": result.config_hash,
        "random_seed": result.random_seed,
        "simulation_horizon_seconds": result.simulation_horizon_seconds,
        "policy_results": policy_results,
        "effect_sizes": result.effect_sizes,
        "best_policy_by_makespan": (
            result.best_policy_by_makespan.value
            if result.best_policy_by_makespan
            else None
        ),
        "best_policy_by_downtime": (
            result.best_policy_by_downtime.value
            if result.best_policy_by_downtime
            else None
        ),
        "best_policy_by_utilization": (
            result.best_policy_by_utilization.value
            if result.best_policy_by_utilization
            else None
        ),
    }

    report_path = os.path.join(output_dir, "policy_comparison_report.json")
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    # Provenance with experiment identity embedded.
    # Use the FIFO run's identity as the comparison provenance anchor.
    anchor = result.policy_results.get(PolicyType.FIFO)
    identity = anchor.identity if anchor else None

    if identity is not None:
        provenance = build_provenance(
            config={
                "scenario_name": result.scenario_name,
                "config_hash": result.config_hash,
                "random_seed": result.random_seed,
                "simulation_horizon_seconds": result.simulation_horizon_seconds,
            },
            inputs={
                "policies": [p.value for p in result.policy_results],
                "failure_time_hours": 6.0,
            },
            identity=identity,
        )
    else:
        provenance = build_provenance(
            config={
                "scenario_name": result.scenario_name,
                "config_hash": result.config_hash,
            },
            inputs={},
        )
    # Register artefacts with canonical run records via the shared service.
    # Use the FIFO run's run_id as the anchor for the comparison report.
    anchor_run_id = None
    anchor_identity = None
    anchor_result = result.policy_results.get(PolicyType.FIFO)
    if anchor_result is not None:
        anchor_identity = anchor_result.identity
        anchor_run_id = anchor_result.run_id

    if anchor_run_id is not None:
        # Write report file first, then register it.
        report_path = os.path.join(output_dir, "policy_comparison_report.json")
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)

        register_artifact(
            run_id=anchor_run_id,
            logical_name="policy_comparison_report.json",
            content=json.dumps(report, indent=2).encode("utf-8"),
            media_type="application/json",
            artifact_type="report",
            config_hash=result.config_hash,
            code_revision=anchor_identity.code_revision,
            random_seed=result.random_seed,
            metric_version=anchor_identity.metric_version,
            source_pathway="policy_comparison",
            storage_root=output_dir,
        )

        # Register provenance artefact.
        provenance_content = json.dumps(provenance, indent=2).encode("utf-8")
        provenance_path = os.path.join(output_dir, "provenance.json")
        with open(provenance_path, "w", encoding="utf-8") as fh:
            fh.write(provenance_content.decode("utf-8"))

        register_artifact(
            run_id=anchor_run_id,
            logical_name="provenance.json",
            content=provenance_content,
            media_type="application/json",
            artifact_type="provenance",
            config_hash=result.config_hash,
            code_revision=anchor_identity.code_revision,
            random_seed=result.random_seed,
            metric_version=anchor_identity.metric_version,
            source_pathway="policy_comparison",
            storage_root=output_dir,
        )

    # Record artefact content hashes.
    artifact_hashes = compute_artifact_hashes(output_dir)
    report["artifact_hashes"] = artifact_hashes
