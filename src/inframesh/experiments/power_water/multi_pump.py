"""Multi-pump failure scenarios for power->water coupling experiments.

The generic runner compares one power-line outage against a fully
operational baseline. This module adds direct water-side pump outages so
that independent, simultaneous, sequential, and recovery scenarios can be
compared on any benchmark setup, including multi-pump setups.

Design rules:

* Every scenario runs the actual solver-backed coupled simulation through
  :func:`inframesh.experiments.power_water.generic_runner.run_coupled_scenario`.
* Direct pump outages are applied with ``WATER_DISRUPTION`` and
  ``REPAIR_COMPLETE`` events targeting the pump link by label. They are
  independent of the power network, so the power-line outage is disabled
  for the standard pump-failure matrix. That isolates the pump-failure
  effect from the electricity cascade.
* The power-line outage used by the main experiment is still available
  through ``ScenarioSpec.use_power_line_outage``.
* Scenario timing defaults to the experiment's configured outage and
  repair times so that all scenarios share one time base.
* Sequential scenarios are an explicit modelling assumption: the second
  pump fails at the midpoint between outage start and repair. This is not
  an observed failure process.

Every scenario execution creates a canonical
:class:`~inframesh.experiments.run_record.ExperimentRunRecord` via the
shared experiment execution service, so pump-failure scenario runs are
durable and traceable across process restarts.

No dataset files are added and no benchmark-specific logic is embedded:
scenarios are derived from the setup's declared pump mappings.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Sequence
import uuid

from inframesh.experiments.identity import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_CREATED,
    build_identity,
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
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import BenchmarkSetup
from inframesh.experiments.power_water.generic_runner import (
    DomainMetrics,
    ModeResult,
    run_coupled_scenario,
)
from inframesh.metrics.service_curve import ServiceCurve
from inframesh.simulation.event import EventType


@dataclass(frozen=True)
class PumpOutage:
    """One direct water-side pump outage and its repair time.

    Attributes:
        pump_label: water-network pump label (must match a pump mapping).
        outage_time_seconds: simulation time at which the pump is taken out
            of service.
        repair_time_seconds: simulation time at which the pump is restored.
    """

    pump_label: str
    outage_time_seconds: float
    repair_time_seconds: float

    def __post_init__(self) -> None:
        if self.repair_time_seconds <= self.outage_time_seconds:
            raise ValueError(
                f"Pump {self.pump_label!r}: repair_time_seconds must be "
                f"greater than outage_time_seconds "
                f"({self.repair_time_seconds} <= {self.outage_time_seconds})"
            )


@dataclass(frozen=True)
class ScenarioSpec:
    """Declarative specification of one pump-failure scenario.

    Attributes:
        scenario_id: stable identifier used in result tables.
        description: human-readable description of the scenario.
        pump_outages: direct water-side pump outages for this scenario.
        use_power_line_outage: whether to also schedule the setup's
            power-line outage pair.
        is_control: explicitly marks a scenario with no events as the
            operational control case. A scenario with no events is only
            valid when this is True.
    """

    scenario_id: str
    description: str
    pump_outages: tuple[PumpOutage, ...] = ()
    use_power_line_outage: bool = False
    is_control: bool = False


@dataclass
class ScenarioResult:
    """Result of one scenario run."""

    scenario: ScenarioSpec
    water: DomainMetrics
    power: DomainMetrics
    water_curve: ServiceCurve
    events_processed: int
    manifest_hash: str


def validate_scenario(
    setup: BenchmarkSetup,
    scenario: ScenarioSpec,
    config: ExperimentConfig,
) -> None:
    """Validate a scenario against a benchmark setup and time base.

    Args:
        setup: benchmark setup whose pump mappings define valid labels.
        scenario: scenario to validate.
        config: experiment configuration defining the simulation horizon.

    Raises:
        ValueError: if a pump label is not mapped by the setup, if outages
            overlap for the same pump, or if any event falls outside the
            simulation horizon.
    """
    mapped_labels = {m.pump_label for m in setup.pump_mappings}
    if (
        not scenario.pump_outages
        and not scenario.use_power_line_outage
        and not scenario.is_control
    ):
        raise ValueError(
            f"Scenario {scenario.scenario_id!r} has no events; "
            "at least one pump outage, the power-line outage, or "
            "is_control=True is required"
        )

    by_label: dict[str, list[PumpOutage]] = {}
    for outage in scenario.pump_outages:
        if outage.pump_label not in mapped_labels:
            raise ValueError(
                f"Scenario {scenario.scenario_id!r}: pump "
                f"{outage.pump_label!r} is not mapped by the setup "
                f"(mapped pumps: {sorted(mapped_labels)})"
            )
        if outage.outage_time_seconds < 0:
            raise ValueError(
                f"Scenario {scenario.scenario_id!r}: negative outage time "
                f"for pump {outage.pump_label!r}"
            )
        if outage.repair_time_seconds > config.horizon_seconds:
            raise ValueError(
                f"Scenario {scenario.scenario_id!r}: repair time "
                f"{outage.repair_time_seconds} exceeds horizon "
                f"{config.horizon_seconds}"
            )
        by_label.setdefault(outage.pump_label, []).append(outage)

    for label, outages in by_label.items():
        ordered = sorted(outages, key=lambda o: o.outage_time_seconds)
        for previous, current in zip(ordered, ordered[1:]):
            if current.outage_time_seconds < previous.repair_time_seconds:
                raise ValueError(
                    f"Scenario {scenario.scenario_id!r}: overlapping "
                    f"outages for pump {label!r}"
                )


def _events_from_scenario(
    scenario: ScenarioSpec,
) -> list[tuple[float, EventType, str, dict]]:
    """Translate pump outages into water-adapter events."""
    events: list[tuple[float, EventType, str, dict]] = []
    for outage in scenario.pump_outages:
        parameters = {
            "element_type": "pump",
            "element_key": outage.pump_label,
        }
        events.append(
            (
                outage.outage_time_seconds,
                EventType.WATER_DISRUPTION,
                "water",
                dict(parameters),
            )
        )
        events.append(
            (
                outage.repair_time_seconds,
                EventType.REPAIR_COMPLETE,
                "water",
                dict(parameters),
            )
        )
    return events


def _scenario_id_fragment(label: str) -> str:
    """Return a filesystem/table-safe fragment for a pump label."""
    safe = "".join(
        character if character.isalnum() else "_" for character in label
    )
    return safe.strip("_")


def standard_pump_scenarios(
    setup: BenchmarkSetup,
    config: ExperimentConfig,
) -> list[ScenarioSpec]:
    """Build the standard pump-failure matrix for a setup.

    The matrix is derived from the setup's pump mappings:

    1. ``all-operational``: no pump outage, power line intact.
    2. ``single-outage-<pump>``: one pump unavailable for the configured
       outage/repair window, one scenario per mapped pump.
    3. ``simultaneous-outage-all``: every mapped pump unavailable for the
       same window (only when the setup has two or more pumps).
    4. ``sequential-outage``: pumps fail in mapping order; the second pump
       fails at the midpoint of the first pump's outage window (only when
       the setup has two or more pumps).

    Args:
        setup: benchmark setup defining pump mappings and network builders.
        config: experiment configuration supplying the time base.

    Returns:
        Ordered list of scenario specifications.
    """
    labels = [m.pump_label for m in setup.pump_mappings]
    start = config.outage_time_seconds
    end = config.repair_time_seconds

    scenarios: list[ScenarioSpec] = [
        ScenarioSpec(
            scenario_id="all-operational",
            description="All mapped pumps operational; no power-line outage.",
            is_control=True,
        )
    ]

    for label in labels:
        scenarios.append(
            ScenarioSpec(
                scenario_id=f"single-outage-{_scenario_id_fragment(label)}",
                description=(
                    f"Pump {label!r} unavailable from "
                    f"{start:.0f}s to {end:.0f}s; all other pumps operational."
                ),
                pump_outages=(PumpOutage(label, start, end),),
            )
        )

    if len(labels) >= 2:
        scenarios.append(
            ScenarioSpec(
                scenario_id="simultaneous-outage-all",
                description=(
                    "All mapped pumps unavailable from "
                    f"{start:.0f}s to {end:.0f}s."
                ),
                pump_outages=tuple(
                    PumpOutage(label, start, end) for label in labels
                ),
            )
        )

        midpoint = start + (end - start) / 2.0
        sequential: list[PumpOutage] = [
            PumpOutage(labels[0], start, end)
        ]
        sequential.extend(
            PumpOutage(label, midpoint, end) for label in labels[1:]
        )
        scenarios.append(
            ScenarioSpec(
                scenario_id="sequential-outage",
                description=(
                    f"Pump {labels[0]!r} fails at {start:.0f}s; remaining "
                    f"pumps fail at the midpoint {midpoint:.0f}s; all "
                    f"restored at {end:.0f}s."
                ),
                pump_outages=tuple(sequential),
            )
        )

    return scenarios


def run_scenario(
    setup: BenchmarkSetup,
    config: ExperimentConfig,
    scenario: ScenarioSpec,
) -> ScenarioResult:
    """Run one pump-failure scenario on a benchmark setup.

    Creates a canonical
    :class:`~inframesh.experiments.run_record.ExperimentRunRecord` for this
    execution via the shared experiment execution service.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration.
        scenario: validated scenario specification.

    Returns:
        A :class:`ScenarioResult` with water and power metrics, and the
        canonical run_id recorded in the persisted experiment run.

    Raises:
        ValueError: if the scenario is invalid for the setup or horizon.
    """
    validate_scenario(setup, scenario, config)

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = stable_hash(
        {
            "scenario_id": scenario.scenario_id,
            "description": scenario.description,
            "pump_outages": [
                {
                    "pump_label": o.pump_label,
                    "outage_time_seconds": o.outage_time_seconds,
                    "repair_time_seconds": o.repair_time_seconds,
                }
                for o in scenario.pump_outages
            ],
            "use_power_line_outage": scenario.use_power_line_outage,
            "is_control": scenario.is_control,
            "config": {
                "horizon_seconds": config.horizon_seconds,
                "macro_step_seconds": config.macro_step_seconds,
                "seed": config.seed,
                "outage_time_seconds": config.outage_time_seconds,
                "repair_time_seconds": config.repair_time_seconds,
            },
        },
    )
    benchmark_id = f"{setup.power_benchmark.id}:{setup.water_benchmark.id}"

    run_id = f"run:benchmark:multi_pump:{uuid.uuid4()}"

    provenance = build_provenance(
        config={
            "scenario_id": scenario.scenario_id,
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
        },
        inputs={
            "benchmark_id": benchmark_id,
            "scenario": {
                "scenario_id": scenario.scenario_id,
                "description": scenario.description,
                "pump_outages": [
                    {
                        "pump_label": o.pump_label,
                        "outage_time_seconds": o.outage_time_seconds,
                        "repair_time_seconds": o.repair_time_seconds,
                    }
                    for o in scenario.pump_outages
                ],
                "use_power_line_outage": scenario.use_power_line_outage,
                "is_control": scenario.is_control,
            },
        },
        environment=None,
        rerun_command=None,
        entry_point=(
            "inframesh.experiments.power_water.multi_pump:run_scenario"
        ),
        identity=build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario.scenario_id,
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
        scenario_id=scenario.scenario_id,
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
            "inframesh.experiments.power_water.multi_pump:run_scenario"
        ),
        started_at_utc=started_at_utc,
    )

    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    error: Optional[str] = None
    mode_result: Optional[ModeResult] = None

    try:
        mode_result = run_coupled_scenario(
            setup,
            config,
            extra_events=_events_from_scenario(scenario),
            line_outage=scenario.use_power_line_outage,
        )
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
        assert mode_result is not None
        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={
                "power_mean_availability": mode_result.power.mean_availability,
                "power_resilience_score": mode_result.power.resilience_score,
                "water_mean_availability": mode_result.water.mean_availability,
                "water_resilience_score": mode_result.water.resilience_score,
                "power_cumulative_deficit": mode_result.power.cumulative_deficit,
                "water_cumulative_deficit": mode_result.water.cumulative_deficit,
            },
            artifact_hashes={},
        )

    return ScenarioResult(
        scenario=scenario,
        water=mode_result.water,
        power=mode_result.power,
        water_curve=mode_result.water_curve,
        events_processed=mode_result.events_processed,
        manifest_hash=mode_result.manifest_hash,
    )


def run_scenario_matrix(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
    scenarios: Optional[Sequence[ScenarioSpec]] = None,
) -> list[ScenarioResult]:
    """Run a scenario matrix for a benchmark setup.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration. Defaults to the 48 h default.
        scenarios: scenarios to run. Defaults to
            :func:`standard_pump_scenarios` for the setup.

    Returns:
        One result per scenario, in input order.
    """
    if config is None:
        config = ExperimentConfig()
    if scenarios is None:
        scenarios = standard_pump_scenarios(setup, config)
    return [run_scenario(setup, config, scenario) for scenario in scenarios]


def rank_scenarios_by_water_resilience(
    results: Sequence[ScenarioResult],
) -> list[ScenarioResult]:
    """Rank scenarios by coupled water resilience, most severe first."""
    return sorted(
        results,
        key=lambda result: (result.water.resilience_score, result.scenario.scenario_id),
    )
