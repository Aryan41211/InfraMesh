"""Generic experiment runner for benchmark-generalizable power->water cascades.

Runs the same isolated-vs-coupled cascade experiment on any registered
benchmark setup. Uses the real pandapower + WNTR solvers through the
coordinator, with fresh network construction for each run.

No fixture-specific logic: the benchmark setup supplies network builders,
bus/line indices, pump label, and coupling ID.

Every ``run_experiment`` call creates a canonical
:class:`~inframesh.experiments.run_record.ExperimentRunRecord` via the shared
experiment execution service, so benchmark-generalizable runs are durable
and traceable across process restarts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional, Sequence
import uuid

from inframesh.adapters.base import AdapterValidationError
from inframesh.experiments.identity import (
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
    run_id: Optional[str] = None


class FailureCategory(str, Enum):
    """Execution outcome of a solver-backed experiment case.

    Only categories that this layer can substantiate from available
    evidence are defined. A zero-row WNTR result proves the solver did
    not converge for that macro step; it does not by itself prove the
    hydraulic state is physically infeasible, so no separate
    "hydraulic infeasibility" category is inferred from it.
    """

    SUCCESS = "success"
    SOLVER_NON_CONVERGENCE = "solver_non_convergence"
    INVALID_CONFIGURATION = "invalid_configuration"
    INVALID_INPUT = "invalid_input"
    UNEXPECTED_SOFTWARE_ERROR = "unexpected_software_error"


@dataclass(frozen=True)
class PartialRunMetrics:
    """Metrics computed only over an incomplete run's observed interval.

    ``observed_interval_seconds`` is the interval that actually produced
    solver-backed service samples (0 through the last valid sample). It is
    not the intended horizon: the unobserved remainder must never be
    treated as zero service or as full service, and these metrics are not
    directly comparable with full-horizon metrics.
    """

    observed_interval_seconds: float
    intended_horizon_seconds: float
    last_valid_seconds: Optional[float]
    power: Optional[DomainMetrics]
    water: Optional[DomainMetrics]


@dataclass(frozen=True)
class RunFailure:
    """Structured record of a run that ended before its horizon.

    Separates what was observed (``last_valid_seconds``,
    ``observed_interval_seconds``, partial metrics) from the failure
    classification and its exception evidence. ``unobserved_seconds`` is
    the remainder of the intended horizon for which no service
    measurement exists.
    """

    mode: str
    category: FailureCategory
    error_type: str
    message: str
    failed_at_seconds: Optional[float]
    last_valid_seconds: Optional[float]
    observed_interval_seconds: float
    unobserved_seconds: float
    intended_horizon_seconds: float
    events_processed: int
    cause_chain: tuple[str, ...]
    partial: Optional[PartialRunMetrics]
    partial_error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the failure."""
        partial: Optional[dict[str, Any]] = None
        if self.partial is not None:
            partial = {
                "observed_interval_seconds": self.partial.observed_interval_seconds,
                "intended_horizon_seconds": self.partial.intended_horizon_seconds,
                "last_valid_seconds": self.partial.last_valid_seconds,
                "power": (
                    asdict(self.partial.power)
                    if self.partial.power is not None
                    else None
                ),
                "water": (
                    asdict(self.partial.water)
                    if self.partial.water is not None
                    else None
                ),
            }
        return {
            "mode": self.mode,
            "category": self.category.value,
            "error_type": self.error_type,
            "error": self.message,
            "failed_at_seconds": self.failed_at_seconds,
            "last_valid_seconds": self.last_valid_seconds,
            "observed_interval_seconds": self.observed_interval_seconds,
            "unobserved_seconds": self.unobserved_seconds,
            "intended_horizon_seconds": self.intended_horizon_seconds,
            "events_processed": self.events_processed,
            "cause_chain": list(self.cause_chain),
            "partial": partial,
            "partial_error": self.partial_error,
        }


class ExperimentRunFailure(RuntimeError):
    """Raised when an experiment run cannot complete its horizon.

    Wraps a :class:`RunFailure` so callers can record the failure
    category, the last valid timestep, and partial-interval metrics
    without re-deriving them from the exception message.
    """

    def __init__(self, failure: RunFailure) -> None:
        super().__init__(failure.message)
        self.failure = failure


# Exception-chain markers that identify a WNTR non-convergence rather
# than an unrelated software defect. These come from the water adapter's
# zero-row diagnostic and WNTR's own non-convergence warning.
_NON_CONVERGENCE_MARKERS = (
    "no hydraulic results",
    "did not converge",
    "maximum iterations",
    "exceeded maximum number of trials",
)


def _exception_chain(error: BaseException) -> list[BaseException]:
    """Return ``error`` and its cause/context chain, without cycles."""
    chain: list[BaseException] = []
    seen: set[int] = set()
    current: Optional[BaseException] = error
    while current is not None and id(current) not in seen:
        chain.append(current)
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return chain


def classify_run_failure(error: BaseException) -> FailureCategory:
    """Classify a failed run conservatively from its exception chain.

    Only an explicit solver non-convergence marker is reported as
    :attr:`FailureCategory.SOLVER_NON_CONVERGENCE`. Adapter rejections
    that are not solver failures are invalid input, ``ValueError`` is an
    invalid configuration, and anything else is an unexpected software
    error. A software defect is never reported as a hydraulic finding.
    """
    chain = _exception_chain(error)
    # A typed solver category is authoritative. The power adapter uses it
    # to keep a non-converged Newton-Raphson solve distinct from a malformed
    # result; both are AdapterValidationError subclasses, so the generic
    # invalid-input fallback must not hide that distinction.
    if any(
        getattr(exc, "category", None) == "non_convergence" for exc in chain
    ):
        return FailureCategory.SOLVER_NON_CONVERGENCE
    combined = " | ".join(str(exc) for exc in chain).lower()
    if any(marker in combined for marker in _NON_CONVERGENCE_MARKERS):
        return FailureCategory.SOLVER_NON_CONVERGENCE
    if any(isinstance(exc, AdapterValidationError) for exc in chain):
        return FailureCategory.INVALID_INPUT
    if any(isinstance(exc, ValueError) for exc in chain):
        return FailureCategory.INVALID_CONFIGURATION
    return FailureCategory.UNEXPECTED_SOFTWARE_ERROR


def _partial_metrics(
    history: Sequence[Any], intended_horizon_seconds: float
) -> tuple[Optional[PartialRunMetrics], Optional[str]]:
    """Build observed-interval metrics from the service history so far.

    The curve is truncated at the last recorded sample. No value is
    invented for the unobserved remainder, and the intended horizon is
    recorded alongside the observed interval so the two cannot be
    confused.
    """
    points = list(history)
    if not points:
        return None, None
    last_valid = float(points[-1].simulation_time)
    if last_valid <= 0.0:
        return None, None
    try:
        power_curve = _service_curve_from_history(
            "power", points, last_valid
        )
        water_curve = _service_curve_from_history(
            "water", points, last_valid
        )
        observed = PartialRunMetrics(
            observed_interval_seconds=last_valid,
            intended_horizon_seconds=float(intended_horizon_seconds),
            last_valid_seconds=last_valid,
            power=_domain_metrics("power", power_curve, last_valid),
            water=_domain_metrics("water", water_curve, last_valid),
        )
    except (KeyError, TypeError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return observed, None


def _build_run_failure(
    config: ExperimentConfig,
    mode: str,
    coord: SimulationCoordinator,
    error: BaseException,
) -> ExperimentRunFailure:
    """Build a structured failure record from a failed coordinator run."""
    history = list(getattr(coord, "service_history", []))
    last_valid = float(history[-1].simulation_time) if history else None
    observed = last_valid if last_valid is not None else 0.0
    intended = float(config.horizon_seconds)
    partial, partial_error = _partial_metrics(history, intended)
    failure = RunFailure(
        mode=mode,
        category=classify_run_failure(error),
        error_type=type(error).__name__,
        message=str(error),
        failed_at_seconds=float(getattr(coord, "simulation_time", 0.0)),
        last_valid_seconds=last_valid,
        observed_interval_seconds=observed,
        unobserved_seconds=max(0.0, intended - observed),
        intended_horizon_seconds=intended,
        events_processed=int(getattr(coord, "events_processed", 0)),
        cause_chain=tuple(
            f"{type(item).__name__}: {item}"
            for item in _exception_chain(error)
        ),
        partial=partial,
        partial_error=partial_error,
    )
    return ExperimentRunFailure(failure)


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

    try:
        manifest = coord.run(scenario_hash=config.provenance)
    except Exception as error:  # noqa: BLE001 - recorded as structured failure
        raise _build_run_failure(config, mode, coord, error) from error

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

    Creates a canonical
    :class:`~inframesh.experiments.run_record.ExperimentRunRecord` for this
    execution via the shared experiment execution service.

    Args:
        setup: benchmark setup defining networks, bus/line indices, pump
            label, and coupling ID.
        config: experiment configuration. Defaults to the documented
            48 h default experiment.

    Returns:
        An :class:`ExperimentResult` with per-mode metrics and a comparison,
        with the canonical run_id available via the returned result's
        config (the run record is persisted separately).

    Raises:
        ValueError: if the coupling cannot be built (e.g. no pump asset
            with the specified label in the water network).
    """
    if config is None:
        config = ExperimentConfig()

    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = stable_hash(
        asdict(config) if hasattr(config, "__dataclass_fields__") else config
    )
    benchmark_id = f"{setup.power_benchmark.id}:{setup.water_benchmark.id}"
    scenario_id = "power_water_cascade_coupled"

    run_id = f"run:benchmark:generic:{uuid.uuid4()}"

    provenance = build_provenance(
        config={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
            "outage_time_seconds": config.outage_time_seconds,
            "repair_time_seconds": config.repair_time_seconds,
            "benchmark_id": benchmark_id,
        },
        inputs={
            "power_benchmark": setup.power_benchmark.id,
            "water_benchmark": setup.water_benchmark.id,
            "pump_mappings": [
                {
                    "bus_index": m.bus_index,
                    "pump_label": m.pump_label,
                    "coupling_id": m.coupling_id,
                }
                for m in (setup.pump_mappings or [])
            ],
        },
        environment=None,
        rerun_command=None,
        entry_point=(
            "inframesh.experiments.power_water.generic_runner:run_experiment"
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
            "inframesh.experiments.power_water.generic_runner:run_experiment"
        ),
        started_at_utc=started_at_utc,
    )

    # Persist the created record and advance to running before execution.
    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    error: Optional[str] = None
    result: Optional[ExperimentResult] = None

    try:
        _, power = setup.build_power(config)
        water = setup.build_water(config)
        couplings = build_couplings_generic(
            power, water, config, pump_mappings=setup.pump_mappings
        )

        isolated = _run_mode(config, setup, "isolated")
        coupled = _run_mode(config, setup, "coupled", couplings=couplings)

        water_additional_deficit = (
            coupled.water.cumulative_deficit - isolated.water.cumulative_deficit
        )
        water_resilience_loss = (
            isolated.water.resilience_score - coupled.water.resilience_score
        )

        cascade_summary = (
            f"water mean service: isolated {isolated.water.mean_availability}, "
            f"coupled {coupled.water.mean_availability}; "
            f"cumulative deficit increase {water_additional_deficit:.4f} "
            f"service-seconds; resilience loss {water_resilience_loss:.4f}"
        )

        result = ExperimentResult(
            config=config,
            setup=setup,
            isolated=isolated,
            coupled=coupled,
            water_additional_deficit=round(water_additional_deficit, 4),
            water_resilience_loss=round(water_resilience_loss, 4),
            cascade_summary=cascade_summary,
            run_id=run_id,
        )
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except Exception as exc:  # noqa: BLE001 - runner boundary records failure
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        error = f"{type(exc).__name__}: {exc}"

    # Persist completion or failure.
    if error is not None:
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category="ExperimentExecutionError",
            error_message=error,
        )
        raise ValueError(error)
    else:
        assert result is not None
        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={
                "isolated_water_resilience": result.isolated.water.resilience_score,
                "coupled_water_resilience": result.coupled.water.resilience_score,
                "water_resilience_loss": result.water_resilience_loss,
                "water_additional_deficit": result.water_additional_deficit,
                "isolated_power_mean_service": result.isolated.power.mean_availability,
                "coupled_power_mean_service": result.coupled.power.mean_availability,
                "isolated_water_mean_service": result.isolated.water.mean_availability,
                "coupled_water_mean_service": result.coupled.water.mean_availability,
            },
            artifact_hashes={},
        )

    return replace(result, run_id=run_id)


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

