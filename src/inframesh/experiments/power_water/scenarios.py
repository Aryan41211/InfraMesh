"""Controlled benchmark scenarios for Phase 11 research.

Defines scenario types required by Phase 11 section 2 (Category A):

* No-disruption control (all domains operational, full horizon)
* Single-domain disruption (power-only, water-only)
* Cross-domain disruption
* Multi-asset disruption
* Cascading failure (sequential multi-domain)
* Recovery-enabled scenario

Every scenario run records an :class:`ExperimentIdentity` (P11-B) so that
comparisons are controlled, fair, and traceable to code, configuration,
and inputs (Phase 11 section 3).

No new solver infrastructure is introduced: all scenarios reuse the
existing ``SimulationCoordinator``, domain adapters, and metrics modules.
Historical artefacts are never overwritten: each run writes to its own
output directory.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional
import uuid

from inframesh.domain.ids import AssetId
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import BenchmarkSetup
from inframesh.experiments.power_water.generic_runner import (
    ModeResult,
    _run_mode,
    run_coupled_scenario,
    run_experiment,
)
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
from inframesh.simulation.event import EventType


class ScenarioType(str, Enum):
    """Types of controlled benchmark scenarios."""

    NO_DISRUPTION_CONTROL = "no_disruption_control"
    SINGLE_DOMAIN_POWER = "single_domain_power"
    SINGLE_DOMAIN_WATER = "single_domain_water"
    CROSS_DOMAIN_DISRUPTION = "cross_domain_disruption"
    MULTI_ASSET_DISRUPTION = "multi_asset_disruption"
    CASCADING_FAILURE = "cascading_failure"
    RECOVERY_ENABLED = "recovery_enabled"


def _benchmark_id(setup: BenchmarkSetup) -> str:
    """Return a stable composite benchmark id for a setup."""
    return f"{setup.power_benchmark.id}:{setup.water_benchmark.id}"


def _config_hash(config: ExperimentConfig) -> str:
    """Return the stable config hash for an experiment configuration."""
    from dataclasses import asdict, is_dataclass

    config_data = asdict(config) if is_dataclass(config) else config
    return stable_hash({"config": config_data, "inputs": {}})


@dataclass(frozen=True)
class ScenarioResult:
    """Result of one controlled benchmark scenario run.

    Attributes:
        scenario_type: type of scenario that was run.
        benchmark_id: stable composite benchmark identifier.
        config: experiment configuration used for the run.
        mode_result: the per-mode result from the coordinator run, or
            ``None`` if the run failed before producing metrics.
        identity: experiment identity (provenance, timestamps, status,
            artifact hashes).
        error: error message if the run failed, otherwise ``None``.
    """

    scenario_type: ScenarioType
    benchmark_id: str
    config: ExperimentConfig
    mode_result: Optional[ModeResult]
    identity: ExperimentIdentity
    error: Optional[str] = None
    baseline_mode_result: Optional[ModeResult] = None
    recovery_policy: Optional[str] = None
    run_id: Optional[str] = None

    @property
    def is_successful(self) -> bool:
        """True when the run completed successfully with no error."""
        return (
            self.identity.execution_status == STATUS_COMPLETED
            and self.error is None
        )


def _build_control_identity(
    *,
    setup: BenchmarkSetup,
    config: ExperimentConfig,
    started_at_utc: str,
    completed_at_utc: Optional[str],
    code_revision: Optional[str],
) -> ExperimentIdentity:
    """Build the experiment identity for a control scenario run."""
    return build_identity(
        benchmark_id=_benchmark_id(setup),
        scenario_id=ScenarioType.NO_DISRUPTION_CONTROL.value,
        policy_id=None,
        config_hash=_config_hash(config),
        code_revision=code_revision,
        random_seed=config.seed,
        simulation_horizon_seconds=config.horizon_seconds,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=STATUS_COMPLETED if completed_at_utc else STATUS_FAILED,
    )


def run_control_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
) -> ScenarioResult:
    """Run a no-disruption control scenario.

    All domains operate for the full horizon with no disruption events.
    The pump coupling is registered but never triggered, so service
    availability remains at 1.0 throughout. This establishes the baseline
    (no loss) against which disruption scenarios are compared.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration. Defaults to
            :class:`ExperimentConfig` (48 h horizon, 1 h macro step,
            seed 42).

    Returns:
        A :class:`ScenarioResult` with the control run's ``ModeResult``
        and experiment identity.

    Raises:
        ValueError: if the coupling cannot be built for the setup.
    """
    if config is None:
        config = ExperimentConfig()

    run_id = f"run:scenario:no_disruption_control:{uuid.uuid4()}"
    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = _config_hash(config)
    benchmark_id = _benchmark_id(setup)
    scenario_id = ScenarioType.NO_DISRUPTION_CONTROL.value

    provenance = build_provenance(
        config={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "scenario_type": ScenarioType.NO_DISRUPTION_CONTROL.value,
        },
        inputs={
            "benchmark_id": benchmark_id,
            "scenario_id": scenario_id,
        },
        environment=None,
        rerun_command=None,
        entry_point=(
            "inframesh.experiments.power_water.scenarios:run_control_scenario"
        ),
        identity=build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario_id,
            policy_id=None,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=config.seed,
            simulation_horizon_seconds=config.horizon_seconds,
            started_at_utc=started_at_utc,
            execution_status=STATUS_CREATED,
        ),
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=config.seed,
        horizon_seconds=config.horizon_seconds,
        macro_step_seconds=config.macro_step_seconds,
        scenario_hash=None,
        policy_id=None,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        entry_point=(
            "inframesh.experiments.power_water.scenarios:run_control_scenario"
        ),
        started_at_utc=started_at_utc,
    )

    # Persist the created record and advance to running before execution.
    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    error: Optional[str] = None
    mode_result: Optional[ModeResult] = None

    try:
        mode_result = run_coupled_scenario(
            setup,
            config=config,
            line_outage=False,  # no disruption events: control baseline
        )
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        error = f"{type(exc).__name__}: {exc}"

    # Persist completion or failure.
    if error is not None:
        fail_run(
            run_id,
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            failure_category="ScenarioExecutionError",
            error_message=error,
        )
    else:
        assert mode_result is not None
        complete_run(
            run_id,
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            metric_results={
                "power_mean_availability": mode_result.power.mean_availability,
                "water_mean_availability": mode_result.water.mean_availability,
                "power_resilience_score": mode_result.power.resilience_score,
                "water_resilience_score": mode_result.water.resilience_score,
                "power_cumulative_deficit": mode_result.power.cumulative_deficit,
                "water_cumulative_deficit": mode_result.water.cumulative_deficit,
            },
            artifact_hashes={},
        )

    return ScenarioResult(
        scenario_type=ScenarioType.NO_DISRUPTION_CONTROL,
        benchmark_id=benchmark_id,
        config=config,
        mode_result=mode_result,
        identity=build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario_id,
            policy_id=None,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=config.seed,
            simulation_horizon_seconds=config.horizon_seconds,
            started_at_utc=started_at_utc,
            completed_at_utc=completed_at_utc,
            execution_status=STATUS_COMPLETED if error is None else STATUS_FAILED,
        ),
        error=error,
        run_id=run_id,
    )


def _build_single_domain_identity(
    *,
    setup: BenchmarkSetup,
    config: ExperimentConfig,
    scenario_id: str,
    started_at_utc: str,
    completed_at_utc: Optional[str],
    code_revision: Optional[str],
) -> ExperimentIdentity:
    """Build the experiment identity for a single-domain scenario run."""
    return build_identity(
        benchmark_id=_benchmark_id(setup),
        scenario_id=scenario_id,
        policy_id=None,
        config_hash=_config_hash(config),
        code_revision=code_revision,
        random_seed=config.seed,
        simulation_horizon_seconds=config.horizon_seconds,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=STATUS_COMPLETED if completed_at_utc else STATUS_FAILED,
    )


def run_single_domain_power_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
) -> ScenarioResult:
    """Run a single-domain power disruption scenario.

    Removes the configured power supply line (line outage) without any
    cross-domain coupling, so water service is unaffected. This isolates
    the power-domain degradation for comparison with cross-domain runs.

    The isolated mode of :func:`run_experiment` is used: the power line
    is removed at outage time and restored at repair time, but no pump
    coupling is active, so water availability remains at 1.0.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.

    Returns:
        A :class:`ScenarioResult` with the isolated-mode power disruption
        result and experiment identity.
    """
    if config is None:
        config = ExperimentConfig()

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()

    try:
        result = run_experiment(setup, config=config)
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        mode_result = result.isolated
        error = None
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        completed_at_utc = None
        mode_result = None
        error = f"{type(exc).__name__}: {exc}"

    identity = _build_single_domain_identity(
        setup=setup,
        config=config,
        scenario_id=ScenarioType.SINGLE_DOMAIN_POWER.value,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        code_revision=code_revision,
    )

    return ScenarioResult(
        scenario_type=ScenarioType.SINGLE_DOMAIN_POWER,
        benchmark_id=_benchmark_id(setup),
        config=config,
        mode_result=mode_result,
        identity=identity,
        error=error,
    )


def run_single_domain_water_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
) -> ScenarioResult:
    """Run a single-domain water disruption scenario.

    Disrupts the configured water pump at outage time and restores it at
    repair time, without any cross-domain coupling, so power service is
    unaffected. This isolates the water-domain degradation for comparison
    with cross-domain runs.

    Runs in isolated mode (no coupling) with water disruption and repair
    events scheduled on the water adapter.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.

    Returns:
        A :class:`ScenarioResult` with the isolated-mode water disruption
        result and experiment identity.
    """
    if config is None:
        config = ExperimentConfig()

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()

    try:
        pump_label = (
            setup.pump_mappings[0].pump_label if setup.pump_mappings else "335"
        )
        extra_events = [
            (
                config.outage_time_seconds,
                EventType.WATER_DISRUPTION,
                "water",
                {"element_type": "pump", "element_key": pump_label},
            ),
            (
                config.repair_time_seconds,
                EventType.REPAIR_COMPLETE,
                "water",
                {"element_type": "pump", "element_key": pump_label},
            ),
        ]
        mode_result = _run_mode(
            config,
            setup,
            "isolated",
            extra_events=extra_events,
            line_outage=False,
        )
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = None
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        completed_at_utc = None
        mode_result = None
        error = f"{type(exc).__name__}: {exc}"

    identity = _build_single_domain_identity(
        setup=setup,
        config=config,
        scenario_id=ScenarioType.SINGLE_DOMAIN_WATER.value,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        code_revision=code_revision,
    )

    return ScenarioResult(
        scenario_type=ScenarioType.SINGLE_DOMAIN_WATER,
        benchmark_id=_benchmark_id(setup),
        config=config,
        mode_result=mode_result,
        identity=identity,
        error=error,
    )


def _asset_disruption_event(
    *,
    time_seconds: float,
    event_type: EventType,
    target_adapter: str,
    element_type: str,
    element_key: str,
) -> tuple[float, EventType, str, dict]:
    """Build one disruption/repair event tuple for extra_events.

    Args:
        time_seconds: simulation time at which the event occurs.
        event_type: type of event (WATER_DISRUPTION, REPAIR_COMPLETE,
            POWER_DISRUPTION).
        target_adapter: adapter to receive the event ("power" or "water").
        element_type: type of element ("line", "pump", "pipe").
        element_key: identifier of the element (index or label).

    Returns:
        A tuple suitable for the ``extra_events`` parameter of
        :func:`run_coupled_scenario`.
    """
    return (
        time_seconds,
        event_type,
        target_adapter,
        {"element_type": element_type, "element_key": element_key},
    )


def run_multi_asset_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
    extra_disruptions: Optional[
        list[tuple[float, EventType, str, str, str]]
    ] = None,
) -> ScenarioResult:
    """Run a multi-asset disruption scenario.

    Simultaneously disrupts multiple assets across domains: the configured
    power supply line (line outage) plus any additional disruptions
    supplied via ``extra_disruptions`` (e.g. a water pump disruption at the
    same time). Runs in coupled mode so cross-domain effects are captured.

    This scenario models the situation where multiple assets fail at once,
    which is more severe than any single-domain disruption and is required
    for RQ1 (cross-domain amplification) and RQ2 (dependency structure
    contribution to cascading degradation).

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.
        extra_disruptions: list of
            ``(time_seconds, event_type, target_adapter, element_type,
            element_key)`` tuples for additional simultaneous disruptions.

    Returns:
        A :class:`ScenarioResult` with the coupled-mode multi-asset
        disruption result and experiment identity.
    """
    if config is None:
        config = ExperimentConfig()

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()

    try:
        extra_events: list[tuple[float, EventType, str, dict]] = []
        if extra_disruptions:
            for (
                time_seconds,
                event_type,
                target_adapter,
                element_type,
                element_key,
            ) in extra_disruptions:
                extra_events.append(
                    _asset_disruption_event(
                        time_seconds=time_seconds,
                        event_type=event_type,
                        target_adapter=target_adapter,
                        element_type=element_type,
                        element_key=element_key,
                    )
                )

        mode_result = run_coupled_scenario(
            setup,
            config=config,
            line_outage=True,  # power supply line outage
            extra_events=extra_events,  # additional simultaneous disruptions
        )
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = None
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        completed_at_utc = None
        mode_result = None
        error = f"{type(exc).__name__}: {exc}"

    identity = build_identity(
        benchmark_id=_benchmark_id(setup),
        scenario_id=ScenarioType.MULTI_ASSET_DISRUPTION.value,
        policy_id=None,
        config_hash=_config_hash(config),
        code_revision=code_revision,
        random_seed=config.seed,
        simulation_horizon_seconds=config.horizon_seconds,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=STATUS_COMPLETED if completed_at_utc else STATUS_FAILED,
    )

    return ScenarioResult(
        scenario_type=ScenarioType.MULTI_ASSET_DISRUPTION,
        benchmark_id=_benchmark_id(setup),
        config=config,
        mode_result=mode_result,
        identity=identity,
        error=error,
    )


def run_cascading_failure_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
    cascade_delay_seconds: float = 3600.0,
) -> ScenarioResult:
    """Run a cascading failure scenario with sequential multi-domain disruptions.

    Models a true cascade: the primary power line outage occurs at outage
    time, and a secondary water pump disruption occurs after
    ``cascade_delay_seconds`` (simulating the cascade propagating to the
    water domain and then compounding with an independent water failure).
    Both are restored at repair time. Runs in coupled mode so cross-domain
    effects are captured.

    This scenario is required for RQ1 (how interdependent networks amplify
    disruptions) and RQ2 (which dependency structures contribute most to
    cascading service degradation). Unlike the multi-asset scenario where
    all assets fail simultaneously, the cascading scenario introduces
    sequential timing so that the cascade propagation can be observed.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.
        cascade_delay_seconds: delay between the primary power outage and
            the secondary water disruption. Defaults to 1 hour.

    Returns:
        A :class:`ScenarioResult` with the coupled-mode cascading failure
        result and experiment identity.
    """
    if config is None:
        config = ExperimentConfig()

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()

    try:
        pump_label = (
            setup.pump_mappings[0].pump_label if setup.pump_mappings else "335"
        )
        # Secondary water disruption after the cascade delay, and its
        # repair at the same time as the power repair.
        extra_events = [
            _asset_disruption_event(
                time_seconds=config.outage_time_seconds + cascade_delay_seconds,
                event_type=EventType.WATER_DISRUPTION,
                target_adapter="water",
                element_type="pump",
                element_key=pump_label,
            ),
            _asset_disruption_event(
                time_seconds=config.repair_time_seconds,
                event_type=EventType.REPAIR_COMPLETE,
                target_adapter="water",
                element_type="pump",
                element_key=pump_label,
            ),
        ]

        mode_result = run_coupled_scenario(
            setup,
            config=config,
            line_outage=True,  # primary power line outage
            extra_events=extra_events,  # secondary water disruption cascade
        )
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = None
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        completed_at_utc = None
        mode_result = None
        error = f"{type(exc).__name__}: {exc}"

    identity = build_identity(
        benchmark_id=_benchmark_id(setup),
        scenario_id=ScenarioType.CASCADING_FAILURE.value,
        policy_id=None,
        config_hash=_config_hash(config),
        code_revision=code_revision,
        random_seed=config.seed,
        simulation_horizon_seconds=config.horizon_seconds,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=STATUS_COMPLETED if completed_at_utc else STATUS_FAILED,
    )

    return ScenarioResult(
        scenario_type=ScenarioType.CASCADING_FAILURE,
        benchmark_id=_benchmark_id(setup),
        config=config,
        mode_result=mode_result,
        identity=identity,
        error=error,
    )


def run_recovery_enabled_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
    policy_type: PolicyType = PolicyType.DEPENDENCY_AWARE,
) -> ScenarioResult:
    """Run a recovery-enabled simulation scenario.

    Runs a disruption scenario with recovery: repair tasks are created
    from disrupted assets, scheduled by the recovery scheduler, and repair
    completion events are fed back into the simulation. Compares the
    recovery-enabled result against the baseline (fixed repair time)
    result.

    This scenario is required for RQ3 (how recovery allocation policies
    affect service restoration and cumulative service loss) and RQ4
    (under what conditions dependency-aware recovery outperforms simpler
    policies).

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.
        policy_type: recovery policy to use for scheduling repairs.

    Returns:
        A :class:`ScenarioResult` with the recovery-enabled run's result
        as ``mode_result``, the baseline (no recovery) result as
        ``baseline_mode_result``, and the policy name as
        ``recovery_policy``.
    """
    if config is None:
        config = ExperimentConfig()

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()

    try:
        # Step 1: Run baseline disruption (fixed repair time, no recovery
        # policy applied).
        baseline_result = run_coupled_scenario(
            setup,
            config=config,
            line_outage=True,
        )

        # Step 2: Create repair tasks from disrupted assets.
        outage_hours = config.outage_time_seconds / 3600.0
        repair_duration_hours = 2.0

        pump_label = (
            setup.pump_mappings[0].pump_label if setup.pump_mappings else "335"
        )

        task_line = RepairTask(
            task_id=f"repair:line_{setup.line_index}",
            asset_id=AssetId.from_source(
                "pandapower:line", f"idx:{setup.line_index}"
            ),
            required_skill="electrical",
            duration_hours=repair_duration_hours,
            precedence_tasks=[],
            asset_criticality=0.9,
            failure_time_hours=outage_hours,
        )
        task_pump = RepairTask(
            task_id=f"repair:pump_{pump_label}",
            asset_id=AssetId.from_source("wntr:pump", pump_label),
            required_skill="water",
            duration_hours=repair_duration_hours,
            precedence_tasks=[task_line.task_id],
            asset_criticality=0.8,
            failure_time_hours=outage_hours,
        )

        # Step 3: Run recovery scheduler to determine repair order/timing.
        electrical_skill = Skill(name="electrical", proficiency=1.0)
        water_skill = Skill(name="water", proficiency=1.0)
        resources = [
            RepairResource(
                resource_id="crew:elec_1",
                skill=electrical_skill,
                depot_id="depot:main",
            ),
            RepairResource(
                resource_id="crew:water_1",
                skill=water_skill,
                depot_id="depot:main",
            ),
        ]

        policy_map = {
            PolicyType.FIFO: FIFOPolicy(),
            PolicyType.SHORTEST_DURATION: ShortestDurationPolicy(),
            PolicyType.CRITICALITY_FIRST: CriticalityFirstPolicy(),
            PolicyType.DEPENDENCY_AWARE: DependencyAwarePolicy(),
        }
        policy = policy_map[policy_type]

        scheduler = Scheduler(
            policy=policy,
            resources=resources,
            depot_distances_km={
                "depot:main": {"depot:main": 0.0},
            },
        )
        scheduler.add_task(task_line)
        scheduler.add_task(task_pump)
        schedule_result = scheduler.schedule()

        # Step 4: Convert schedule to extra_events (repair completion at
        # scheduler-determined times).
        line_completion_hours = None
        pump_completion_hours = None
        for schedule_entry in schedule_result.policy_result.schedules:
            if schedule_entry.task_id == task_line.task_id:
                line_completion_hours = schedule_entry.completion_time_hours
            elif schedule_entry.task_id == task_pump.task_id:
                pump_completion_hours = schedule_entry.completion_time_hours

        extra_events = []
        if line_completion_hours is not None:
            extra_events.append(
                _asset_disruption_event(
                    time_seconds=line_completion_hours * 3600.0,
                    event_type=EventType.REPAIR_COMPLETE,
                    target_adapter="power",
                    element_type="line",
                    element_key=str(setup.line_index),
                )
            )
        if pump_completion_hours is not None:
            extra_events.append(
                _asset_disruption_event(
                    time_seconds=pump_completion_hours * 3600.0,
                    event_type=EventType.REPAIR_COMPLETE,
                    target_adapter="water",
                    element_type="pump",
                    element_key=pump_label,
                )
            )

        # Step 5: Run recovery-enabled simulation with scheduler-based
        # repair events.
        recovery_result = run_coupled_scenario(
            setup,
            config=config,
            line_outage=True,
            extra_events=extra_events,
        )

        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = None
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        completed_at_utc = None
        baseline_result = None
        recovery_result = None
        error = f"{type(exc).__name__}: {exc}"

    identity = build_identity(
        benchmark_id=_benchmark_id(setup),
        scenario_id=ScenarioType.RECOVERY_ENABLED.value,
        policy_id=policy_type.value,
        config_hash=_config_hash(config),
        code_revision=code_revision,
        random_seed=config.seed,
        simulation_horizon_seconds=config.horizon_seconds,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=STATUS_COMPLETED if completed_at_utc else STATUS_FAILED,
    )

    return ScenarioResult(
        scenario_type=ScenarioType.RECOVERY_ENABLED,
        benchmark_id=_benchmark_id(setup),
        config=config,
        mode_result=recovery_result,
        identity=identity,
        error=error,
        baseline_mode_result=baseline_result,
        recovery_policy=policy_type.value,
    )


def _validate_scenario_type(scenario_type: ScenarioType) -> None:
    """Validate that the scenario type is implemented.

    Raises:
        NotImplementedError: if the scenario type is not yet implemented.
    """
    implemented = {
        ScenarioType.NO_DISRUPTION_CONTROL,
        ScenarioType.SINGLE_DOMAIN_POWER,
        ScenarioType.SINGLE_DOMAIN_WATER,
        ScenarioType.MULTI_ASSET_DISRUPTION,
        ScenarioType.CASCADING_FAILURE,
        ScenarioType.RECOVERY_ENABLED,
    }
    if scenario_type not in implemented:
        raise NotImplementedError(
            f"Scenario type '{scenario_type.value}' is not yet implemented. "
            f"Implemented: {sorted(t.value for t in implemented)}."
        )


def run_scenario(
    scenario_type: ScenarioType,
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
) -> ScenarioResult:
    """Dispatch to the runner for the requested scenario type.

    Every scenario execution creates a canonical
    :class:`~inframesh.experiments.run_record.ExperimentRunRecord` via the
    shared experiment execution service, so benchmark scenario runs are
    durable and traceable across process restarts.

    Args:
        scenario_type: type of scenario to run.
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.

    Returns:
        A :class:`ScenarioResult` for the requested scenario, with the
        canonical run_id set on the result.

    Raises:
        NotImplementedError: if the scenario type is not yet implemented.
        ValueError: if the scenario configuration is invalid.
    """
    if config is None:
        config = ExperimentConfig()

    # Validate scenario type before creating any persistent record.
    _validate_scenario_type(scenario_type)

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = _config_hash(config)
    benchmark_id = _benchmark_id(setup)
    scenario_id = scenario_type.value

    run_id = f"run:benchmark:{scenario_id}:{uuid.uuid4()}"

    provenance = build_provenance(
        config={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "scenario_type": scenario_type.value,
        },
        inputs={
            "benchmark_id": benchmark_id,
            "scenario_id": scenario_id,
        },
        environment=None,
        rerun_command=None,
        entry_point=(
            "inframesh.experiments.power_water.scenarios:run_scenario"
        ),
        identity=build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario_id,
            policy_id=None,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=config.seed,
            simulation_horizon_seconds=config.horizon_seconds,
            started_at_utc=started_at_utc,
            execution_status=STATUS_CREATED,
        ),
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=config.seed,
        horizon_seconds=config.horizon_seconds,
        macro_step_seconds=config.macro_step_seconds,
        scenario_hash=None,
        policy_id=None,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        entry_point=(
            "inframesh.experiments.power_water.scenarios:run_scenario"
        ),
        started_at_utc=started_at_utc,
    )

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = _config_hash(config)
    benchmark_id = _benchmark_id(setup)
    scenario_id = scenario_type.value

    # Each scenario runner creates its own canonical ExperimentRunRecord.
    # This function does not create one; it dispatches to sub-runners which
    # each register their own run.

    completed_at_utc: Optional[str] = None
    error: Optional[str] = None
    result: Optional[ScenarioResult] = None

    try:
        if scenario_type == ScenarioType.NO_DISRUPTION_CONTROL:
            result = run_control_scenario(setup=setup, config=config)
        elif scenario_type == ScenarioType.SINGLE_DOMAIN_POWER:
            result = run_single_domain_power_scenario(setup=setup, config=config)
        elif scenario_type == ScenarioType.SINGLE_DOMAIN_WATER:
            result = run_single_domain_water_scenario(setup=setup, config=config)
        elif scenario_type == ScenarioType.MULTI_ASSET_DISRUPTION:
            result = run_multi_asset_scenario(setup=setup, config=config)
        elif scenario_type == ScenarioType.CASCADING_FAILURE:
            result = run_cascading_failure_scenario(setup=setup, config=config)
        elif scenario_type == ScenarioType.RECOVERY_ENABLED:
            result = run_recovery_enabled_scenario(setup=setup, config=config)
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except Exception as exc:  # noqa: BLE001 - scenario boundary records failure
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = f"{type(exc).__name__}: {exc}"

    # Persist completion or failure.
    if error is not None:
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category="ScenarioExecutionError",
            error_message=error,
        )
    else:
        assert result is not None
        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={
                "power_mean_availability": (
                    getattr(result.mode_result, "power", None).mean_availability
                    if getattr(result, "mode_result", None) is not None
                    and getattr(result.mode_result, "power", None) is not None
                    else None
                ),
                "water_mean_availability": (
                    getattr(result.mode_result, "water", None).mean_availability
                    if getattr(result, "mode_result", None) is not None
                    and getattr(result.mode_result, "water", None) is not None
                    else None
                ),
                "power_resilience_score": (
                    getattr(result.mode_result, "power", None).resilience_score
                    if getattr(result, "mode_result", None) is not None
                    and getattr(result.mode_result, "power", None) is not None
                    else None
                ),
                "water_resilience_score": (
                    getattr(result.mode_result, "water", None).resilience_score
                    if getattr(result, "mode_result", None) is not None
                    and getattr(result.mode_result, "water", None) is not None
                    else None
                ),
            },
            artifact_hashes={},
        )

    # Attach the canonical run_id to the result for caller reference.
    if result is not None:
        from dataclasses import is_dataclass

        if is_dataclass(result):
            result = replace(result, run_id=run_id)
        else:
            result.run_id = run_id

    if result is None:
        # Build a minimal failed result.
        identity = build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario_id,
            policy_id=None,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=config.seed,
            simulation_horizon_seconds=config.horizon_seconds,
            started_at_utc=started_at_utc,
            completed_at_utc=completed_at_utc,
            execution_status=STATUS_FAILED,
        )
        result = ScenarioResult(
            scenario_type=scenario_type,
            benchmark_id=benchmark_id,
            config=config,
            mode_result=None,
            identity=identity,
            error=error or "scenario execution failed",
            run_id=run_id,
        )

    return result


def write_scenario_artefacts(
    result: ScenarioResult,
    output_dir: str,
) -> None:
    """Write scenario run artefacts to the output directory.

    Writes ``scenario_report.json`` (scenario identity, config, metrics)
    and ``provenance.json`` (with experiment identity embedded). Artefact
    content hashes are recorded in the report for traceability.

    Each artefact is registered with the canonical experiment run record
    via the shared experiment execution service, so artefacts are durable
    and traceable across process restarts.

    Args:
        result: scenario result to persist.
        output_dir: directory for generated run artefacts (gitignored).
    """
    import json
    import os

    from inframesh.artifacts.service import register_artifact

    os.makedirs(output_dir, exist_ok=True)

    report = {
        "scenario_type": result.scenario_type.value,
        "benchmark_id": result.benchmark_id,
        "config": {
            "horizon_hours": result.config.horizon_hours,
            "macro_step_minutes": result.config.macro_step_seconds / 60.0,
            "outage_hour": result.config.outage_hour,
            "repair_hour": result.config.repair_hour,
            "seed": result.config.seed,
        },
        "identity": result.identity.to_dict(),
        "is_successful": result.is_successful,
    }

    if result.mode_result is not None:
        report["metrics"] = {
            "power_mean_availability": result.mode_result.power.mean_availability,
            "power_resilience_score": result.mode_result.power.resilience_score,
            "power_cumulative_deficit": result.mode_result.power.cumulative_deficit,
            "power_t90_seconds": result.mode_result.power.t90_seconds,
            "water_mean_availability": result.mode_result.water.mean_availability,
            "water_resilience_score": result.mode_result.water.resilience_score,
            "water_cumulative_deficit": result.mode_result.water.cumulative_deficit,
            "water_t90_seconds": result.mode_result.water.t90_seconds,
        }

    if result.error is not None:
        report["error"] = result.error

    report_path = os.path.join(output_dir, "scenario_report.json")
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    # Register artefacts with the canonical run record if run_id is available.
    # run_id is set when scenarios are executed via run_scenario(); it may be
    # None when ScenarioResult is constructed directly (e.g. in tests).
    if result.run_id is not None:
        register_artifact(
            run_id=result.run_id,
            logical_name="scenario_report.json",
            content=json.dumps(report, indent=2).encode("utf-8"),
            media_type="application/json",
            artifact_type="report",
            campaign_id=None,
            config_hash=result.identity.config_hash,
            code_revision=result.identity.code_revision,
            random_seed=result.identity.random_seed,
            metric_version=result.identity.metric_version,
            source_pathway="benchmark_scenario",
            storage_root=Path(output_dir),
        )

    # Build provenance with the experiment identity embedded.
    provenance = build_provenance(
        config=result.config,
        inputs={
            "scenario_type": result.scenario_type.value,
            "benchmark_id": result.benchmark_id,
        },
        identity=result.identity,
    )
    provenance_path = os.path.join(output_dir, "provenance.json")
    provenance_content = json.dumps(provenance, indent=2).encode("utf-8")
    with open(provenance_path, "w", encoding="utf-8") as fh:
        fh.write(provenance_content.decode("utf-8"))

    # Register the provenance artefact with the canonical run record.
    if result.run_id is not None:
        register_artifact(
            run_id=result.run_id,
            logical_name="provenance.json",
            content=provenance_content,
            media_type="application/json",
            artifact_type="provenance",
            campaign_id=None,
            config_hash=result.identity.config_hash,
            code_revision=result.identity.code_revision,
            random_seed=result.identity.random_seed,
            metric_version=result.identity.metric_version,
            source_pathway="benchmark_scenario",
            storage_root=Path(output_dir),
        )

    # Record artefact content hashes in the report for traceability.
    artifact_hashes = compute_artifact_hashes(output_dir)
    report["artifact_hashes"] = artifact_hashes
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
