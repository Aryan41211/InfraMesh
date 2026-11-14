"""Sensitivity analysis: how metrics change with parameter variation.

Performs one-at-a-time (OAT) sensitivity analysis on scenario/model
parameters, reporting how each metric responds to parameter changes.
Used to identify which parameters most influence service loss and
recovery time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from inframesh.domain.serialization import model_hash


@dataclass
class SensitivityResult:
    """Result of a single parameter sensitivity analysis.

    Attributes:
        parameter_name: name of the varied parameter.
        base_value: parameter value in the base case.
        test_value: parameter value in the sensitivity case.
        base_metric: metric value in the base case.
        test_metric: metric value in the sensitivity case.
        sensitivity: absolute change in metric per unit change in
            parameter ((test_metric - base_metric) / (test_value -
            base_value)). None if parameter change is zero.
        normalized_sensitivity: sensitivity normalized by base values
            ((test_metric/base_metric - 1) / (test_value/base_value -
            1)). None if either base value is zero.
    """

    parameter_name: str
    base_value: float
    test_value: float
    base_metric: float
    test_metric: float
    sensitivity: Optional[float] = None
    normalized_sensitivity: Optional[float] = None

    def __post_init__(self) -> None:
        delta_param = self.test_value - self.base_value
        if delta_param != 0:
            self.sensitivity = (self.test_metric - self.base_metric) / delta_param
        if self.base_value != 0 and self.base_metric != 0:
            param_ratio = self.test_value / self.base_value
            metric_ratio = self.test_metric / self.base_metric
            if param_ratio != 1:
                self.normalized_sensitivity = (metric_ratio - 1) / (param_ratio - 1)


@dataclass
class SensitivityAnalysis:
    """Results of a full sensitivity analysis across multiple parameters.

    Attributes:
        metric_name: name of the metric being analyzed.
        results: list of per-parameter sensitivity results.
        most_sensitive_parameter: parameter with largest absolute
            normalized sensitivity.
    """

    metric_name: str
    results: list[SensitivityResult] = field(default_factory=list)

    @property
    def most_sensitive_parameter(self) -> Optional[str]:
        """Return the parameter with the largest absolute normalized
        sensitivity, or None if no results."""
        if not self.results:
            return None
        best = max(
            self.results,
            key=lambda r: abs(r.normalized_sensitivity) if r.normalized_sensitivity is not None else 0,
        )
        return best.parameter_name if best.normalized_sensitivity is not None else None

    def add_result(self, result: SensitivityResult) -> None:
        """Add a sensitivity result."""
        self.results.append(result)

    def sensitivity_hash(self) -> str:
        """Return SHA-256 hash of the sensitivity analysis for
        reproducibility."""
        return model_hash(self)


class SensitivityAnalyzer:
    """Runs one-at-a-time sensitivity analysis on a metric function.

    The metric function takes a dictionary of parameter values and
    returns a scalar metric. The analyzer varies each parameter
    individually around a base case and records the sensitivity.
    """

    def __init__(
        self,
        metric_fn: Callable[[dict[str, float]], float],
        base_params: dict[str, float],
        perturbation: float = 0.1,
    ) -> None:
        self.metric_fn = metric_fn
        self.base_params = dict(base_params)
        self.perturbation = perturbation  # fractional perturbation (10%)

    def analyze(self, metric_name: str = "metric") -> SensitivityAnalysis:
        """Run one-at-a-time sensitivity analysis.

        For each parameter, perturb it by `perturbation` fraction around
        the base value, recompute the metric, and compute sensitivity.

        Returns a SensitivityAnalysis with results for each parameter.
        """
        base_metric = self.metric_fn(self.base_params)
        analysis = SensitivityAnalysis(metric_name=metric_name)

        for param_name, base_value in self.base_params.items():
            if base_value == 0:
                # Can't perturb zero meaningfully with fractional change.
                test_value = self.perturbation  # absolute small change
            else:
                test_value = base_value * (1.0 + self.perturbation)

            test_params = dict(self.base_params)
            test_params[param_name] = test_value
            test_metric = self.metric_fn(test_params)

            result = SensitivityResult(
                parameter_name=param_name,
                base_value=base_value,
                test_value=test_value,
                base_metric=base_metric,
                test_metric=test_metric,
            )
            analysis.add_result(result)

        return analysis
