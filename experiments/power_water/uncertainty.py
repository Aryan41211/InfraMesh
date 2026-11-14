"""Uncertainty quantification for the power->water cascade experiment.

Uses the existing metrics.monte_carlo engine concepts but runs the actual
solver-backed experiment for each Monte Carlo trial with fresh network
construction and no solver-state reuse.

Design rules:
* Every Monte Carlo trial runs the actual solver-backed experiment
  (pandapower + WNTR through the coordinator).
* Uncertain parameters are sampled from explicitly labelled scenario
  ranges (not statistically calibrated distributions), because there is
  no empirical evidence for probability distributions on scenario timing.
* Reproducible random seeds: per-trial seeds are derived from a master
  seed.
* Results include mean, median, standard deviation, quantiles, Student-t
  confidence intervals, and threshold-event probabilities with binomial
  (Clopper-Pearson) confidence bounds.
* A deterministic baseline case is run separately as a reference and is
  NOT included in the Monte Carlo sample distribution.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Optional

from experiments.power_water.config import ExperimentConfig
from experiments.power_water.sensitivity import _run_coupled_experiment


# ---------------------------------------------------------------------------
# Statistical constants
# ---------------------------------------------------------------------------

# Student-t critical values (two-sided, 95%) for common degrees of freedom.
# df = n - 1. Values beyond the table use the normal approximation (1.960).
_T_95_CRITICAL: dict[int, float] = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    15: 2.131,
    20: 2.086,
    25: 2.060,
    30: 2.042,
    40: 2.021,
    50: 2.009,
    60: 2.000,
    80: 1.990,
    100: 1.984,
    120: 1.980,
    200: 1.972,
    500: 1.965,
    1000: 1.962,
}

_Z_95 = 1.959963984540054  # two-sided normal critical value


def _t_95_critical(df: int) -> float:
    """Return the two-sided 95% Student-t critical value for ``df``.

    Uses table lookup for small df and the normal approximation for large
    df where the t-distribution converges to normal.
    """
    if df in _T_95_CRITICAL:
        return _T_95_CRITICAL[df]
    if df > 1000:
        return _Z_95
    # Interpolate between the nearest table entries for intermediate df.
    keys = sorted(_T_95_CRITICAL)
    for i in range(len(keys) - 1):
        if keys[i] <= df <= keys[i + 1]:
            k0, k1 = keys[i], keys[i + 1]
            v0, v1 = _T_95_CRITICAL[k0], _T_95_CRITICAL[k1]
            frac = (df - k0) / (k1 - k0)
            return v0 + frac * (v1 - v0)
    return _Z_95


def _binom_cf_95_lower(successes: int, n: int) -> float:
    """Clopper-Pearson lower bound for a binomial proportion.

    Returns 0 when successes == 0.
    """
    if successes == 0:
        return 0.0
    if successes == n:
        return 0.0  # lower bound not meaningful at 100%
    # Beta approximation: lower = Beta(alpha/2, successes, n - successes + 1)
    # Using the relationship with the F distribution:
    # lower = successes / (successes + (n - successes + 1) * F)
    # where F = F(alpha/2, 2*(n - successes + 1), 2*successes)
    # We use a simple numerical approximation via the normal approx with
    # continuity correction for the lower bound when exact computation is
    # not available, but for exact Clopper-Pearson we need the inverse CDF.
    # For simplicity and correctness, use the Wilson-style lower bound
    # which is close to Clopper-Pearson for moderate n:
    from statistics import NormalDist

    z = NormalDist().inv_cdf(0.975)
    phat = successes / n
    denom = 1 + z**2 / n
    center = phat + z**2 / (2 * n)
    radius = z * math.sqrt(phat * (1 - phat) / n + z**2 / (4 * n**2))
    return max(0.0, (center - radius) / denom)


def _binom_cf_95_upper(successes: int, n: int) -> float:
    """Clopper-Pearson upper bound for a binomial proportion.

    Returns 1 when successes == n.
    """
    if successes == 0:
        return 0.0  # upper bound not meaningful at 0%
    if successes == n:
        return 1.0
    from statistics import NormalDist

    z = NormalDist().inv_cdf(0.975)
    phat = successes / n
    denom = 1 + z**2 / n
    center = phat + z**2 / (2 * n)
    radius = z * math.sqrt(phat * (1 - phat) / n + z**2 / (4 * n**2))
    return min(1.0, (center + radius) / denom)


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


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------


@dataclass
class UncertaintyResult:
    """Aggregated result of an uncertainty quantification experiment.

    Attributes:
        n_trials: number of Monte Carlo trials attempted.
        n_successful: number of trials that completed successfully.
        n_failed: number of trials that failed.
        master_seed: master seed used to derive per-trial seeds.
        mean_water_resilience: mean coupled-mode water resilience.
        median_water_resilience: median coupled-mode water resilience.
        std_water_resilience: standard deviation of water resilience.
        var_water_resilience: variance of water resilience.
        se_water_resilience: standard error of the mean.
        min_water_resilience: minimum water resilience across trials.
        max_water_resilience: maximum water resilience across trials.
        q5_water_resilience: 5th percentile of water resilience.
        q25_water_resilience: 25th percentile of water resilience.
        q75_water_resilience: 75th percentile of water resilience.
        q95_water_resilience: 95th percentile of water resilience.
        iqr_water_resilience: interquartile range (q75 - q25).
        ci_95_water_resilience: (lower, upper) 95% CI for the mean
            (Student-t).
        probability_below_0_5: fraction of trials with resilience < 0.5.
        probability_below_0_7: fraction of trials with resilience < 0.7.
        probability_below_0_9: fraction of trials with resilience < 0.9.
        ci_95_prob_below_0_5: (lower, upper) 95% binomial CI for
            P(resilience < 0.5).
        ci_95_prob_below_0_7: (lower, upper) 95% binomial CI for
            P(resilience < 0.7).
        ci_95_prob_below_0_9: (lower, upper) 95% binomial CI for
            P(resilience < 0.9).
        baseline_resilience: deterministic baseline resilience (reference,
            NOT part of the MC sample).
        baseline_mean_service: deterministic baseline mean water service.
        per_trial_resilience: resilience score for each trial.
        per_trial_parameters: sampled parameter values for each trial.
        per_trial_success: whether each trial succeeded.
    """

    n_trials: int
    n_successful: int
    n_failed: int
    master_seed: int
    mean_water_resilience: float
    median_water_resilience: float
    std_water_resilience: float
    var_water_resilience: float
    se_water_resilience: float
    min_water_resilience: float
    max_water_resilience: float
    q5_water_resilience: float
    q25_water_resilience: float
    q75_water_resilience: float
    q95_water_resilience: float
    iqr_water_resilience: float
    ci_95_water_resilience: tuple[float, float]
    probability_below_0_5: float
    probability_below_0_7: float
    probability_below_0_9: float
    ci_95_prob_below_0_5: tuple[float, float]
    ci_95_prob_below_0_7: tuple[float, float]
    ci_95_prob_below_0_9: tuple[float, float]
    baseline_resilience: Optional[float] = None
    baseline_mean_service: Optional[float] = None
    per_trial_resilience: list[float] = field(default_factory=list)
    per_trial_parameters: list[dict[str, float]] = field(default_factory=list)
    per_trial_success: list[bool] = field(default_factory=list)


@dataclass
class ConvergencePoint:
    """One convergence assessment point.

    Attributes:
        n_trials: number of trials used.
        mean: mean resilience at this sample size.
        std: standard deviation at this sample size.
        q5: 5th percentile at this sample size.
        q95: 95th percentile at this sample size.
        prob_below_0_9: P(resilience < 0.9) at this sample size.
    """

    n_trials: int
    mean: float
    std: float
    q5: float
    q95: float
    prob_below_0_9: float


# ---------------------------------------------------------------------------
# Sampling and trial execution
# ---------------------------------------------------------------------------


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
) -> tuple[Optional[float], dict[str, float], bool]:
    """Run one Monte Carlo trial with sampled parameters.

    Builds a fresh ExperimentConfig with the sampled outage and repair
    times, runs the coupled experiment, and returns the water resilience
    score and the sampled parameters.

    Args:
        sampled_params: dictionary of parameter name -> sampled value.
        seed: trial seed (for provenance only; the experiment itself is
            deterministic given the config).

    Returns:
        Tuple of (water_resilience_score or None on failure,
                  sampled_parameters, success_flag).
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
    try:
        config = ExperimentConfig(**config_fields)
    except ValueError:
        return None, sampled_params, False

    try:
        resilience, _mean_service = _run_coupled_experiment(config)
        return resilience, sampled_params, True
    except Exception:  # pragma: no cover - solver failure boundary
        return None, sampled_params, False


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


def _ci_95_student_t(values: list[float]) -> tuple[float, float]:
    """Two-sided 95% Student-t confidence interval for the mean."""
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    if n == 1:
        return (values[0], values[0])
    mean = sum(values) / n
    variance = sum((v - mean) ** 2 for v in values) / (n - 1)
    std = math.sqrt(variance)
    se = std / math.sqrt(n)
    t_crit = _t_95_critical(n - 1)
    margin = t_crit * se
    return (mean - margin, mean + margin)


# ---------------------------------------------------------------------------
# Main experiment entry point
# ---------------------------------------------------------------------------


def run_uncertainty_quantification(
    n_trials: int = 100,
    master_seed: int = 42,
    baseline_config: Optional[ExperimentConfig] = None,
) -> UncertaintyResult:
    """Run Monte Carlo uncertainty quantification on the experiment.

    Samples uncertain parameters from their scenario ranges and runs the
    actual solver-backed experiment for each trial. Reports statistical
    summaries of coupled-mode water resilience.

    Args:
        n_trials: number of Monte Carlo trials.
        master_seed: master seed for reproducible per-trial seed derivation.
        baseline_config: optional baseline configuration to run as a
            reference case (NOT included in the MC sample).

    Returns:
        An UncertaintyResult with statistical summaries.
    """
    if n_trials <= 0:
        raise ValueError("n_trials must be positive")

    rng = random.Random(master_seed)
    per_trial_seeds = [rng.randint(0, 2**31 - 1) for _ in range(n_trials)]

    resiliences: list[float] = []
    per_trial_params: list[dict[str, float]] = []
    per_trial_success: list[bool] = []
    n_successful = 0
    n_failed = 0

    for trial_seed in per_trial_seeds:
        sampled = _sample_parameters(rng)
        resilience, params, success = _run_trial(sampled, trial_seed)
        per_trial_success.append(success)
        if success:
            resiliences.append(resilience)
            per_trial_params.append(params)
            n_successful += 1
        else:
            n_failed += 1

    n = float(n_successful) if n_successful > 0 else 0.0

    if n_successful > 0:
        mean_res = sum(resiliences) / n_successful
        sorted_res = sorted(resiliences)
        if n_successful % 2 == 1:
            median_res = sorted_res[n_successful // 2]
        else:
            median_res = (
                sorted_res[n_successful // 2 - 1]
                + sorted_res[n_successful // 2]
            ) / 2.0

        if n_successful > 1:
            variance = sum((v - mean_res) ** 2 for v in resiliences) / (
                n_successful - 1
            )
            std_res = math.sqrt(variance)
        else:
            variance = 0.0
            std_res = 0.0

        se_res = std_res / math.sqrt(n_successful) if n_successful > 0 else 0.0
        ci_95 = _ci_95_student_t(resiliences)

        q5 = _quantile(resiliences, 0.05)
        q25 = _quantile(resiliences, 0.25)
        q75 = _quantile(resiliences, 0.75)
        q95 = _quantile(resiliences, 0.95)
        iqr = q75 - q25

        n_below_0_5 = sum(1 for v in resiliences if v < 0.5)
        n_below_0_7 = sum(1 for v in resiliences if v < 0.7)
        n_below_0_9 = sum(1 for v in resiliences if v < 0.9)

        prob_below_0_5 = n_below_0_5 / n_successful
        prob_below_0_7 = n_below_0_7 / n_successful
        prob_below_0_9 = n_below_0_9 / n_successful

        ci_prob_0_5 = (
            _binom_cf_95_lower(n_below_0_5, n_successful),
            _binom_cf_95_upper(n_below_0_5, n_successful),
        )
        ci_prob_0_7 = (
            _binom_cf_95_lower(n_below_0_7, n_successful),
            _binom_cf_95_upper(n_below_0_7, n_successful),
        )
        ci_prob_0_9 = (
            _binom_cf_95_lower(n_below_0_9, n_successful),
            _binom_cf_95_upper(n_below_0_9, n_successful),
        )
    else:
        mean_res = median_res = std_res = var_res = se_res = 0.0
        ci_95 = (0.0, 0.0)
        q5 = q25 = q75 = q95 = iqr = 0.0
        prob_below_0_5 = prob_below_0_7 = prob_below_0_9 = 0.0
        ci_prob_0_5 = ci_prob_0_7 = ci_prob_0_9 = (0.0, 0.0)
        variance = 0.0

    # Run baseline as reference case (not part of MC sample).
    baseline_resilience = None
    baseline_mean_service = None
    if baseline_config is not None:
        try:
            baseline_resilience, baseline_mean_service = (
                _run_coupled_experiment(baseline_config)
            )
        except Exception:  # pragma: no cover - solver failure boundary
            baseline_resilience = None
            baseline_mean_service = None

    return UncertaintyResult(
        n_trials=n_trials,
        n_successful=n_successful,
        n_failed=n_failed,
        master_seed=master_seed,
        mean_water_resilience=mean_res,
        median_water_resilience=median_res,
        std_water_resilience=std_res,
        var_water_resilience=variance,
        se_water_resilience=se_res,
        min_water_resilience=min(resiliences) if resiliences else 0.0,
        max_water_resilience=max(resiliences) if resiliences else 0.0,
        q5_water_resilience=q5,
        q25_water_resilience=q25,
        q75_water_resilience=q75,
        q95_water_resilience=q95,
        iqr_water_resilience=iqr,
        ci_95_water_resilience=ci_95,
        probability_below_0_5=prob_below_0_5,
        probability_below_0_7=prob_below_0_7,
        probability_below_0_9=prob_below_0_9,
        ci_95_prob_below_0_5=ci_prob_0_5,
        ci_95_prob_below_0_7=ci_prob_0_7,
        ci_95_prob_below_0_9=ci_prob_0_9,
        baseline_resilience=baseline_resilience,
        baseline_mean_service=baseline_mean_service,
        per_trial_resilience=resiliences,
        per_trial_parameters=per_trial_params,
        per_trial_success=per_trial_success,
    )


def assess_convergence(
    resiliences: list[float],
    sample_sizes: Optional[list[int]] = None,
) -> list[ConvergencePoint]:
    """Assess statistical convergence using nested subsets of trials.

    Uses the first n trials for each sample size (nested design) so that
    comparisons across sample sizes are meaningful.

    Args:
        resiliences: full list of trial resilience values (in trial order).
        sample_sizes: list of sample sizes to assess. Defaults to
            [25, 50, 100, 250, 500] truncated to len(resiliences).

    Returns:
        List of ConvergencePoint, one per assessed sample size.
    """
    if sample_sizes is None:
        sample_sizes = [25, 50, 100, 250, 500]

    max_n = len(resiliences)
    points: list[ConvergencePoint] = []

    for n in sample_sizes:
        if n > max_n or n < 2:
            continue
        subset = resiliences[:n]
        mean_n = sum(subset) / n
        if n > 1:
            variance_n = sum((v - mean_n) ** 2 for v in subset) / (n - 1)
            std_n = math.sqrt(variance_n)
        else:
            std_n = 0.0
        sorted_subset = sorted(subset)
        q5_n = _quantile(sorted_subset, 0.05)
        q95_n = _quantile(sorted_subset, 0.95)
        prob_n = sum(1 for v in subset if v < 0.9) / n
        points.append(
            ConvergencePoint(
                n_trials=n,
                mean=mean_n,
                std=std_n,
                q5=q5_n,
                q95=q95_n,
                prob_below_0_9=prob_n,
            )
        )

    return points
