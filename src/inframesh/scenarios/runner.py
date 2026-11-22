"""Scenario runner — isolated vs coupled comparison.

Runs the same scenario in two modes:
* Isolated: each sector runs independently (no dependency edges).
* Coupled: dependencies are evaluated, propagating disruptions across
  sectors.

Produces a ComparisonResult with service deficits, T90, and cumulative
deficit for each mode.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from inframesh.adapters.base import BaseAdapter
from inframesh.domain.dependency import Dependency
from inframesh.recovery.policy import RepairSchedule
from inframesh.recovery.repair_task import RepairTask
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    SimulationCoordinator,
)

from .scenario import Scenario, ScenarioRun
from .scheduling import schedule_repair_schedules, schedule_scenario_events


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
        """
        scenario = self.scenarios[scenario_id]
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

        return ScenarioRun(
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
        """
        scenario = self.scenarios[scenario_id]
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

        return ScenarioRun(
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
