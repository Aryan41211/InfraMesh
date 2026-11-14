"""Parameter sensitivity analysis for the power->water cascade experiment.

Performs controlled one-at-a-time (OAT) sensitivity analysis on experiment
parameters using the actual solver-backed experiment. Each parameter is
varied individually while all others are held at baseline values.

Sensitivity is computed using the existing metrics.sensitivity framework:

* Absolute sensitivity:  Δmetric / Δparameter
* Normalized sensitivity: (Δmetric / metric_base) / (Δparameter / parameter_base)

Zero baselines are handled carefully: normalized sensitivity is not
reported when either base value is zero.

Design rules:
* Every parameter variation runs the actual solver-backed experiment
  (pandapower + WNTR through the coordinator). No synthetic service
  calculations are substituted for solver results.
* A shorter horizon (24 h) is used for sensitivity runs to keep runtime
  manageable while still capturing the full cascade and recovery.
* Baselines match ExperimentConfig defaults. Ranges are defensible
  modelling assumptions, not selected to produce dramatic results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from experiments.power_water.config import ExperimentConfig
from experiments.power_water.runner import run_experiment


# Default horizon for sensitivity runs: shorter than the 48h default to
# keep runtime manageable while still capturing the full cascade and
# recovery (outage at 6h, repair at 18h).
SENSITIVITY_HORIZON_SECONDS = 24 * 3600


@dataclass
class ParameterSpecification:
    """Specification of one experiment parameter for sensitivity analysis.

    Attributes:
        config_field: name of the field on ExperimentConfig.
        unit: physical unit of the parameter.
        baseline: baseline value (matches ExperimentConfig default).
        test_values: list of values to test (excluding baseline).
        meaning: physical/mathematical meaning of the parameter.
        provenance: source of the baseline value (benchmark/assumed/synthetic).
        permitted_min: minimum defensible value.
        permitted_max: maximum defensible value.
    """

    config_field: str
    unit: str
    baseline: float
    test_values: list[float]
    meaning: str
    provenance: str
    permitted_min: float
    permitted_max: float


# Parameter specifications for the power->water cascade experiment.
# Baselines match ExperimentConfig defaults. Ranges are defensible
# modelling assumptions, not selected to produce dramatic results.
PARAMETER_SPECS: dict[str, ParameterSpecification] = {
    "outage_time_seconds": ParameterSpecification(
        config_field="outage_time_seconds",
        unit="seconds (simulation time)",
        baseline=6.0 * 3600.0,
        test_values=[3.0 * 3600.0, 12.0 * 3600.0],
        meaning=(
            "Simulation time at which the supply line is removed "
            "(outage start time). Changing this while holding repair time "
            "fixed also changes outage duration."
        ),
        provenance="scenario assumption",
        permitted_min=0.0,
        permitted_max=24.0 * 3600.0,
    ),
    "repair_time_seconds": ParameterSpecification(
        config_field="repair_time_seconds",
        unit="seconds (simulation time)",
        baseline=30.0 * 3600.0,
        test_values=[12.0 * 3600.0, 18.0 * 3600.0, 36.0 * 3600.0, 42.0 * 3600.0],
        meaning=(
            "Simulation time at which the supply line is restored "
            "(outage end time). Together with outage_time_seconds this "
            "determines outage duration."
        ),
        provenance="scenario assumption",
        permitted_min=1.0 * 3600.0,
        permitted_max=48.0 * 3600.0,
    ),
    "pump_efficiency": ParameterSpecification(
        config_field="pump_efficiency",
        unit="dimensionless (fraction)",
        baseline=0.75,
        test_values=[0.65, 0.85],
        meaning=(
            "Pump hydraulic efficiency (eta_pump). Used with motor "
            "efficiency to derive rated electrical demand: "
            "P_electrical = P_hydraulic / (eta_pump * eta_motor)."
        ),
        provenance="assumed (Net3 [ENERGY] Global Efficiency = 75)",
        permitted_min=0.5,
        permitted_max=0.95,
    ),
    "motor_efficiency": ParameterSpecification(
        config_field="motor_efficiency",
        unit="dimensionless (fraction)",
        baseline=0.92,
        test_values=[0.85, 0.98],
        meaning=(
            "Motor efficiency (eta_motor). Used with pump efficiency to "
            "derive rated electrical demand."
        ),
        provenance="assumed",
        permitted_min=0.7,
        permitted_max=0.99,
    ),
    "power_factor": ParameterSpecification(
        config_field="power_factor",
        unit="dimensionless (fraction)",
        baseline=0.95,
        test_values=[0.85, 0.99],
        meaning=(
            "Electrical power factor. Recorded on the pump load but does "
            "not change the real-power capacity comparison used by the "
            "ON/OFF capacity rule."
        ),
        provenance="assumed",
        permitted_min=0.7,
        permitted_max=1.0,
    ),
}


@dataclass
class ExperimentSensitivityResult:
    """Result of sensitivity analysis on one experiment parameter.

    Extends SensitivityResult with experiment-specific fields.
    """

    parameter_name: str
    config_field: str
    unit: str
    baseline_value: float
    test_value: float
    provenance: str
    meaning: str
    base_water_resilience: float
    test_water_resilience: float
    base_mean_water_service: float
    test_mean_water_service: float
    sensitivity: Optional[float] = None
    normalized_sensitivity: Optional[float] = None


def _build_config_with_parameter(
    base_config: ExperimentConfig,
    config_field: str,
    value: float,
) -> ExperimentConfig:
    """Return a new ExperimentConfig with one field changed.

    ExperimentConfig is frozen, so we construct a new instance with all
    fields copied except the one being varied.
    """
    fields = {f.name: getattr(base_config, f.name) for f in base_config.__dataclass_fields__.values()}
    fields[config_field] = value
    return ExperimentConfig(**fields)


def _coupled_water_resilience(config: ExperimentConfig) -> float:
    """Run the coupled experiment and return coupled water resilience.

    Runs the actual solver-backed experiment (isolated + coupled modes)
    and returns the coupled-mode water resilience score.
    """
    result = run_experiment(config)
    return result.coupled.water.resilience_score


def _coupled_mean_water_service(config: ExperimentConfig) -> float:
    """Run the coupled experiment and return coupled mean water service."""
    result = run_experiment(config)
    return result.coupled.water.mean_availability


@dataclass
class ExperimentSensitivityAnalysis:
    """Results of OAT sensitivity analysis across experiment parameters.

    Attributes:
        horizon_seconds: horizon used for sensitivity runs.
        baseline_config: the baseline ExperimentConfig.
        results: list of per-parameter sensitivity results.
    """

    horizon_seconds: int
    baseline_config: ExperimentConfig
    results: list[ExperimentSensitivityResult] = field(default_factory=list)

    def add_result(self, result: ExperimentSensitivityResult) -> None:
        """Add a sensitivity result."""
        self.results.append(result)

    def rank_by_absolute_sensitivity(self) -> list[ExperimentSensitivityResult]:
        """Return results ranked by absolute |sensitivity|, descending."""
        return sorted(
            self.results,
            key=lambda r: abs(r.sensitivity) if r.sensitivity is not None else 0.0,
            reverse=True,
        )

    def rank_by_normalized_sensitivity(self) -> list[ExperimentSensitivityResult]:
        """Return results ranked by absolute |normalized_sensitivity|,
        descending. Results with None normalized sensitivity are ranked
        after those with a value."""
        return sorted(
            self.results,
            key=lambda r: (
                r.normalized_sensitivity is None,
                abs(r.normalized_sensitivity) if r.normalized_sensitivity is not None else 0.0,
            ),
            reverse=True,
        )


def run_oat_sensitivity_analysis(
    horizon_seconds: int = SENSITIVITY_HORIZON_SECONDS,
    seed: int = 42,
) -> ExperimentSensitivityAnalysis:
    """Run one-at-a-time sensitivity analysis on all experiment parameters.

    For each parameter in PARAMETER_SPECS, each test value is run
    individually against the baseline configuration. The metric is the
    coupled-mode water resilience score.

    Args:
        horizon_seconds: simulation horizon for sensitivity runs.
        seed: random seed for deterministic runs.

    Returns:
        An ExperimentSensitivityAnalysis with results for each parameter
        and test value combination.
    """
    base_config = ExperimentConfig(
        horizon_seconds=horizon_seconds,
        outage_time_seconds=6 * 3600,
        repair_time_seconds=30 * 3600,
        seed=seed,
    )

    analysis = ExperimentSensitivityAnalysis(
        horizon_seconds=horizon_seconds,
        baseline_config=base_config,
    )

    # Baseline metric: coupled water resilience with the baseline config.
    base_water_resilience = _coupled_water_resilience(base_config)
    base_mean_water_service = _coupled_mean_water_service(base_config)

    for param_name, spec in PARAMETER_SPECS.items():
        for test_value in spec.test_values:
            test_config = _build_config_with_parameter(
                base_config, spec.config_field, test_value
            )
            test_water_resilience = _coupled_water_resilience(test_config)
            test_mean_water_service = _coupled_mean_water_service(test_config)

            result = ExperimentSensitivityResult(
                parameter_name=param_name,
                config_field=spec.config_field,
                unit=spec.unit,
                baseline_value=spec.baseline,
                test_value=test_value,
                provenance=spec.provenance,
                meaning=spec.meaning,
                base_water_resilience=base_water_resilience,
                test_water_resilience=test_water_resilience,
                base_mean_water_service=base_mean_water_service,
                test_mean_water_service=test_mean_water_service,
            )

            # Compute sensitivity using the same formulas as SensitivityResult.
            delta_param = test_value - spec.baseline
            if delta_param != 0:
                result.sensitivity = (
                    test_water_resilience - base_water_resilience
                ) / delta_param
            if spec.baseline != 0 and base_water_resilience != 0:
                param_ratio = test_value / spec.baseline
                metric_ratio = test_water_resilience / base_water_resilience
                if param_ratio != 1:
                    result.normalized_sensitivity = (
                        metric_ratio - 1
                    ) / (param_ratio - 1)

            analysis.add_result(result)

    return analysis
