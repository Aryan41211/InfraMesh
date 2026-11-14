"""Monte Carlo resilience analytics with confidence intervals.

Repeats a resilience computation over many stochastic trials and reports
the mean, standard deviation and a normal-approximation confidence
interval for each metric. Every trial uses a derived seed from a master
seed so the whole experiment is reproducible.

All metrics are dimensionless fractions or service-seconds as defined by
:class:`metrics.resilience.ResilienceResult`; confidence intervals are
two-sided 95% normal-approximation intervals
(``mean ± 1.96 * std / sqrt(n)``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from .resilience import ResilienceMetrics, ResilienceResult

# 95% two-sided normal-approximation critical value.
Z_95 = 1.959963984540054


@dataclass
class MonteCarloResilienceResult:
    """Aggregated result of a Monte Carlo resilience experiment.

    Attributes:
        n_trials: number of trials run.
        seed: master seed used to derive per-trial seeds.
        mean_resilience_score / std_resilience_score: mean and standard
            deviation of the resilience score across trials.
        mean_total_service_loss / std_total_service_loss: mean and
            standard deviation of total service loss (service-seconds).
        mean_resilience_integral / std_resilience_integral: mean and
            standard deviation of the resilience integral (service-seconds).
        ci_95_resilience_score: (lower, upper) 95% CI for the score.
        ci_95_total_service_loss: (lower, upper) 95% CI for total loss.
        ci_95_resilience_integral: (lower, upper) 95% CI for the integral.
        per_trial_scores: resilience score for each trial.
        per_trial_losses: total service loss for each trial.
        per_trial_integrals: resilience integral for each trial.
    """

    n_trials: int
    seed: int
    mean_resilience_score: float
    std_resilience_score: float
    mean_total_service_loss: float
    std_total_service_loss: float
    mean_resilience_integral: float
    std_resilience_integral: float
    ci_95_resilience_score: tuple[float, float]
    ci_95_total_service_loss: tuple[float, float]
    ci_95_resilience_integral: tuple[float, float]
    per_trial_scores: list[float] = field(default_factory=list)
    per_trial_losses: list[float] = field(default_factory=list)
    per_trial_integrals: list[float] = field(default_factory=list)


def _ci_95(values: list[float]) -> tuple[float, float]:
    """Two-sided 95% normal-approximation confidence interval."""
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    mean = sum(values) / n
    if n == 1:
        return (mean, mean)
    variance = sum((v - mean) ** 2 for v in values) / (n - 1)
    std = math.sqrt(variance)
    margin = Z_95 * std / math.sqrt(n)
    return (mean - margin, mean + margin)


class MonteCarloResilience:
    """Runs a Monte Carlo resilience experiment.

    The ``curve_factory`` is called once per trial with a derived integer
    seed and must return a :class:`metrics.service_curve.ServiceCurve`.
    The same :class:`ResilienceMetrics` (baseline availability and
    horizon) is applied to every trial.
    """

    def __init__(
        self,
        curve_factory: Callable[[int], object],
        baseline_availability: float = 1.0,
        horizon_seconds: float = 3600.0,
        n_trials: int = 100,
        seed: int = 42,
    ) -> None:
        if n_trials <= 0:
            raise ValueError("n_trials must be positive")
        if horizon_seconds <= 0:
            raise ValueError("horizon_seconds must be positive")
        if not 0.0 <= baseline_availability <= 1.0:
            raise ValueError("baseline_availability must be in [0, 1]")
        self.curve_factory = curve_factory
        self.baseline_availability = baseline_availability
        self.horizon_seconds = horizon_seconds
        self.n_trials = n_trials
        self.seed = seed

    def run(self) -> MonteCarloResilienceResult:
        """Run ``n_trials`` trials and aggregate the results."""
        metrics = ResilienceMetrics(
            baseline_availability=self.baseline_availability
        )
        scores: list[float] = []
        losses: list[float] = []
        integrals: list[float] = []

        for i in range(self.n_trials):
            trial_seed = self.seed + i
            curve = self.curve_factory(trial_seed)
            result: ResilienceResult = metrics.compute(
                curve, self.horizon_seconds
            )
            scores.append(result.resilience_score)
            losses.append(result.total_service_loss)
            integrals.append(result.resilience_integral)

        n = float(self.n_trials)
        mean_score = sum(scores) / n
        mean_loss = sum(losses) / n
        mean_integral = sum(integrals) / n

        if self.n_trials > 1:
            std_score = math.sqrt(
                sum((v - mean_score) ** 2 for v in scores) / (self.n_trials - 1)
            )
            std_loss = math.sqrt(
                sum((v - mean_loss) ** 2 for v in losses) / (self.n_trials - 1)
            )
            std_integral = math.sqrt(
                sum((v - mean_integral) ** 2 for v in integrals)
                / (self.n_trials - 1)
            )
        else:
            std_score = 0.0
            std_loss = 0.0
            std_integral = 0.0

        return MonteCarloResilienceResult(
            n_trials=self.n_trials,
            seed=self.seed,
            mean_resilience_score=mean_score,
            std_resilience_score=std_score,
            mean_total_service_loss=mean_loss,
            std_total_service_loss=std_loss,
            mean_resilience_integral=mean_integral,
            std_resilience_integral=std_integral,
            ci_95_resilience_score=_ci_95(scores),
            ci_95_total_service_loss=_ci_95(losses),
            ci_95_resilience_integral=_ci_95(integrals),
            per_trial_scores=scores,
            per_trial_losses=losses,
            per_trial_integrals=integrals,
        )
