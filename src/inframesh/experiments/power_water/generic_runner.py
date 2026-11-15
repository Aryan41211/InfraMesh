"""Generic experiment runner for benchmark-generalizable power->water cascades.

Runs the same isolated-vs-coupled cascade experiment on any registered
benchmark setup. Uses the real pandapower + WNTR solvers through the
coordinator, with fresh network construction for each run.

No fixture-specific logic: the benchmark setup supplies network builders,
bus/line indices, pump label, and coupling ID.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from inframesh.metrics.deficit import DeficitMetrics
from inframesh.metrics.resilience import ResilienceMetrics
from inframesh.metrics.service_curve import ServiceCurve, ServiceCurvePoint
from inframesh.metrics.t90 import compute_t90

from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    SimulationCoordinator,
)
from inframesh.simulation.event import EventType

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    BenchmarkSetup,
    build_couplings_generic,
)


@dataclass(frozen=True)
class DomainMetrics:
    """Metrics for one domain service curve."""

    service_id: str
    mean_availability: float
    min_availability: float
    max_deficit: float
    average_deficit: float
    cumulative_deficit: float
    resilience_score: float
    t90_seconds: Optional[float]
    t90_recovered: bool


@dataclass
class ModeResult:
    """Result of one experiment mode (isolated or coupled)."""

    mode: str  # "isolated" or "coupled"
    power: DomainMetrics
    water: DomainMetrics
    power_curve: ServiceCurve
    water_curve: ServiceCurve
    events_processed: int
    manifest_hash: str


@dataclass
class ExperimentResult:
    """Full experiment result: isolated vs coupled comparison."""

    config: ExperimentConfig
    setup: BenchmarkSetup
    isolated: ModeResult
    coupled: ModeResult
    water_additional_deficit: float
    water_resilience_loss: float
    cascade_summary: str


def _service_curve_from_history(
    service_id: str,
    history,
    horizon_seconds: float,
) -> ServiceCurve:
    """Build a :class:`ServiceCurve` from coordinator service history."""
    points = [
        ServiceCurvePoint(
            simulation_time=float(point.simulation_time),
            availability=float(point.services.get(service_id, 1.0)),
        )
        for point in history
    ]
    points.insert(
        0, ServiceCurvePoint(simulation_time=0.0, availability=1.0)
    )
    return ServiceCurve(
        service_id=service_id,
        points=points,
        baseline_availability=1.0,
    )


def _domain_metrics(
    service_id: str,
    curve: ServiceCurve,
    horizon_seconds: float,
) -> DomainMetrics:
    """Compute deficit, resilience and T90 metrics for one service curve."""
    availabilities = [p.availability for p in curve.points[1:]] or [1.0]
    mean_availability = sum(availabilities) / len(availabilities)
    min_availability = min(availabilities)

    deficit = DeficitMetrics().compute(curve, horizon_seconds)
    resilience = ResilienceMetrics().compute(curve, horizon_seconds)
    t90 = compute_t90(
        curve,
        threshold_fraction=0.9,
        dwell_seconds=0.0,
        horizon_seconds=horizon_seconds,
    )

    return DomainMetrics(
        service_id=service_id,
        mean_availability=round(mean_availability, 4),
        min_availability=round(min_availability, 4),
        max_deficit=round(deficit.max_deficit, 4),
        average_deficit=round(deficit.average_deficit, 4),
        cumulative_deficit=round(deficit.cumulative_deficit, 4),
        resilience_score=round(resilience.resilience_score, 4),
        t90_seconds=(
            round(t90.t90_seconds, 4) if t90.t90_seconds is not None else None
        ),
        t90_recovered=t90.recovered,
    )


def _run_mode(
    config: ExperimentConfig,
    setup: BenchmarkSetup,
    mode: str,
    couplings: Optional[list] = None,
    extra_events: Sequence[tuple[float, EventType, str, dict]] = (),
    line_outage: bool = True,
) -> ModeResult:
    """Run the experiment in one mode (isolated or coupled) on a benchmark setup.

    Args:
        config: experiment configuration.
        setup: benchmark setup defining networks and pump mappings.
        mode: ``"isolated"`` (no coupling) or ``"coupled"``.
        couplings: pump couplings to register in coupled mode.
        extra_events: additional ``(time, event_type, adapter, parameters)``
            tuples scheduled verbatim, used for direct pump outages.
        line_outage: whether to schedule the power-line outage/repair pair.
    """
    net, power = setup.build_power(config)
    water = setup.build_water(config)

    coord = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
            enable_dependencies=False,
        )
    )
    coord.register_adapter("power", power)
    coord.register_adapter("water", water)

    if mode == "coupled" and couplings:
        for coupling in couplings:
            coord.register_pump_coupling(coupling)

    if line_outage:
        coord.schedule_event(
            config.outage_time_seconds,
            EventType.POWER_DISRUPTION,
            target_adapter="power",
            parameters={"element_type": "line", "element_index": setup.line_index},
        )
        coord.schedule_event(
            config.repair_time_seconds,
            EventType.REPAIR_COMPLETE,
            target_adapter="power",
            parameters={"element_type": "line", "element_index": setup.line_index},
        )

    for event_time, event_type, target_adapter, parameters in extra_events:
        coord.schedule_event(
            event_time,
            event_type,
            target_adapter=target_adapter,
            parameters=parameters,
        )

    manifest = coord.run(scenario_hash=config.provenance)

    power_curve = _service_curve_from_history(
        "power", coord.service_history, config.horizon_seconds
    )
    water_curve = _service_curve_from_history(
        "water", coord.service_history, config.horizon_seconds
    )

    return ModeResult(
        mode=mode,
        power=_domain_metrics("power", power_curve, config.horizon_seconds),
        water=_domain_metrics("water", water_curve, config.horizon_seconds),
        power_curve=power_curve,
        water_curve=water_curve,
        events_processed=coord.events_processed,
        manifest_hash=manifest.manifest_hash(),
    )


def run_experiment(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
) -> ExperimentResult:
    """Run the power->water cascade experiment on one benchmark setup.

    Builds the power network, water network, and pump coupling from
    scratch (fresh solver state), runs the experiment in isolated and
    coupled modes, and returns the comparison.

    Args:
        setup: benchmark setup defining networks, bus/line indices, pump
            label, and coupling ID.
        config: experiment configuration. Defaults to the documented
            48 h default experiment.

    Returns:
        An :class:`ExperimentResult` with per-mode metrics and a comparison.

    Raises:
        ValueError: if the coupling cannot be built (e.g. no pump asset
            with the specified label in the water network).
    """
    if config is None:
        config = ExperimentConfig()

    _, power = setup.build_power(config)
    water = setup.build_water(config)
    couplings = build_couplings_generic(
        power, water, config, pump_mappings=setup.pump_mappings
    )

    isolated = _run_mode(config, setup, "isolated")
    coupled = _run_mode(config, setup, "coupled", couplings=couplings)

    water_additional_deficit = coupled.water.cumulative_deficit - isolated.water.cumulative_deficit
    water_resilience_loss = (
        isolated.water.resilience_score - coupled.water.resilience_score
    )

    cascade_summary = (
        f"water mean service: isolated {isolated.water.mean_availability}, "
        f"coupled {coupled.water.mean_availability}; "
        f"cumulative deficit increase {water_additional_deficit:.4f} "
        f"service-seconds; resilience loss {water_resilience_loss:.4f}"
    )

    return ExperimentResult(
        config=config,
        setup=setup,
        isolated=isolated,
        coupled=coupled,
        water_additional_deficit=round(water_additional_deficit, 4),
        water_resilience_loss=round(water_resilience_loss, 4),
        cascade_summary=cascade_summary,
    )


def run_coupled_scenario(
    setup: BenchmarkSetup,
    config: Optional[ExperimentConfig] = None,
    extra_events: Sequence[tuple[float, EventType, str, dict]] = (),
    line_outage: bool = True,
) -> ModeResult:
    """Run one coupled scenario on a benchmark setup.

    This is the building block for scenario matrices (pump outages,
    sequential failures, recovery). It always runs in coupled mode, uses a
    fresh network for every call, and schedules the power-line outage pair
    unless ``line_outage`` is False.

    Args:
        setup: benchmark setup defining networks and pump mappings.
        config: experiment configuration. Defaults to the 48 h default.
        extra_events: additional ``(time, event_type, target_adapter,
            parameters)`` tuples, e.g. direct pump outages. The water
            adapter accepts ``WATER_DISRUPTION`` and ``REPAIR_COMPLETE``
            events with ``{"element_type": "pump", "element_key": <label>}``.
        line_outage: whether to schedule the configured power-line outage.

    Returns:
        The coupled-mode :class:`ModeResult` for this scenario.

    Raises:
        ValueError: if a coupling cannot be built for the setup.
    """
    if config is None:
        config = ExperimentConfig()

    _, power = setup.build_power(config)
    water = setup.build_water(config)
    couplings = build_couplings_generic(
        power, water, config, pump_mappings=setup.pump_mappings
    )

    return _run_mode(
        config,
        setup,
        "coupled",
        couplings=couplings,
        extra_events=extra_events,
        line_outage=line_outage,
    )

