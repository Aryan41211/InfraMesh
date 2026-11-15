"""Run the Phase 3 robustness, sensitivity and uncertainty experiments.

Three designs are supported:

``oat``
    One-factor-at-a-time sensitivity on a 48 h horizon. Each parameter is
    varied alone against the documented baseline configuration, and every
    outcome records absolute service/resilience metrics plus the change
    from the baseline trial.
``mc``
    Seeded repeated trials over explicit scenario ranges. Trials record
    success, infeasibility or failure separately; the summary reports
    success counts, failure categories, failure concentration and
    descriptive statistics over successful full-horizon runs only.
``bounded``
    The same repeated-trial protocol on a fixed 12 h horizon. It exists
    because no 48 h KY4 trial completes; the shorter horizon is identical
    for every setup and is not chosen per run.
``cross``
    Pair two ``mc`` or two ``bounded`` artifacts produced from the same
    master seed (common random numbers) and report matched outcome
    differences. This does not add trials; it compares configurations on
    identical sampled inputs.

Usage::

    python ops/run_phase3_experiments.py --design oat \
        --setup-id ieee30-net3 --out outputs/phase3/oat_net3.json

    python ops/run_phase3_experiments.py --design mc \
        --setup-id ieee30-ky4 --trials 20 \
        --out outputs/phase3/mc_ky4.json

    python ops/run_phase3_experiments.py --design cross \
        --left outputs/phase3/mc_net3.json \
        --right outputs/phase3/mc_ky4.json \
        --out outputs/phase3/mc_cross.json

Every trial uses a fresh benchmark build and the real pandapower + WNTR
solvers through the coordinator. The 48 h horizon and 1 h macro step match
the documented baseline experiment. Scenario ranges are labelled choices,
not calibrated probability distributions.
"""

from __future__ import annotations

import argparse
import json
import platform
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

import networkx as nx
import numpy as np
import pandapower as pp
import scipy
import wntr

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import (
    BenchmarkSetup,
    get_benchmark_setup,
)
from inframesh.experiments.power_water.generic_runner import (
    ExperimentRunFailure,
    ModeResult,
    classify_run_failure,
    run_coupled_scenario,
)
from inframesh.experiments.power_water.robustness import (
    ParameterDomain,
    TrialOutcome,
    baseline_trial,
    describe,
    ensure_unique_experiment_ids,
    oat_trials,
    run_trial,
    run_trials,
    sample_specs,
    summarise,
)

DEFAULT_MASTER_SEED = 20261116
DEFAULT_TRIALS = 20

#: Horizon for the bounded repeated-trial design. It is short enough that
#: the KY4 configuration reaches its horizon instead of hitting the WNTR
#: non-convergence that ends every 48 h KY4 run. The value is fixed a
#: priori for every setup, so the comparison is not conditioned on where a
#: particular run happens to fail.
BOUNDED_HORIZON_HOURS = 12.0

# Metrics compared in OAT effect tables and paired cross-configuration
# analysis. Availability and resilience are "higher is better"; deficits
# and restoration delay are "lower is better".
COMPARED_METRICS = (
    "water_mean_availability",
    "water_min_availability",
    "water_resilience_score",
    "water_cumulative_deficit",
    "water_restoration_delay_seconds",
    "water_service_loss_vs_reference",
    "water_resilience_loss_vs_reference",
)


# ---------------------------------------------------------------------------
# Design definitions
# ---------------------------------------------------------------------------


def oat_domains(setup_id: str) -> list[ParameterDomain]:
    """Return the OAT domains for one benchmark setup.

    Only parameters that demonstrably influence the tested configuration
    are included. The pump efficiency chain and power factor are excluded
    because the implemented ``ON_OFF_CAPACITY`` rule compares available and
    rated power of the same pump, so the rating cancels out; those values
    cannot change the pump decision in this configuration.
    """
    durations: tuple[float, ...] = (6.0, 12.0, 18.0, 24.0, 30.0)
    if setup_id == "ieee30-ky4":
        # The Phase 2 sweep located the single-pump KY4 boundary near
        # 12 h; denser durations around it resolve the transition.
        durations = (6.0, 9.0, 12.0, 15.0, 18.0, 21.0, 24.0)
    return [
        ParameterDomain(
            name="outage_start_hours",
            unit="h",
            rationale=(
                "Shifts the power-line outage relative to the demand and "
                "tank-level trajectory while holding duration at 24 h. "
                "Values are macro-step aligned; the 48 h horizon keeps "
                "repair before the end at every level."
            ),
            values=(3.0, 6.0, 9.0, 12.0),
            baseline=6.0,
        ),
        ParameterDomain(
            name="outage_duration_hours",
            unit="h",
            rationale=(
                "Repair assumption: outage start stays at 6 h and the "
                "pump is reopened at start + duration. The range brackets "
                "the documented 24 h baseline and, for KY4, the Phase 2 "
                "single-pump failure boundary near 12 h."
            ),
            values=durations,
            baseline=24.0,
        ),
        ParameterDomain(
            name="required_pressure_m",
            unit="m",
            rationale=(
                "PDD pressure for full demand and the threshold used for "
                "binary service availability. 15-25 m covers the range "
                "typically used for distribution service; the value is "
                "configuration data, not a calibrated Pune measurement."
            ),
            values=(10.0, 15.0, 20.0, 25.0, 30.0),
            baseline=20.0,
        ),
        ParameterDomain(
            name="minimum_pressure_m",
            unit="m",
            rationale=(
                "PDD pressure at which delivered demand reaches zero. "
                "0-5 m covers the no-minimum assumption and a modest "
                "minimum; required pressure stays above it at every level."
            ),
            values=(0.0, 2.5, 5.0),
            baseline=0.0,
        ),
        ParameterDomain(
            name="pressure_exponent",
            unit="-",
            rationale=(
                "Shape of the PDD pressure-delivery relationship. "
                "0.25-1.0 brackets the 0.5 default without implying that "
                "any value is empirically calibrated for these benchmarks."
            ),
            values=(0.25, 0.5, 0.75, 1.0),
            baseline=0.5,
        ),
        ParameterDomain(
            name="demand_model",
            unit="-",
            rationale=(
                "Switches between pressure-driven demand (PDD) and "
                "demand-driven analysis (DDA). This is a model-structure "
                "assumption, not a continuous physical parameter; DDA may "
                "fail where PDD degrades service, which is recorded as a "
                "solver outcome rather than as zero service."
            ),
            values=("PDD", "DDA"),
            baseline="PDD",
        ),
        ParameterDomain(
            name="macro_step_seconds",
            unit="s",
            rationale=(
                "Tests whether the reported result depends on the 1 h "
                "reporting resolution. 7200 s keeps the outage (6 h) and "
                "repair (30 h) aligned to macro-step boundaries; finer "
                "steps are excluded because the WNTR reporting timestep "
                "and event alignment are fixed at 1 h."
            ),
            values=(3600, 7200),
            baseline=3600,
        ),
    ]


def mc_domains(setup_id: str) -> list[ParameterDomain]:
    """Return the repeated-trial sampling domains.

    Distributions are explicit scenario ranges because no empirical
    probability distribution exists for outage timing or hydraulic
    thresholds in these benchmarks. Timing parameters are quantized to
    1 h so events land on macro-step boundaries.
    """
    max_duration = 24.0 if setup_id == "ieee30-ky4" else 30.0
    return [
        ParameterDomain(
            name="outage_start_hours",
            unit="h",
            rationale=(
                "Uniform 3-12 h: the outage can begin before, at, or after "
                "the 6 h baseline. No empirical timing distribution is "
                "claimed; the range is a scenario choice."
            ),
            values=(6.0,),
            baseline=6.0,
            distribution="uniform",
            lower=3.0,
            upper=12.0,
            quantize=1.0,
        ),
        ParameterDomain(
            name="outage_duration_hours",
            unit="h",
            rationale=(
                "Uniform 6 h to 24 h (KY4) or 30 h (Net3): spans outages "
                "that recover with tank storage through the documented "
                "24 h baseline and, on KY4, the observed failure region. "
                "Not a calibrated repair-time distribution."
            ),
            values=(24.0,),
            baseline=24.0,
            distribution="uniform",
            lower=6.0,
            upper=max_duration,
            quantize=1.0,
        ),
        ParameterDomain(
            name="required_pressure_m",
            unit="m",
            rationale=(
                "Uniform 15-25 m around the 20 m default for full-demand "
                "pressure; a configuration range, not a measured "
                "distribution."
            ),
            values=(20.0,),
            baseline=20.0,
            distribution="uniform",
            lower=15.0,
            upper=25.0,
        ),
        ParameterDomain(
            name="minimum_pressure_m",
            unit="m",
            rationale=(
                "Uniform 0-5 m for the zero-delivery PDD pressure; always "
                "below the sampled required pressure."
            ),
            values=(0.0,),
            baseline=0.0,
            distribution="uniform",
            lower=0.0,
            upper=5.0,
        ),
        ParameterDomain(
            name="pressure_exponent",
            unit="-",
            rationale=(
                "Uniform 0.25-1.0 for the PDD exponent, bracketing the "
                "0.5 default without a calibrated distribution claim."
            ),
            values=(0.5,),
            baseline=0.5,
            distribution="uniform",
            lower=0.25,
            upper=1.0,
        ),
        ParameterDomain(
            name="demand_model",
            unit="-",
            rationale=(
                "Equal-weight categorical choice between PDD and DDA. The "
                "two available model structures are both plausible; the "
                "choice is not a probability estimated from data."
            ),
            values=("PDD", "DDA"),
            baseline="PDD",
            distribution="categorical",
        ),
    ]


def bounded_domains() -> list[ParameterDomain]:
    """Return the sampling domains for the fixed 12 h bounded design.

    The range is restricted so that ``repair = outage start + duration`` is
    always strictly inside the 12 h horizon (start <= 4 h, duration <= 7 h).
    This is an explicit scenario range, not a calibrated distribution, and
    it is identical for every benchmark setup so that the matched
    comparison does not give one configuration a wider scenario space.
    """
    return [
        ParameterDomain(
            name="outage_start_hours",
            unit="h",
            rationale=(
                "Uniform 1-4 h so the outage begins early enough for its "
                "effects to appear inside the 12 h bounded horizon."
            ),
            values=(2.0,),
            baseline=2.0,
            distribution="uniform",
            lower=1.0,
            upper=4.0,
            quantize=1.0,
        ),
        ParameterDomain(
            name="outage_duration_hours",
            unit="h",
            rationale=(
                "Uniform 2-7 h. With a start of at most 4 h this keeps "
                "repair at or before 11 h, strictly inside the horizon."
            ),
            values=(6.0,),
            baseline=6.0,
            distribution="uniform",
            lower=2.0,
            upper=7.0,
            quantize=1.0,
        ),
        ParameterDomain(
            name="required_pressure_m",
            unit="m",
            rationale=(
                "Uniform 15-25 m around the 20 m default for full-demand "
                "pressure; a configuration range, not a measured "
                "distribution."
            ),
            values=(20.0,),
            baseline=20.0,
            distribution="uniform",
            lower=15.0,
            upper=25.0,
        ),
        ParameterDomain(
            name="minimum_pressure_m",
            unit="m",
            rationale=(
                "Uniform 0-5 m for the zero-delivery PDD pressure; always "
                "below the sampled required pressure."
            ),
            values=(0.0,),
            baseline=0.0,
            distribution="uniform",
            lower=0.0,
            upper=5.0,
        ),
        ParameterDomain(
            name="pressure_exponent",
            unit="-",
            rationale=(
                "Uniform 0.25-1.0 for the PDD exponent, bracketing the "
                "0.5 default without a calibrated distribution claim."
            ),
            values=(0.5,),
            baseline=0.5,
            distribution="uniform",
            lower=0.25,
            upper=1.0,
        ),
        ParameterDomain(
            name="demand_model",
            unit="-",
            rationale=(
                "Equal-weight categorical choice between PDD and DDA. The "
                "two available model structures are both plausible; the "
                "choice is not a probability estimated from data."
            ),
            values=("PDD", "DDA"),
            baseline="PDD",
            distribution="categorical",
        ),
    ]


# ---------------------------------------------------------------------------
# Execution helpers
# ---------------------------------------------------------------------------


def _packages() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "pandapower": pp.__version__,
        "wntr": wntr.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "networkx": nx.__version__,
    }


def _reference_record(result: ModeResult, config: ExperimentConfig) -> dict[str, Any]:
    return {
        "status": "success",
        "config": asdict(config),
        "events_processed": result.events_processed,
        "metrics": {
            "water_mean_availability": result.water.mean_availability,
            "water_min_availability": result.water.min_availability,
            "water_resilience_score": result.water.resilience_score,
            "water_cumulative_deficit": result.water.cumulative_deficit,
            "power_mean_availability": result.power.mean_availability,
        },
    }


def _run_reference(
    setup: BenchmarkSetup, base: ExperimentConfig
) -> tuple[Optional[ModeResult], dict[str, Any]]:
    """Run the outage-free counterfactual used for relative metrics."""
    try:
        result = run_coupled_scenario(
            setup, base, line_outage=False
        )
    except ExperimentRunFailure as error:
        failure = error.failure
        return None, {
            "status": "failed",
            "category": failure.category.value,
            "failed_at_seconds": failure.failed_at_seconds,
            "last_valid_seconds": failure.last_valid_seconds,
            "observed_interval_seconds": failure.observed_interval_seconds,
            "intended_horizon_seconds": failure.intended_horizon_seconds,
            "note": (
                "outage-free reference stopped before its horizon; "
                "relative metrics are unavailable and no service value "
                "is invented for the unobserved remainder"
            ),
        }
    except Exception as error:  # noqa: BLE001 - recorded as evidence
        return None, {
            "status": "failed",
            "category": classify_run_failure(error).value,
            "failed_at_seconds": None,
            "last_valid_seconds": None,
            "observed_interval_seconds": 0.0,
            "intended_horizon_seconds": float(base.horizon_seconds),
            "note": f"{type(error).__name__}: {error}",
        }
    return result, _reference_record(result, base)


def _execute(
    setup: BenchmarkSetup,
    specs: Sequence[Any],
    reference: Optional[ModeResult],
) -> list[TrialOutcome]:
    return run_trials(setup, specs, reference=reference)


def _effects(
    outcomes: Sequence[TrialOutcome],
    baseline: TrialOutcome,
    domains: Sequence[ParameterDomain],
) -> list[dict[str, Any]]:
    """Compute absolute and normalized OAT changes against the baseline."""
    if not baseline.succeeded or baseline.metrics is None:
        return []
    domain_by_name = {domain.name: domain for domain in domains}
    effects: list[dict[str, Any]] = []
    for outcome in outcomes:
        if outcome.trial_id == baseline.trial_id or not outcome.succeeded:
            continue
        if outcome.metrics is None or len(outcome.varied) != 1:
            continue
        name, value = next(iter(outcome.varied.items()))
        domain = domain_by_name.get(name)
        if domain is None:
            continue
        deltas: dict[str, Optional[float]] = {}
        normalized: dict[str, Optional[float]] = {}
        base_value = domain.baseline
        parameter_change = (
            float(value) - float(base_value)
            if _is_number(value) and _is_number(base_value)
            else None
        )
        for metric in COMPARED_METRICS:
            trial_metric = outcome.metrics.get(metric)
            base_metric = baseline.metrics.get(metric)
            if trial_metric is None or base_metric is None:
                continue
            delta = float(trial_metric) - float(base_metric)
            deltas[metric] = delta
            if (
                parameter_change not in (None, 0.0)
                and float(base_metric) != 0.0
                and float(base_value) != 0.0
            ):
                normalized[metric] = (
                    (delta / float(base_metric))
                    / (parameter_change / float(base_value))
                )
        effects.append(
            {
                "trial_id": outcome.trial_id,
                "parameter": name,
                "value": value,
                "baseline_value": base_value,
                "status": outcome.status,
                "deltas": deltas,
                "normalized_deltas": normalized,
            }
        )
    return effects


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _failure_times(outcomes: Sequence[TrialOutcome]) -> dict[str, Any]:
    failed = [
        outcome for outcome in outcomes if outcome.status == "failed"
    ]
    times = [
        outcome.failed_at_seconds
        for outcome in failed
        if outcome.failed_at_seconds is not None
    ]
    return {
        "failed_trials": len(failed),
        "earliest_failure_seconds": min(times) if times else None,
        "latest_failure_seconds": max(times) if times else None,
        "failed_at_hours": sorted(
            {
                round(float(value) / 3600.0, 6) for value in times
            }
        ),
    }


def _write(path: str, payload: dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    print(f"wrote {path}", flush=True)


def _header(
    design: str, setup_id: str, base: ExperimentConfig, master_seed: int
) -> dict[str, Any]:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "phase": "research-validation-phase-3",
        "experiment_id": (
            f"phase3-{design}-{setup_id}-{base.horizon_hours:g}h"
        ),
        "design": design,
        "setup_id": setup_id,
        "master_seed": master_seed,
        "base_config": asdict(base),
        "packages": _packages(),
    }


# ---------------------------------------------------------------------------
# Designs
# ---------------------------------------------------------------------------


def run_oat(setup_id: str, out: str, master_seed: int) -> dict[str, Any]:
    setup = get_benchmark_setup(setup_id)
    base = ExperimentConfig()
    domains = oat_domains(setup_id)
    reference, reference_record = _run_reference(setup, base)

    baseline = run_trial(
        setup,
        baseline_trial(setup_id, base),
        reference=reference,
    )
    specs, infeasible = oat_trials(setup_id, base, domains)
    outcomes = [baseline]
    outcomes.extend(spec.to_outcome(base) for spec in infeasible)
    outcomes.extend(_execute(setup, specs, reference))
    ensure_unique_experiment_ids(outcomes)

    payload = _header("oat", setup_id, base, master_seed)
    payload.update(
        {
            "parameter_domains": [
                {
                    **asdict(domain),
                    "values": list(domain.values),
                }
                for domain in domains
            ],
            "reference": reference_record,
            "baseline_trial": baseline.to_dict(),
            "outcomes": [outcome.to_dict() for outcome in outcomes],
            "summary": summarise(outcomes).to_dict(),
            "effects": _effects(outcomes, baseline, domains),
            "failure_times": _failure_times(outcomes),
        }
    )
    _write(out, payload)
    return payload


def run_mc(
    setup_id: str, out: str, n_trials: int, master_seed: int
) -> dict[str, Any]:
    setup = get_benchmark_setup(setup_id)
    base = ExperimentConfig()
    domains = mc_domains(setup_id)
    reference, reference_record = _run_reference(setup, base)

    specs = sample_specs(
        setup_id,
        base,
        domains,
        n_trials=n_trials,
        master_seed=master_seed,
        design="mc",
    )
    outcomes = _execute(setup, specs, reference)
    ensure_unique_experiment_ids(outcomes)

    payload = _header("mc", setup_id, base, master_seed)
    payload.update(
        {
            "n_requested": n_trials,
            "parameter_domains": [
                {
                    **asdict(domain),
                    "values": list(domain.values),
                }
                for domain in domains
            ],
            "reference": reference_record,
            "outcomes": [outcome.to_dict() for outcome in outcomes],
            "summary": summarise(outcomes).to_dict(),
            "failure_times": _failure_times(outcomes),
        }
    )
    _write(out, payload)
    return payload


def run_bounded(
    setup_id: str, out: str, n_trials: int, master_seed: int
) -> dict[str, Any]:
    """Run the fixed 12 h bounded repeated-trial design.

    This design exists because no 48 h KY4 trial completes: every guarded
    full-horizon KY4 run ends in solver non-convergence. A shorter horizon
    is fixed a priori for every setup so that the matched comparison is
    not conditioned on where a particular run failed.
    """
    setup = get_benchmark_setup(setup_id)
    base = ExperimentConfig(
        horizon_seconds=int(BOUNDED_HORIZON_HOURS * 3600),
        macro_step_seconds=3600,
        outage_time_seconds=2 * 3600,
        repair_time_seconds=8 * 3600,
    )
    domains = bounded_domains()
    reference, reference_record = _run_reference(setup, base)

    specs = sample_specs(
        setup_id,
        base,
        domains,
        n_trials=n_trials,
        master_seed=master_seed,
        design="bounded",
    )
    outcomes = _execute(setup, specs, reference)
    ensure_unique_experiment_ids(outcomes)

    payload = _header("bounded", setup_id, base, master_seed)
    payload.update(
        {
            "n_requested": n_trials,
            "bounded_horizon_hours": BOUNDED_HORIZON_HOURS,
            "parameter_domains": [
                {
                    **asdict(domain),
                    "values": list(domain.values),
                }
                for domain in domains
            ],
            "reference": reference_record,
            "outcomes": [outcome.to_dict() for outcome in outcomes],
            "summary": summarise(outcomes).to_dict(),
            "failure_times": _failure_times(outcomes),
        }
    )
    _write(out, payload)
    return payload


def run_cross(left_path: str, right_path: str, out: str) -> dict[str, Any]:
    """Compare two repeated-trial artifacts that share a master seed."""
    with open(left_path, encoding="utf-8") as handle:
        left = json.load(handle)
    with open(right_path, encoding="utf-8") as handle:
        right = json.load(handle)

    repeated_designs = ("mc", "bounded")
    for artifact in (left, right):
        if artifact.get("design") not in repeated_designs:
            raise ValueError(
                "cross comparison requires two mc or bounded artifacts"
            )
    if left.get("design") != right.get("design"):
        raise ValueError("cross comparison requires matching designs")
    if left.get("master_seed") != right.get("master_seed"):
        raise ValueError("artifacts do not share a master seed")

    left_by_id = {item["trial_id"]: item for item in left["outcomes"]}
    right_by_id = {item["trial_id"]: item for item in right["outcomes"]}
    shared = sorted(set(left_by_id) & set(right_by_id))
    if not shared:
        raise ValueError("artifacts share no trial IDs")

    counts = {
        "matched_trials": len(shared),
        "both_successful": 0,
        "left_success_right_failed": 0,
        "left_failed_right_success": 0,
        "both_failed": 0,
        "status_mismatch": 0,
        "missing_left": len(set(right_by_id) - set(left_by_id)),
        "missing_right": len(set(left_by_id) - set(right_by_id)),
    }
    deltas_by_metric: dict[str, list[float]] = {
        metric: [] for metric in COMPARED_METRICS
    }
    pairs: list[dict[str, Any]] = []
    for trial_id in shared:
        left_item = left_by_id[trial_id]
        right_item = right_by_id[trial_id]
        left_status = left_item["status"]
        right_status = right_item["status"]
        if left_status == right_status == "success":
            counts["both_successful"] += 1
            deltas: dict[str, Optional[float]] = {}
            for metric in COMPARED_METRICS:
                left_metric = (left_item["metrics"] or {}).get(metric)
                right_metric = (right_item["metrics"] or {}).get(metric)
                if left_metric is None or right_metric is None:
                    deltas[metric] = None
                    continue
                delta = float(right_metric) - float(left_metric)
                deltas[metric] = delta
                deltas_by_metric[metric].append(delta)
            pairs.append(
                {
                    "trial_id": trial_id,
                    "varied": left_item["varied"],
                    "status": "both_successful",
                    "right_minus_left": deltas,
                }
            )
        elif left_status == "success" and right_status == "failed":
            counts["left_success_right_failed"] += 1
            pairs.append(
                {
                    "trial_id": trial_id,
                    "varied": left_item["varied"],
                    "status": "left_success_right_failed",
                    "right_failure": {
                        "category": right_item["category"],
                        "failed_at_seconds": right_item["failed_at_seconds"],
                    },
                }
            )
        elif left_status == "failed" and right_status == "success":
            counts["left_failed_right_success"] += 1
            pairs.append(
                {
                    "trial_id": trial_id,
                    "varied": left_item["varied"],
                    "status": "left_failed_right_success",
                    "left_failure": {
                        "category": left_item["category"],
                        "failed_at_seconds": left_item["failed_at_seconds"],
                    },
                }
            )
        elif left_status == right_status == "failed":
            counts["both_failed"] += 1
            pairs.append(
                {
                    "trial_id": trial_id,
                    "varied": left_item["varied"],
                    "status": "both_failed",
                    "left_failure": {
                        "category": left_item["category"],
                        "failed_at_seconds": left_item["failed_at_seconds"],
                    },
                    "right_failure": {
                        "category": right_item["category"],
                        "failed_at_seconds": right_item["failed_at_seconds"],
                    },
                }
            )
        else:
            counts["status_mismatch"] += 1
            pairs.append(
                {
                    "trial_id": trial_id,
                    "varied": left_item["varied"],
                    "status": "status_mismatch",
                    "left_status": left_status,
                    "right_status": right_status,
                }
            )

    paired_stats = {}
    for metric, values in deltas_by_metric.items():
        stats_result = describe(values)
        if stats_result is not None:
            paired_stats[metric] = stats_result.to_dict()

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "phase": "research-validation-phase-3",
        "experiment_id": (
            f"phase3-cross-{left['setup_id']}-{right['setup_id']}"
        ),
        "design": "cross",
        "left": {
            "path": left_path,
            "setup_id": left["setup_id"],
            "reference": left.get("reference"),
            "summary": left.get("summary"),
        },
        "right": {
            "path": right_path,
            "setup_id": right["setup_id"],
            "reference": right.get("reference"),
            "summary": right.get("summary"),
        },
        "master_seed": left["master_seed"],
        "counts": counts,
        "paired_deltas_right_minus_left": paired_stats,
        "pairs": pairs,
        "note": (
            "Only trials successful on both configurations enter the "
            "paired delta statistics. Failure counts are reported "
            "separately because conditioning the comparison on paired "
            "success would otherwise hide the failure regions."
        ),
        "packages": _packages(),
    }
    _write(out, payload)
    return payload


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--design", required=True, choices=("oat", "mc", "bounded", "cross")
    )
    parser.add_argument("--setup-id", default="ieee30-net3")
    parser.add_argument("--out", required=True)
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS)
    parser.add_argument("--master-seed", type=int, default=DEFAULT_MASTER_SEED)
    parser.add_argument("--left", help="Left artifact for cross comparison")
    parser.add_argument("--right", help="Right artifact for cross comparison")
    args = parser.parse_args(argv)

    if args.design == "oat":
        run_oat(args.setup_id, args.out, args.master_seed)
    elif args.design == "mc":
        run_mc(args.setup_id, args.out, args.trials, args.master_seed)
    elif args.design == "bounded":
        run_bounded(args.setup_id, args.out, args.trials, args.master_seed)
    else:
        if not args.left or not args.right:
            parser.error("--design cross requires --left and --right")
        run_cross(args.left, args.right, args.out)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
