"""Scenario runner — isolated vs coupled comparison.

Runs the same scenario in two modes:
* Isolated: each sector runs independently (no dependency edges).
* Coupled: dependencies are evaluated, propagating disruptions across
  sectors.

Produces a ComparisonResult with service deficits, T90, and cumulative
deficit for each mode.

Every scenario execution creates a canonical
:class:`~inframesh.experiments.run_record.ExperimentRunRecord` via the
shared experiment execution service, so scenario runs are durable and
traceable across process restarts regardless of entry point.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from inframesh.adapters.base import BaseAdapter
from inframesh.domain.dependency import Dependency
from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_CREATED,
    build_identity,
    compute_artifact_hashes,
    _stable_hash,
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
from inframesh.recovery.policy import RepairSchedule
from inframesh.recovery.repair_task import RepairTask
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    SimulationCoordinator,
)

from .scenario import Scenario, ScenarioRun
from .scheduling import schedule_repair_schedules, schedule_scenario_events


def _config_hash(scenario: Scenario) -> str:
    """Return a deterministic SHA-256 of the scenario configuration."""
    payload = {
        "scenario_id": scenario.scenario_id,
        "version": scenario.version,
        "horizon_seconds": scenario.horizon_seconds,
        "macro_step_seconds": scenario.macro_step_seconds,
        "seed": scenario.seed,
        "events": [
            {
                "event_id": e.event_id,
                "simulation_time": e.simulation_time,
                "event_type": e.event_type.value,
                "target_asset_id": e.target_asset_id,
                "target_port_id": e.target_port_id,
                "parameters": e.parameters,
                "provenance": e.provenance.value,
            }
            for e in (scenario.events or [])
        ],
    }
    return _stable_hash(payload)


def _build_provenance(
    scenario: Scenario,
    config_hash: str,
    code_revision: Optional[str],
    started_at_utc: str,
) -> dict[str, Any]:
    """Build provenance for a scenario run."""
    return build_provenance(
        config={
            "scenario_id": scenario.scenario_id,
            "version": scenario.version,
            "horizon_seconds": scenario.horizon_seconds,
            "macro_step_seconds": scenario.macro_step_seconds,
            "seed": scenario.seed,
        },
        inputs={"events": [e.event_id for e in (scenario.events or [])]},
        environment=None,
        rerun_command=None,
        entry_point="inframesh.scenarios.runner:ScenarioRunner",
    )


@dataclass
class ComparisonResult:
    """Comparison between isolated and coupled scenario runs.

    Quantifies the additional service loss caused by cross-sector
    dependencies.
    """

    scenario_id: str
    isolated_run: ScenarioRun
    coupled_run: ScenarioRun
    additional_deficit: dict[str, float]  # port_id -> extra deficit from coupling
    total_additional_deficit: float
    t90_isolated: Optional[float]
    t90_coupled: Optional[float]
    t90_difference: Optional[float]
    cascade_explanation: Optional[str] = None


class ScenarioRunner:
    """Runs scenarios in isolated and coupled modes and compares results."""

    def __init__(self) -> None:
        self.scenarios: dict[str, Scenario] = {}
        self.adapters: dict[str, BaseAdapter] = {}
        self.dependencies: list[Dependency] = []
        self.repair_schedules: list[RepairSchedule] = []
        self.repair_tasks: dict[str, RepairTask] = {}
        self.repair_parameters: dict[str, dict[str, Any]] = {}
        self.repair_scenario_id: Optional[str] = None

    def register_scenario(self, scenario: Scenario) -> None:
        """Register a scenario by ID."""
        self.scenarios[scenario.scenario_id] = scenario

    def register_adapter(self, name: str, adapter: BaseAdapter) -> None:
        """Register a domain adapter."""
        self.adapters[name] = adapter

    def add_dependency(self, dependency: Dependency) -> None:
        """Add a cross-sector dependency edge."""
        self.dependencies.append(dependency)

    def register_repair_schedules(
        self,
        schedules: list[RepairSchedule],
        tasks: dict[str, RepairTask],
        *,
        parameters_by_task_id: Optional[dict[str, dict[str, Any]]] = None,
        scenario_id: Optional[str] = None,
    ) -> None:
        """Register existing recovery schedules for coordinator execution.

        This method does not choose or change repair priorities. It only binds
        schedules already produced by ``recovery.Scheduler`` to their tasks
        and the adapter parameters needed to dispatch each repair event.
        """
        missing = {
            schedule.task_id
            for schedule in schedules
            if schedule.task_id not in tasks
        }
        if missing:
            raise ValueError(
                f"Repair schedule references unknown task: {sorted(missing)[0]}"
            )
        self.repair_schedules.extend(schedules)
        self.repair_tasks.update(tasks)
        if parameters_by_task_id:
            self.repair_parameters.update(parameters_by_task_id)
        if scenario_id is not None:
            self.repair_scenario_id = scenario_id

    def _schedule_events(
        self,
        scenario: Scenario,
        coordinator: SimulationCoordinator,
    ) -> None:
        """Schedule scenario and recovery events on the coordinator clock."""
        schedule_scenario_events(scenario, coordinator)
        if self.repair_schedules:
            schedule_repair_schedules(
                coordinator,
                self.repair_schedules,
                self.repair_tasks,
                parameters_by_task_id=self.repair_parameters,
                scenario_id=self.repair_scenario_id or scenario.scenario_id,
            )

    def run_isolated(self, scenario_id: str) -> ScenarioRun:
        """Run a scenario in isolated mode (no dependency edges).

        Each sector runs independently. Disruptions in one sector do
        not propagate to others.

        Creates a canonical :class:`ExperimentRunRecord` for this execution.
        """
        scenario = self.scenarios[scenario_id]
        config_hash = _config_hash(scenario)
        code_revision = current_git_sha()
        started_at_utc = datetime.now(timezone.utc).isoformat()

        run_id = f"run:scenario:isolated:{uuid.uuid4()}"
        provenance = _build_provenance(
            scenario, config_hash, code_revision, started_at_utc
        )

        record = build_run_record(
            run_id=run_id,
            benchmark_id="scenario:default",
            scenario_id=scenario.scenario_id,
            config_hash=config_hash,
            random_seed=scenario.seed,
            horizon_seconds=int(scenario.horizon_seconds),
            macro_step_seconds=int(scenario.macro_step_seconds),
            scenario_hash=scenario.scenario_hash(),
            policy_id=None,
            code_revision=code_revision,
            working_tree_dirty=None,
            provenance=provenance,
            entry_point="inframesh.scenarios.runner:ScenarioRunner.run_isolated",
            started_at_utc=started_at_utc,
        )
        register_run(record)
        start_run(run_id)

        completed_at_utc: Optional[str] = None
        try:
            coordinator = SimulationCoordinator(
                CoordinatorConfig(
                    horizon_seconds=scenario.horizon_seconds,
                    macro_step_seconds=int(scenario.macro_step_seconds),
                    seed=scenario.seed,
                )
            )

            # Register adapters without dependencies
            for name, adapter in self.adapters.items():
                coordinator.register_adapter(name, adapter)

            # Scenario and recovery events are scheduled on the coordinator
            # clock, not run by a second scenario event loop.
            self._schedule_events(scenario, coordinator)

            manifest = coordinator.run(scenario_hash=scenario.scenario_hash())
            completed_at_utc = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            completed_at_utc = datetime.now(timezone.utc).isoformat()
            fail_run(
                run_id,
                completed_at_utc=completed_at_utc,
                failure_category="ScenarioExecutionError",
                error_message=str(exc),
            )
            raise

        # Build port availabilities from adapter results
        port_availabilities: dict[str, float] = {}
        for name, adapter in self.adapters.items():
            result = adapter.last_result()
            if result:
                for port in result.ports:
                    port_availabilities[port.port_id.value] = port.availability

        # Calculate deficits
        service_deficits = {
            pid: max(0.0, 1.0 - avail)
            for pid, avail in port_availabilities.items()
        }

        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={
                "cumulative_deficit": sum(service_deficits.values()),
                "simulation_end_time": manifest.simulation_end_time,
                "events_processed": coordinator.events_processed,
            },
            artifact_hashes={},
        )

        return ScenarioRun(
            run_id=run_id,
            scenario_id=scenario_id,
            scenario_version=scenario.version,
            run_mode="isolated",
            simulation_end_time=manifest.simulation_end_time,
            port_availabilities=port_availabilities,
            service_deficits=service_deficits,
            t90_seconds=None,  # T90 calculation requires time series
            cumulative_deficit=sum(service_deficits.values()),
            events_processed=coordinator.events_processed,
            run_hash=manifest.manifest_hash(),
        )

    def run_coupled(self, scenario_id: str) -> ScenarioRun:
        """Run a scenario in coupled mode (with dependency edges).

        Dependencies are evaluated, propagating disruptions across
        sectors.

        Creates a canonical :class:`ExperimentRunRecord` for this execution.
        """
        scenario = self.scenarios[scenario_id]
        config_hash = _config_hash(scenario)
        code_revision = current_git_sha()
        started_at_utc = datetime.now(timezone.utc).isoformat()

        run_id = f"run:scenario:coupled:{uuid.uuid4()}"
        provenance = _build_provenance(
            scenario, config_hash, code_revision, started_at_utc
        )

        record = build_run_record(
            run_id=run_id,
            benchmark_id="scenario:default",
            scenario_id=scenario.scenario_id,
            config_hash=config_hash,
            random_seed=scenario.seed,
            horizon_seconds=int(scenario.horizon_seconds),
            macro_step_seconds=int(scenario.macro_step_seconds),
            scenario_hash=scenario.scenario_hash(),
            policy_id=None,
            code_revision=code_revision,
            working_tree_dirty=None,
            provenance=provenance,
            entry_point="inframesh.scenarios.runner:ScenarioRunner.run_coupled",
            started_at_utc=started_at_utc,
        )
        register_run(record)
        start_run(run_id)

        completed_at_utc: Optional[str] = None
        try:
            coordinator = SimulationCoordinator(
                CoordinatorConfig(
                    horizon_seconds=scenario.horizon_seconds,
                    macro_step_seconds=int(scenario.macro_step_seconds),
                    seed=scenario.seed,
                    enable_dependencies=True,
                )
            )

            # Register adapters with dependencies
            for name, adapter in self.adapters.items():
                coordinator.register_adapter(name, adapter)

            for dep in self.dependencies:
                coordinator.add_dependency(dep)

            self._schedule_events(scenario, coordinator)

            manifest = coordinator.run(scenario_hash=scenario.scenario_hash())
            completed_at_utc = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            completed_at_utc = datetime.now(timezone.utc).isoformat()
            fail_run(
                run_id,
                completed_at_utc=completed_at_utc,
                failure_category="ScenarioExecutionError",
                error_message=str(exc),
            )
            raise

        # Build port availabilities from adapter results
        port_availabilities: dict[str, float] = {}
        for name, adapter in self.adapters.items():
            result = adapter.last_result()
            if result:
                for port in result.ports:
                    port_availabilities[port.port_id.value] = port.availability

        # Calculate deficits
        service_deficits = {
            pid: max(0.0, 1.0 - avail)
            for pid, avail in port_availabilities.items()
        }

        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={
                "cumulative_deficit": sum(service_deficits.values()),
                "simulation_end_time": manifest.simulation_end_time,
                "events_processed": coordinator.events_processed,
            },
            artifact_hashes={},
        )

        return ScenarioRun(
            run_id=run_id,
            scenario_id=scenario_id,
            scenario_version=scenario.version,
            run_mode="coupled",
            simulation_end_time=manifest.simulation_end_time,
            port_availabilities=port_availabilities,
            service_deficits=service_deficits,
            t90_seconds=None,
            cumulative_deficit=sum(service_deficits.values()),
            events_processed=coordinator.events_processed,
            run_hash=manifest.manifest_hash(),
        )

    def compare(self, scenario_id: str) -> ComparisonResult:
        """Run scenario in both modes and compare.

        Returns a ComparisonResult quantifying the additional service
        loss caused by cross-sector dependencies.
        """
        isolated = self.run_isolated(scenario_id)
        coupled = self.run_coupled(scenario_id)

        # Calculate additional deficit from coupling
        additional_deficit: dict[str, float] = {}
        total_additional = 0.0
        for pid in coupled.port_availabilities:
            isolated_avail = isolated.port_availabilities.get(pid, 1.0)
            coupled_avail = coupled.port_availabilities.get(pid, 1.0)
            isolated_deficit = max(0.0, 1.0 - isolated_avail)
            coupled_deficit = max(0.0, 1.0 - coupled_avail)
            extra = coupled_deficit - isolated_deficit
            if extra > 0:
                additional_deficit[pid] = extra
                total_additional += extra

        t90_iso = isolated.t90_seconds
        t90_coup = coupled.t90_seconds
        t90_diff = None
        if t90_iso is not None and t90_coup is not None:
            t90_diff = t90_coup - t90_iso

        return ComparisonResult(
            scenario_id=scenario_id,
            isolated_run=isolated,
            coupled_run=coupled,
            additional_deficit=additional_deficit,
            total_additional_deficit=total_additional,
            t90_isolated=t90_iso,
            t90_coupled=t90_coup,
            t90_difference=t90_diff,
        )
