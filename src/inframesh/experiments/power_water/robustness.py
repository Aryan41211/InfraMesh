"""Failure-aware robustness, sensitivity and uncertainty protocol (Phase 3).

This module provides the experiment *design* and *analysis* primitives for
Research Validation Phase 3. It deliberately contains no benchmark-specific
ranges: the caller supplies :class:`ParameterDomain` objects with explicit
values, distributions and rationale, and the module turns them into trials,
executes them through the existing solver-backed runner, and summarises the
outcomes without hiding failures.

Design rules:

* Successful, infeasible and failed runs are recorded separately. A run
  that stops before its horizon is a *failure* with an observed interval;
  the unobserved remainder is never treated as zero service.
* A configuration rejected by :class:`ExperimentConfig` validation is
  *infeasible* and is not executed.
* Descriptive statistics are computed only over successful full-horizon
  runs. Failure rates and their concentration are reported alongside, so a
  successful-run average can never imply that every configuration worked.
* Repeated trials use explicit seeds derived from one master seed, and
  every trial records its full configuration and a unique experiment ID.
* Matched trials across benchmark setups sample the same parameter values
  from the same master seed (common random numbers), because the
  comparison is only meaningful when the sampled configuration matches.

The module is solver-agnostic: :func:`run_trial` accepts any callable with
the :func:`~inframesh.experiments.power_water.generic_runner.run_coupled_scenario`
signature, which keeps the protocol testable without a solver.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Optional, Sequence

import numpy as np
from scipy import stats

from inframesh.experiments.identity import (
    STATUS_CREATED,
    build_identity,
    stable_hash,
)
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import BenchmarkSetup
from inframesh.experiments.power_water.generic_runner import (
    ExperimentRunFailure,
    FailureCategory,
    ModeResult,
    classify_run_failure,
    run_coupled_scenario,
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
from inframesh.metrics.service_curve import ServiceCurve

# Configuration fields that the protocol can vary, with the parameter name
# used in trial records. Hours are converted to seconds when applied; the
# derived outage window (start + duration) is applied together so that an
# OAT sweep of one timing field holds the other fixed.
_TIME_PARAMETERS = {
    "outage_start_hours": "outage_time_seconds",
    "outage_duration_hours": "duration",
    "macro_step_seconds": "macro_step_seconds",
}

_DIRECT_PARAMETERS = {
    "pump_load_kw",
    "pump_load_kvar",
    "pump_hydraulic_kw",
    "pump_flow_m3s",
    "pump_head_m",
    "pump_efficiency",
    "motor_efficiency",
    "power_factor",
    "demand_model",
    "minimum_pressure_m",
    "required_pressure_m",
    "pressure_exponent",
    "seed",
}

SUPPORTED_PARAMETERS = frozenset(_TIME_PARAMETERS) | frozenset(_DIRECT_PARAMETERS)

#: Status of one trial. ``infeasible`` means the configuration was rejected
#: before execution; ``failed`` means the run started and stopped early.
STATUS_SUCCESS = "success"
STATUS_INFEASIBLE = "infeasible"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class ParameterDomain:
    """Sampling and OAT domain for one genuinely influential parameter.

    Attributes:
        name: parameter name understood by :func:`apply_variation`.
        unit: unit shown in results (``"h"``, ``"s"``, ``"-"``, ``"m"``).
        rationale: why the parameter matters for the tested configuration
            and where its range comes from. Recorded verbatim in artefacts.
        values: OAT candidate values. Must include ``baseline``.
        distribution: ``"uniform"``, ``"log_uniform"``, ``"categorical"``
            or ``None`` when the parameter is not part of the repeated-trial
            design.
        lower: lower bound for ``uniform``/``log_uniform`` sampling.
        upper: upper bound for ``uniform``/``log_uniform`` sampling.
        quantize: optional step to snap sampled values onto (for example
            ``1.0`` hour so outage events land on a macro step). ``None``
            keeps the raw draw.
    """

    name: str
    unit: str
    rationale: str
    values: tuple[Any, ...]
    baseline: Any
    distribution: Optional[str] = None
    lower: Optional[float] = None
    upper: Optional[float] = None
    quantize: Optional[float] = None

    def __post_init__(self) -> None:
        if self.name not in SUPPORTED_PARAMETERS:
            raise ValueError(f"unsupported parameter: {self.name}")
        if self.baseline not in self.values:
            raise ValueError(
                f"{self.name}: baseline {self.baseline!r} not in values"
            )
        if self.quantize is not None and self.quantize <= 0.0:
            raise ValueError(f"{self.name}: quantize must be > 0")
        if self.distribution in (None, "categorical"):
            return
        if self.distribution not in ("uniform", "log_uniform"):
            raise ValueError(
                f"{self.name}: unknown distribution {self.distribution!r}"
            )
        if self.lower is None or self.upper is None:
            raise ValueError(
                f"{self.name}: {self.distribution} requires lower and upper"
            )
        if not self.lower < self.upper:
            raise ValueError(f"{self.name}: lower must be < upper")
        if self.distribution == "log_uniform" and self.lower <= 0.0:
            raise ValueError(
                f"{self.name}: log_uniform requires a positive lower bound"
            )


@dataclass(frozen=True)
class TrialSpec:
    """One fully specified trial, before execution.

    ``config`` is the validated :class:`ExperimentConfig` the runner will
    receive. ``varied`` records only the parameters changed from the base
    configuration, which is what the sensitivity and failure-concentration
    analysis groups by.
    """

    trial_id: str
    setup_id: str
    design: str
    seed: int
    varied: Mapping[str, Any]
    config: ExperimentConfig


@dataclass(frozen=True)
class TrialOutcome:
    """Execution result of one trial, success or not.

    ``metrics`` is ``None`` unless the run completed its horizon. A failed
    run keeps its observed interval and last valid sample so the missing
    remainder cannot be mistaken for measured service.
    """

    experiment_id: str
    trial_id: str
    setup_id: str
    design: str
    seed: int
    varied: Mapping[str, Any]
    config: Mapping[str, Any]
    status: str
    category: Optional[str]
    failed_at_seconds: Optional[float]
    last_valid_seconds: Optional[float]
    observed_interval_seconds: float
    intended_horizon_seconds: float
    events_processed: Optional[int]
    metrics: Optional[Mapping[str, Optional[float]]]
    observed_service_reduction: Optional[bool] = None
    note: str = ""

    @property
    def succeeded(self) -> bool:
        return self.status == STATUS_SUCCESS

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable record (no NaN/inf values)."""
        return {
            "experiment_id": self.experiment_id,
            "trial_id": self.trial_id,
            "setup_id": self.setup_id,
            "design": self.design,
            "seed": self.seed,
            "varied": dict(self.varied),
            "config": {
                key: _json_value(value) for key, value in self.config.items()
            },
            "status": self.status,
            "category": self.category,
            "failed_at_seconds": self.failed_at_seconds,
            "last_valid_seconds": self.last_valid_seconds,
            "observed_interval_seconds": self.observed_interval_seconds,
            "intended_horizon_seconds": self.intended_horizon_seconds,
            "events_processed": self.events_processed,
            "metrics": (
                {
                    key: _json_value(value)
                    for key, value in self.metrics.items()
                }
                if self.metrics is not None
                else None
            ),
            "observed_service_reduction": self.observed_service_reduction,
            "note": self.note,
        }


@dataclass(frozen=True)
class DescriptiveStats:
    """Descriptive statistics over successful trials only."""

    n: int
    mean: float
    std: float
    median: float
    minimum: float
    maximum: float
    q05: Optional[float]
    q95: Optional[float]
    ci95_low: Optional[float]
    ci95_high: Optional[float]
    ci_method: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "mean": self.mean,
            "std": self.std,
            "median": self.median,
            "min": self.minimum,
            "max": self.maximum,
            "q05": self.q05,
            "q95": self.q95,
            "ci95_low": self.ci95_low,
            "ci95_high": self.ci95_high,
            "ci_method": self.ci_method,
        }


@dataclass(frozen=True)
class TrialSummary:
    """Success/failure accounting plus metrics over successful trials."""

    total: int
    successes: int
    failures: int
    infeasible: int
    failure_rate: float
    failure_rate_definition: str
    categories: Mapping[str, int]
    metrics: Mapping[str, DescriptiveStats]
    failure_concentration: Mapping[str, Mapping[str, Mapping[str, int]]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "successes": self.successes,
            "failures": self.failures,
            "infeasible": self.infeasible,
            "failure_rate": self.failure_rate,
            "failure_rate_definition": self.failure_rate_definition,
            "categories": dict(self.categories),
            "metrics": {
                key: value.to_dict() for key, value in self.metrics.items()
            },
            "failure_concentration": {
                parameter: {
                    value: dict(counts) for value, counts in by_value.items()
                }
                for parameter, by_value in self.failure_concentration.items()
            },
        }


# ---------------------------------------------------------------------------
# Configuration construction
# ---------------------------------------------------------------------------


def apply_variation(
    base: ExperimentConfig, variation: Mapping[str, Any]
) -> ExperimentConfig:
    """Return a validated config with ``variation`` applied to ``base``.

    ``outage_duration_hours`` and ``outage_start_hours`` are applied as a
    pair so that varying one holds the other fixed: the repair time is
    always ``outage start + duration``.

    Raises:
        ValueError: for an unknown parameter name or an invalid resulting
            configuration (caught from :class:`ExperimentConfig`).
    """
    unknown = set(variation) - SUPPORTED_PARAMETERS
    if unknown:
        raise ValueError(f"unsupported parameters: {sorted(unknown)}")

    updates: dict[str, Any] = {}
    if {"outage_start_hours", "outage_duration_hours"} & set(variation):
        start = float(variation.get("outage_start_hours", base.outage_hour))
        duration = float(
            variation.get(
                "outage_duration_hours",
                (
                    base.repair_time_seconds - base.outage_time_seconds
                )
                / 3600.0,
            )
        )
        updates["outage_time_seconds"] = int(round(start * 3600))
        updates["repair_time_seconds"] = int(
            round((start + duration) * 3600)
        )
    if "macro_step_seconds" in variation:
        updates["macro_step_seconds"] = int(variation["macro_step_seconds"])
    for name in _DIRECT_PARAMETERS:
        if name in variation:
            updates[name] = variation[name]
    return replace_config(base, updates)


def replace_config(
    base: ExperimentConfig, updates: Mapping[str, Any]
) -> ExperimentConfig:
    """Return a new config with ``updates`` applied and validation run."""
    fields = {key: getattr(base, key) for key in base.__dataclass_fields__}
    fields.update(updates)
    return ExperimentConfig(**fields)


def is_feasible(base: ExperimentConfig, variation: Mapping[str, Any]) -> bool:
    """Return whether the variation yields a valid experiment config."""
    try:
        apply_variation(base, variation)
    except (TypeError, ValueError):
        return False
    return True


def baseline_trial(
    setup_id: str,
    base: ExperimentConfig,
    design: str = "baseline",
) -> TrialSpec:
    """Return the all-parameters-at-baseline reference trial."""
    return TrialSpec(
        trial_id=f"{design}-baseline",
        setup_id=setup_id,
        design=design,
        seed=base.seed,
        varied={},
        config=base,
    )


def oat_trials(
    setup_id: str,
    base: ExperimentConfig,
    domains: Sequence[ParameterDomain],
    design: str = "oat",
) -> tuple[list[TrialSpec], list["InfeasibleSpec"]]:
    """Build one-factor-at-a-time trials and infeasible candidates.

    Every parameter is varied alone while all others keep the base value.
    The baseline value of each domain is skipped because the single
    baseline trial represents it; callers should run
    :func:`baseline_trial` as the anchor for deltas.

    Returns:
        ``(trials, infeasible)`` where ``infeasible`` records candidate
        variations rejected by config validation instead of dropping them.
    """
    trials: list[TrialSpec] = []
    infeasible: list[InfeasibleSpec] = []
    seen: set[tuple[str, str]] = set()
    for domain in domains:
        for value in domain.values:
            if value == domain.baseline:
                continue
            variation = {domain.name: value}
            trial_id = f"{design}-{domain.name}-{_slug(value)}"
            if (trial_id, setup_id) in seen:
                continue
            seen.add((trial_id, setup_id))
            if not is_feasible(base, variation):
                infeasible.append(
                    InfeasibleSpec(
                        trial_id=trial_id,
                        setup_id=setup_id,
                        design=design,
                        varied=variation,
                        reason="configuration rejected by ExperimentConfig",
                    )
                )
                continue
            trials.append(
                TrialSpec(
                    trial_id=trial_id,
                    setup_id=setup_id,
                    design=design,
                    seed=base.seed,
                    varied=variation,
                    config=apply_variation(base, variation),
                )
            )
    return trials, infeasible


@dataclass(frozen=True)
class InfeasibleSpec:
    """A candidate variation rejected before execution."""

    trial_id: str
    setup_id: str
    design: str
    varied: Mapping[str, Any]
    reason: str

    def to_outcome(self, base: ExperimentConfig) -> TrialOutcome:
        return TrialOutcome(
            experiment_id=f"phase3-{self.design}-{self.setup_id}-{self.trial_id}",
            trial_id=self.trial_id,
            setup_id=self.setup_id,
            design=self.design,
            seed=base.seed,
            varied=dict(self.varied),
            config={
                key: getattr(base, key)
                for key in base.__dataclass_fields__
            },
            status=STATUS_INFEASIBLE,
            category=FailureCategory.INVALID_CONFIGURATION.value,
            failed_at_seconds=None,
            last_valid_seconds=None,
            observed_interval_seconds=0.0,
            intended_horizon_seconds=float(base.horizon_seconds),
            events_processed=None,
            metrics=None,
            observed_service_reduction=None,
            note=self.reason,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "trial_id": self.trial_id,
            "setup_id": self.setup_id,
            "design": self.design,
            "varied": dict(self.varied),
            "reason": self.reason,
        }


# ---------------------------------------------------------------------------
# Sampling
# ---------------------------------------------------------------------------


def sample_specs(
    setup_id: str,
    base: ExperimentConfig,
    domains: Sequence[ParameterDomain],
    n_trials: int,
    master_seed: int,
    design: str = "monte_carlo",
) -> list[TrialSpec]:
    """Sample ``n_trials`` configurations with explicit, reproducible seeds.

    Each trial uses its own child seed sequence, so the sampled values do
    not depend on how many trials are drawn or on the order of the domains.
    Sampling the same ``(domains, n_trials, master_seed)`` on another setup
    yields identical parameter values (common random numbers), because the
    setup ID is not part of the seed sequence.
    """
    if n_trials <= 0:
        raise ValueError("n_trials must be positive")
    samplers = [domain for domain in domains if domain.distribution]
    if not samplers:
        raise ValueError("no domain has a sampling distribution")

    child_seeds = np.random.SeedSequence(master_seed).spawn(n_trials)
    specs: list[TrialSpec] = []
    for index, child in enumerate(child_seeds):
        rng = np.random.default_rng(child)
        variation: dict[str, Any] = {}
        for domain in samplers:
            variation[domain.name] = _draw(domain, rng)
        config = apply_variation(base, {**variation, "seed": int(child.generate_state(1)[0])})
        specs.append(
            TrialSpec(
                trial_id=f"{design}-t{index + 1:03d}",
                setup_id=setup_id,
                design=design,
                seed=config.seed,
                varied=variation,
                config=config,
            )
        )
    return specs


def _draw(domain: ParameterDomain, rng: np.random.Generator) -> Any:
    if domain.distribution == "categorical":
        return domain.values[int(rng.integers(0, len(domain.values)))]
    assert domain.lower is not None and domain.upper is not None
    if domain.distribution == "log_uniform":
        log_value = rng.uniform(math.log(domain.lower), math.log(domain.upper))
        value = float(math.exp(log_value))
    else:
        value = float(rng.uniform(domain.lower, domain.upper))
    if domain.quantize is not None:
        value = round(value / domain.quantize) * domain.quantize
    return value


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

Runner = Callable[[BenchmarkSetup, ExperimentConfig], ModeResult]


def run_trial(
    setup: BenchmarkSetup,
    spec: TrialSpec,
    runner: Runner = run_coupled_scenario,
    reference: Optional[ModeResult] = None,
) -> TrialOutcome:
    """Execute one trial and record success, infeasibility or failure.

    ``reference`` is an optional outage-free run of the same setup. When it
    is supplied, service reduction and resilience loss are reported relative
    to what the configuration actually delivers without the outage, not
    against an assumed service of 1.0.

    Each trial execution creates a canonical
    :class:`~inframesh.experiments.run_record.ExperimentRunRecord` via the
    shared experiment execution service, so robustness trial results are
    durable and traceable across process restarts.
    """
    started_at_utc = datetime.now(timezone.utc).isoformat()
    code_revision = current_git_sha()
    config_hash = stable_hash(_config_dict(spec.config))
    benchmark_id = f"robustness:{spec.setup_id}"
    scenario_id = spec.trial_id

    run_id = f"run:robustness:{spec.design}:{spec.trial_id}:{uuid.uuid4()}"

    provenance = build_provenance(
        config=_config_dict(spec.config),
        inputs={
            "design": spec.design,
            "setup_id": spec.setup_id,
            "trial_id": spec.trial_id,
            "varied": dict(spec.varied),
        },
        environment=None,
        rerun_command=None,
        entry_point=(
            "inframesh.experiments.power_water.robustness:run_trial"
        ),
        identity=build_identity(
            benchmark_id=benchmark_id,
            scenario_id=scenario_id,
            policy_id=None,
            config_hash=config_hash,
            code_revision=code_revision,
            random_seed=spec.seed,
            simulation_horizon_seconds=spec.config.horizon_seconds,
            started_at_utc=started_at_utc,
            execution_status=STATUS_CREATED,
        ),
    )

    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=spec.seed,
        horizon_seconds=spec.config.horizon_seconds,
        macro_step_seconds=spec.config.macro_step_seconds,
        scenario_hash=None,
        policy_id=None,
        code_revision=code_revision,
        working_tree_dirty=None,
        provenance=provenance,
        entry_point=(
            "inframesh.experiments.power_water.robustness:run_trial"
        ),
        started_at_utc=started_at_utc,
    )

    # Persist the created record and advance to running before execution.
    register_run(record)
    start_run(run_id)

    completed_at_utc: Optional[str] = None
    error: Optional[str] = None
    failure_category: Optional[str] = None
    failure_message: Optional[str] = None
    failed_at_seconds: Optional[float] = None
    last_valid_seconds: Optional[float] = None
    observed_interval_seconds: float = 0.0
    result: Optional[ModeResult] = None

    try:
        result = runner(setup, spec.config)
        completed_at_utc = datetime.now(timezone.utc).isoformat()
    except ExperimentRunFailure as exc:
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        failure = exc.failure
        error = str(exc)
        failure_category = failure.category.value
        failure_message = (
            "run stopped before the horizon; the unobserved remainder "
            "was not measured and is not zero service"
        )
        failed_at_seconds = failure.failed_at_seconds
        last_valid_seconds = failure.last_valid_seconds
        observed_interval_seconds = failure.observed_interval_seconds
    except Exception as exc:  # noqa: BLE001 - classified, never dropped
        completed_at_utc = datetime.now(timezone.utc).isoformat()
        failure_category = classify_run_failure(exc).value
        failure_message = f"{type(exc).__name__}: {exc}"
        error = failure_message

    # Persist completion or failure.
    if error is not None:
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category=failure_category or "ExperimentError",
            error_message=failure_message or error,
        )
    else:
        assert result is not None
        observed_interval_seconds = float(spec.config.horizon_seconds)
        metrics = _metrics_from_result(result, reference, spec.config)
        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            metric_results={k: v for k, v in metrics.items() if v is not None},
            artifact_hashes={},
        )

    metrics = _metrics_from_result(result, reference, spec.config) if result is not None else None
    return TrialOutcome(
        experiment_id=_experiment_id(spec),
        trial_id=spec.trial_id,
        setup_id=spec.setup_id,
        design=spec.design,
        seed=spec.seed,
        varied=dict(spec.varied),
        config=_config_dict(spec.config),
        status=STATUS_FAILED if error is not None else STATUS_SUCCESS,
        category=failure_category,
        failed_at_seconds=failed_at_seconds,
        last_valid_seconds=last_valid_seconds,
        observed_interval_seconds=observed_interval_seconds,
        intended_horizon_seconds=float(spec.config.horizon_seconds),
        events_processed=result.events_processed if result is not None else None,
        metrics=metrics,
        observed_service_reduction=(
            None
            if reference is None or result is None
            else result.water.mean_availability
            < reference.water.mean_availability - 1e-9
        ),
        note=failure_message if error is not None else "",
    )


def run_trials(
    setup: BenchmarkSetup,
    specs: Sequence[TrialSpec],
    runner: Runner = run_coupled_scenario,
    reference: Optional[ModeResult] = None,
) -> list[TrialOutcome]:
    """Execute trials sequentially and return one outcome per spec."""
    return [run_trial(setup, spec, runner=runner, reference=reference) for spec in specs]


def ensure_unique_experiment_ids(outcomes: Sequence[TrialOutcome]) -> None:
    """Raise if two trials would share an experiment ID.

    Repeated trials must never overwrite one another in a result artifact.
    """
    ids = [outcome.experiment_id for outcome in outcomes]
    duplicates = {item for item in ids if ids.count(item) > 1}
    if duplicates:
        raise ValueError(f"duplicate experiment IDs: {sorted(duplicates)}")


def _experiment_id(spec: TrialSpec) -> str:
    return (
        f"phase3-{spec.design}-{spec.setup_id}-{spec.trial_id}-s{spec.seed}"
    )


def _config_dict(config: ExperimentConfig) -> dict[str, Any]:
    return {
        key: getattr(config, key) for key in config.__dataclass_fields__
    }


def _metrics_from_result(
    result: ModeResult,
    reference: Optional[ModeResult],
    config: ExperimentConfig,
) -> dict[str, Optional[float]]:
    metrics: dict[str, Optional[float]] = {
        "water_mean_availability": result.water.mean_availability,
        "water_min_availability": result.water.min_availability,
        "water_cumulative_deficit": result.water.cumulative_deficit,
        "water_resilience_score": result.water.resilience_score,
        "water_t90_seconds": result.water.t90_seconds,
        "power_mean_availability": result.power.mean_availability,
        "water_restoration_delay_seconds": service_restoration_delay(
            result.water_curve,
            repair_seconds=float(config.repair_time_seconds),
            horizon_seconds=float(config.horizon_seconds),
        ),
    }
    if reference is not None:
        metrics["water_service_loss_vs_reference"] = (
            reference.water.mean_availability - result.water.mean_availability
        )
        metrics["water_resilience_loss_vs_reference"] = (
            reference.water.resilience_score - result.water.resilience_score
        )
        metrics["water_additional_deficit"] = max(
            0.0,
            result.water.cumulative_deficit
            - reference.water.cumulative_deficit,
        )
    return metrics


def service_restoration_delay(
    curve: ServiceCurve,
    repair_seconds: float,
    horizon_seconds: Optional[float] = None,
    threshold: float = 0.9,
) -> Optional[float]:
    """Return seconds from repair to sustained recovery, or ``None``.

    Sustained recovery means availability is at least ``threshold`` from a
    sample at or after ``repair_seconds`` through the end of the curve. A
    single recovered sample followed by a drop does not count, and a curve
    that never reaches the threshold is reported as not recovered rather
    than as a recovery time.
    """
    points = [
        point
        for point in curve.points
        if point.simulation_time >= repair_seconds - 1e-9
    ]
    if horizon_seconds is not None:
        points = [
            point
            for point in points
            if point.simulation_time <= horizon_seconds + 1e-9
        ]
    if not points:
        return None
    recovery_index: Optional[int] = None
    for index in range(len(points) - 1, -1, -1):
        if points[index].availability < threshold:
            recovery_index = index + 1
            break
    if recovery_index is None:
        recovery_index = 0
    if recovery_index >= len(points):
        return None
    return max(
        0.0,
        float(points[recovery_index].simulation_time - repair_seconds),
    )


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------


def describe(
    values: Sequence[float], confidence: float = 0.95
) -> Optional[DescriptiveStats]:
    """Return descriptive statistics, or ``None`` for an empty sample.

    A Student-t confidence interval is reported only when there are at
    least two observations; with one observation there is no estimable
    variance and the interval is reported as ``None`` rather than invented.
    """
    clean = [float(value) for value in values if value is not None]
    if not clean:
        return None
    n = len(clean)
    mean = float(np.mean(clean))
    std = float(np.std(clean, ddof=1)) if n > 1 else 0.0
    q05, q95 = (
        (float(np.quantile(clean, 0.05)), float(np.quantile(clean, 0.95)))
        if n > 1
        else (None, None)
    )
    ci_low: Optional[float] = None
    ci_high: Optional[float] = None
    ci_method = "insufficient_replicates"
    if n > 1 and std > 0.0:
        standard_error = std / math.sqrt(n)
        half_width = float(
            stats.t.ppf(0.5 + confidence / 2.0, n - 1) * standard_error
        )
        ci_low = mean - half_width
        ci_high = mean + half_width
        ci_method = f"student_t_{int(confidence * 100)}"
    return DescriptiveStats(
        n=n,
        mean=mean,
        std=std,
        median=float(np.median(clean)),
        minimum=min(clean),
        maximum=max(clean),
        q05=q05,
        q95=q95,
        ci95_low=ci_low,
        ci95_high=ci_high,
        ci_method=ci_method,
    )


def summarise(
    outcomes: Sequence[TrialOutcome],
    metric_names: Optional[Sequence[str]] = None,
) -> TrialSummary:
    """Summarise outcomes without letting failures disappear.

    ``failure_rate`` is ``failures / (successes + failures)``; infeasible
    candidates are excluded from the denominator because they were never
    executed, but they are counted and reported separately. Metrics are
    computed only over successful full-horizon trials.
    """
    total = len(outcomes)
    successes = [item for item in outcomes if item.status == STATUS_SUCCESS]
    failures = [item for item in outcomes if item.status == STATUS_FAILED]
    infeasible = [
        item for item in outcomes if item.status == STATUS_INFEASIBLE
    ]
    executed = len(successes) + len(failures)
    categories: dict[str, int] = {}
    for item in failures:
        key = item.category or "unclassified"
        categories[key] = categories.get(key, 0) + 1

    names = list(metric_names or [])
    if not names:
        seen: set[str] = set()
        for item in successes:
            for key in (item.metrics or {}):
                seen.add(key)
        names = sorted(seen)
    metrics: dict[str, DescriptiveStats] = {}
    for name in names:
        values = [
            (item.metrics or {}).get(name)
            for item in successes
            if (item.metrics or {}).get(name) is not None
        ]
        stats_result = describe([value for value in values if value is not None])
        if stats_result is not None:
            metrics[name] = stats_result

    return TrialSummary(
        total=total,
        successes=len(successes),
        failures=len(failures),
        infeasible=len(infeasible),
        failure_rate=(len(failures) / executed) if executed else 0.0,
        failure_rate_definition=(
            "failures / (successes + failures); infeasible candidates "
            "excluded because they were never executed"
        ),
        categories=categories,
        metrics=metrics,
        failure_concentration=_failure_concentration(outcomes),
    )


def _failure_concentration(
    outcomes: Sequence[TrialOutcome],
) -> dict[str, dict[str, dict[str, int]]]:
    """Count outcomes by parameter value across multi-valued parameters.

    A failure rate concentrated in one region is evidence that the
    successful-run statistics are conditional on that region, not a sample
    of it. Parameters that only ever take one value are omitted because
    they cannot explain variation.
    """
    by_parameter: dict[str, dict[str, dict[str, int]]] = {}
    all_values: dict[str, set[str]] = {}
    for item in outcomes:
        for name, value in item.varied.items():
            key = _slug(value)
            all_values.setdefault(name, set()).add(key)
            counts = by_parameter.setdefault(name, {}).setdefault(
                key, {"success": 0, "failed": 0, "infeasible": 0}
            )
            if item.status == STATUS_SUCCESS:
                counts["success"] += 1
            elif item.status == STATUS_FAILED:
                counts["failed"] += 1
            else:
                counts["infeasible"] += 1
    return {
        name: by_value
        for name, by_value in by_parameter.items()
        if len(all_values[name]) > 1
    }


def _slug(value: Any) -> str:
    text = str(value)
    return text.replace(".", "p").replace("-", "m").replace(" ", "_")


def _json_value(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value
