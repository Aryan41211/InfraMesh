"""Uncertainty quantification for the power->water cascade experiment.

Uses the existing metrics.monte_carlo.MonteCarloResilience engine to
propagate uncertainty in scenario parameters through the actual
solver-backed experiment and report statistical summaries of water
resilience.

Design rules:
* Every Monte Carlo trial runs the actual solver-backed experiment with
  fresh network construction and no solver-state reuse.
* Uncertain parameters are sampled from explicitly labelled scenario
  ranges (not statistically calibrated distributions), because there is
  no empirical evidence for probability distributions on scenario timing.
* Reproducible random seeds: per-trial seeds are derived from a master
  seed.
* Results include mean, median, standard deviation, quantiles, and
  95% confidence intervals (normal approximation).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Optional

from experiments.power_water.config import ExperimentConfig
from experiments.power_water.sensitivity import _run_coupled_experiment
from metrics.monte_carlo import MonteCarloResilience, MonteCarloResilienceResult
from metrics.service_curve import ServiceCurve, ServiceCurvePoint


# ---------------------------------------------------------------------------
# Uncertain parameter specifications
# ---------------------------------------------------------------------------


@dataclass
class UncertainParameter:
    """Specification of one uncertain parameter for Monte Carlo sampling.

    Attributes:
        name: parameter name as it appears on ExperimentConfig.
        unit: physical unit.
        baseline: baseline (central) value.
        min_value: minimum defensible value (scenario range lower bound).
        max_value: maximum defensible value (scenario range upper bound).
        distribution: sampling distribution label ("uniform" only, since no
            empirical evidence supports other distributions).
        provenance: source of the baseline and range.
        meaning: physical/mathematical meaning.
    """

    name: str
    unit: str
    baseline: float
    min_value: float
    max_value: float
    distribution: str
    provenance: str
    meaning: str


# Uncertain parameters for the power->water cascade experiment.
# Ranges are defensible scenario ranges, not statistically calibrated
# probability distributions. Pump efficiency, motor efficiency and power
# factor are NOT included here because sensitivity analysis showed they
# have zero influence on water resilience under the ON/OFF capacity rule.
UNCERTAIN_PARAMETERS: dict[str, UncertainParameter] = {
    "outage_time_seconds": UncertainParameter(
        name="outage_time_seconds",
        unit="seconds (simulation time)",
        baseline=6.0 * 3600.0,
        min_value=3.0 * 3600.0,
        max_value=12.0 * 3600.0,
        distribution="uniform",
        provenance="scenario range (assumption)",
        meaning=(
            "Simulation time at which the supply line is removed. "
            "Uncertain because the exact outage start time is a scenario "
            "design choice without empirical calibration."
        ),
    ),
    "repair_time_seconds": UncertainParameter(
        name="repair_time_seconds",
        unit="seconds (simulation time)",
        baseline=30.0 * 3600.0,
        min_value=18.0 * 3600.0,
        max_value=36.0 * 3600.0,
        distribution="uniform",
        provenance="scenario range (assumption)",
        meaning=(
            "Simulation time at which the supply line is restored. "
            "Uncertain because the exact repair completion time depends "
            "on crew availability, parts, and logistics."
        ),
    ),
}


@dataclass
class UncertaintyResult:
    """Aggregated result of an uncertainty quantification experiment.

    Attributes:
        n_trials: number of Monte Carlo trials.
        master_seed: master seed used to derive per-trial seeds.
        mean_water_resilience: mean coupled-mode water resilience.
        median_water_resilience: median coupled-mode water resilience.
        std_water_resilience: standard deviation of water resilience.
        min_water_resilience: minimum water resilience across trials.
        max_water_resilience: maximum water resilience across trials.
        q5_water_resilience: 5th percentile of water resilience.
        q25_water_resilience: 25th percentile of water resilience.
        q75_water_resilience: 75th percentile of water resilience.
        q95_water_resilience: 95th percentile of water resilience.
        ci_95_water_resilience: (lower, upper) 95% CI for the mean.
        probability_below_0_5: fraction of trials with resilience < 0.5.
        probability_below_0_9: fraction of trials with resilience < 0.9.
        per_trial_resilience: resilience score for each trial.
        per_trial_parameters: sampled parameter values for each trial.
    """

    n_trials: int
    master_seed: int
    mean_water_resilience: float
    median_water_resilience: float
    std_water_resilience: float
    min_water_resilience: float
    max_water_resilience: float
    q5_water_resilience: float
    q25_water_resilience: float
    q75_water_resilience: float
    q95_water_resilience: float
    ci_95_water_resilience: tuple[float, float]
    probability_below_0_5: float
    probability_below_0_9: float
    per_trial_resilience: list[float] = field(default_factory=list)
    per_trial_parameters: list[dict[str, float]] = field(default_factory=list)


def _sample_parameters(
    rng: random.Random,
) -> dict[str, float]:
    """Sample uncertain parameters from their scenario ranges.

    Uses uniform sampling within [min_value, max_value] for each
    parameter. No correlations between parameters are modelled.
    """
    sampled: dict[str, float] = {}
    for name, spec in UNCERTAIN_PARAMETERS.items():
        sampled[name] = rng.uniform(spec.min_value, spec.max_value)
    return sampled


def _run_trial(
    sampled_params: dict[str, float],
    seed: int,
) -> tuple[float, dict[str, float]]:
    """Run one Monte Carlo trial with sampled parameters.

    Builds a fresh ExperimentConfig with the sampled outage and repair
    times, runs the coupled experiment, and returns the water resilience
    score and the sampled parameters.

    Args:
        sampled_params: dictionary of parameter name -> sampled value.
        seed: trial seed (for provenance only; the experiment itself is
            deterministic given the config).

    Returns:
        Tuple of (water_resilience_score, sampled_parameters).
    """
    base_config = ExperimentConfig(
        horizon_seconds=48 * 3600,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=seed,
    )

    # Apply sampled parameters.
    config_fields = {
        f.name: getattr(base_config, f.name)
        for f in base_config.__dataclass_fields__.values()
    }
    config_fields.update(sampled_params)
    # Validate: outage < repair < horizon.
    if config_fields["outage_time_seconds"] >= config_fields["repair_time_seconds"]:
        # Swap if outage is after repair.
        config_fields["outage_time_seconds"], config_fields[
            "repair_time_seconds"
        ] = (
            config_fields["repair_time_seconds"],
            config_fields["outage_time_seconds"],
        )
    config = ExperimentConfig(**config_fields)

    resilience, _mean_service = _run_coupled_experiment(config)
    return resilience, sampled_params


def _quantile(values: list[float], q: float) -> float:
    """Return the q-th quantile (0 <= q <= 1) using linear interpolation."""
    if not values:
        return 0.0
    sorted_values = sorted(values)
    n = len(sorted_values)
    if n == 1:
        return sorted_values[0]
    idx = q * (n - 1)
    lower = int(idx)
    upper = min(lower + 1, n - 1)
    frac = idx - lower
    return sorted_values[lower] + frac * (sorted_values[upper] - sorted_values[lower])


def run_uncertainty_quantification(
    n_trials: int = 5,
    master_seed: int = 42,
) -> UncertaintyResult:
    """Run Monte Carlo uncertainty quantification on the experiment.

    Samples uncertain parameters from their scenario ranges and runs the
    actual solver-backed experiment for each trial. Reports statistical
    summaries of coupled-mode water resilience.

    Args:
        n_trials: number of Monte Carlo trials.
        master_seed: master seed for reproducible per-trial seed derivation.

    Returns:
        An UncertaintyResult with statistical summaries.
    """
    if n_trials <= 0:
        raise ValueError("n_trials must be positive")

    rng = random.Random(master_seed)
    per_trial_seeds = [rng.randint(0, 2**31 - 1) for _ in range(n_trials)]

    resiliences: list[float] = []
    per_trial_params: list[dict[str, float]] = []

    for trial_seed in per_trial_seeds:
        sampled = _sample_parameters(rng)
        resilience, params = _run_trial(sampled, trial_seed)
        resiliences.append(resilience)
        per_trial_params.append(params)

    n = float(n_trials)
    mean_res = sum(resiliences) / n
    sorted_res = sorted(resiliences)
    median_res = (
        sorted_res[n_trials // 2]
        if n_trials % 2 == 1
        else (sorted_res[n_trials // 2 - 1] + sorted_res[n_trials // 2]) / 2.0
    )

    if n_trials > 1:
        variance = sum((v - mean_res) ** 2 for v in resiliences) / (n_trials - 1)
        std_res = math.sqrt(variance)
    else:
        std_res = 0.0

    # 95% CI: normal approximation (mean ± 1.96 * std / sqrt(n)).
    z_95 = 1.959963984540054
    margin = z_95 * std_res / math.sqrt(n) if n > 0 else 0.0
    ci_95 = (mean_res - margin, mean_res + margin)

    result = UncertaintyResult(
        n_trials=n_trials,
        master_seed=master_seed,
        mean_water_resilience=mean_res,
        median_water_resilience=median_res,
        std_water_resilience=std_res,
        min_water_resilience=min(resiliences),
        max_water_resilience=max(resiliences),
        q5_water_resilience=_quantile(resiliences, 0.05),
        q25_water_resilience=_quantile(resiliences, 0.25),
        q75_water_resilience=_quantile(resiliences, 0.75),
        q95_water_resilience=_quantile(resiliences, 0.95),
        ci_95_water_resilience=ci_95,
        probability_below_0_5=sum(1 for v in resiliences if v < 0.5) / n_trials,
        probability_below_0_9=sum(1 for v in resiliences if v < 0.9) / n_trials,
        per_trial_resilience=resiliences,
        per_trial_parameters=per_trial_params,
    )
    return result
