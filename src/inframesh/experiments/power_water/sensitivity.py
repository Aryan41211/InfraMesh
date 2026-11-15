"""Parameter sensitivity analysis for the power->water cascade experiment.

Performs controlled one-at-a-time (OAT) sensitivity analysis on experiment
parameters using the actual solver-backed experiment. Each parameter is
varied individually while all others are held at baseline values.

Sensitivity is computed as:

* Absolute sensitivity:  Δmetric / Δparameter
* Normalized sensitivity: (Δmetric / metric_base) / (Δparameter / parameter_base)

Zero baselines are handled carefully: normalized sensitivity is not
reported when either base value is zero.

Design rules:
* Every parameter variation runs the actual solver-backed experiment
  (pandapower + WNTR through the coordinator). No synthetic service
  calculations are substituted for solver results.
* Only the coupled mode is run for sensitivity analysis, since the
  isolated mode water resilience is always 1.0 (pump unaffected by power
  outage) and carries no sensitivity information.
* A 48 h horizon is used to match the default experiment and accommodate
  the baseline repair time (30 h).
* Baselines match ExperimentConfig defaults. Ranges are defensible
  modelling assumptions, not selected to produce dramatic results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.water import WaterAdapter
from inframesh.coupling import CouplingPortPair, PumpPowerCoupling, PumpRating
from inframesh.domain.ids import PortId
from inframesh.domain.provenance import Provenance

from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.fixtures import (
    build_power_network,
    build_water_network,
)
from inframesh.experiments.power_water.generic_fixtures import (
    BENCHMARK_SETUPS,
    BenchmarkSetup,
)
from inframesh.experiments.power_water.generic_runner import run_coupled_scenario
from inframesh.simulation.coordinator import (
    CoordinatorConfig,
    SimulationCoordinator,
)
from inframesh.simulation.event import EventType


# Default horizon for sensitivity runs: 48 h, matching the default
# experiment. This accommodates the baseline repair time (30 h) and all
# test values while still capturing the full cascade and recovery.
SENSITIVITY_HORIZON_SECONDS = 48 * 3600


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
        test_values=[18.0 * 3600.0, 36.0 * 3600.0],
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
    fields = {
        f.name: getattr(base_config, f.name)
        for f in base_config.__dataclass_fields__.values()
    }
    fields[config_field] = value
    return ExperimentConfig(**fields)


def _run_coupled_experiment(
    config: ExperimentConfig,
) -> tuple[float, float]:
    """Run the coupled power->water experiment and return metrics.

    Builds the power network, water network, and pump coupling from
    scratch (fresh solver state), runs the coupled experiment with the
    configured outage and repair events, and returns the coupled-mode
    water resilience score and mean water service.

    Args:
        config: experiment configuration.

    Returns:
        Tuple of (water_resilience_score, mean_water_service).
    """
    net, power = build_power_network(config)
    water = build_water_network(config)
    coupling = _build_coupling(power, water, config)

    coord = SimulationCoordinator(
        CoordinatorConfig(
            macro_step_seconds=config.macro_step_seconds,
            horizon_seconds=config.horizon_seconds,
            seed=config.seed,
        )
    )
    coord.register_adapter("power", power)
    coord.register_adapter("water", water)
    coord.register_pump_coupling(coupling)

    coord.schedule_event(
        config.outage_time_seconds,
        EventType.POWER_DISRUPTION,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )
    coord.schedule_event(
        config.repair_time_seconds,
        EventType.REPAIR_COMPLETE,
        target_adapter="power",
        parameters={"element_type": "line", "element_index": config.line_index},
    )

    coord.run(scenario_hash=config.provenance)

    # Extract water service curve from coordinator service history.
    from inframesh.metrics.service_curve import ServiceCurve, ServiceCurvePoint
    from inframesh.metrics.resilience import ResilienceMetrics

    water_points = [
        ServiceCurvePoint(
            simulation_time=float(p.simulation_time),
            availability=float(p.services.get("water", 1.0)),
        )
        for p in coord.service_history
    ]
    water_points.insert(
        0, ServiceCurvePoint(simulation_time=0.0, availability=1.0)
    )
    water_curve = ServiceCurve(
        service_id="water",
        points=water_points,
        baseline_availability=1.0,
    )

    resilience = ResilienceMetrics().compute(
        water_curve, config.horizon_seconds
    )

    availabilities = [
        p.availability for p in water_points[1:]
    ] or [1.0]
    mean_water_service = sum(availabilities) / len(availabilities)

    return resilience.resilience_score, mean_water_service


def _build_coupling(
    power: PowerAdapter,
    water: WaterAdapter,
    config: ExperimentConfig,
) -> PumpPowerCoupling:
    """Build the typed electricity->water pump coupling.

    Supplier: bus ``config.bus_index`` power_available port (power adapter).
    Consumer: Net3 pump 335 water_flow port (water adapter).
    """
    bus_port: Optional[PortId] = power.bus_power_port(config.bus_index)
    if bus_port is None:
        raise ValueError(
            f"No power port for bus index {config.bus_index}"
        )

    bus_asset = next(
        (
            p.asset_id
            for p in power.last_result().ports
            if p.port_id == bus_port
        ),
        None,
    )
    if bus_asset is None:
        raise ValueError(f"No asset for bus port {bus_port}")

    pump_assets = [
        a
        for a in water.last_result().assets
        if a.asset_type.value == "pump" and a.label == "335"
    ]
    if len(pump_assets) != 1:
        raise ValueError(
            f"Expected exactly one pump labelled '335', "
            f"found {len(pump_assets)}"
        )
    pump_asset = pump_assets[0].asset_id
    pump_port = PortId.generate(pump_asset, "water_flow")

    rating = PumpRating(
        pump_asset_id=pump_asset,
        rated_hydraulic_kw=config.pump_hydraulic_kw,
        design_flow_m3s=config.pump_flow_m3s,
        design_head_m=config.pump_head_m,
        pump_efficiency=config.pump_efficiency,
        motor_efficiency=config.motor_efficiency,
        power_factor=config.power_factor,
        provenance=Provenance(config.provenance),
    )

    ports = CouplingPortPair(
        supplier_asset_id=bus_asset,
        supplier_port_id=bus_port,
        consumer_asset_id=pump_asset,
        consumer_port_id=pump_port,
    )
    return PumpPowerCoupling(
        coupling_id="coupling:pump_335",
        ports=ports,
        rating=rating,
        provenance=Provenance(config.provenance),
    )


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
                -abs(r.normalized_sensitivity)
                if r.normalized_sensitivity is not None
                else 0.0,
            ),
        )


def run_benchmark_sensitivity_analysis(
    setup: BenchmarkSetup,
    base_config: Optional[ExperimentConfig] = None,
    parameter_specs: Optional[dict[str, ParameterSpecification]] = None,
) -> ExperimentSensitivityAnalysis:
    """Run one-at-a-time sensitivity analysis on any benchmark setup.

    This is the benchmark-generic counterpart of
    :func:`run_oat_sensitivity_analysis`. It reuses the generic coupled
    scenario runner, so the same code path produces the isolated-vs-coupled
    experiment and the sensitivity runs.

    Only coupled mode is simulated: in isolated mode the pump is unaffected
    by the power outage, so water resilience is 1.0 by construction and
    carries no sensitivity information.

    Args:
        setup: benchmark setup defining networks, line and pump mappings.
        base_config: baseline configuration. Defaults to
            :class:`ExperimentConfig` defaults.
        parameter_specs: parameter specifications to vary. Defaults to
            :data:`PARAMETER_SPECS`.

    Returns:
        An :class:`ExperimentSensitivityAnalysis` with one result per
        parameter and test value.
    """
    if base_config is None:
        base_config = ExperimentConfig()
    if parameter_specs is None:
        parameter_specs = PARAMETER_SPECS

    analysis = ExperimentSensitivityAnalysis(
        horizon_seconds=base_config.horizon_seconds,
        baseline_config=base_config,
    )

    baseline_result = run_coupled_scenario(setup, base_config)
    base_water_resilience = baseline_result.water.resilience_score
    base_mean_water_service = baseline_result.water.mean_availability

    for param_name, spec in parameter_specs.items():
        for test_value in spec.test_values:
            test_config = _build_config_with_parameter(
                base_config, spec.config_field, test_value
            )
            test_result = run_coupled_scenario(setup, test_config)
            test_water_resilience = test_result.water.resilience_score
            test_mean_water_service = test_result.water.mean_availability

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

            # Same sensitivity formulas as the baseline analysis.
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


def run_oat_sensitivity_analysis(
    horizon_seconds: int = SENSITIVITY_HORIZON_SECONDS,
    seed: int = 42,
) -> ExperimentSensitivityAnalysis:
    """Run one-at-a-time sensitivity analysis on the baseline benchmark.

    Baseline-compatible wrapper around
    :func:`run_benchmark_sensitivity_analysis` using the IEEE 30-bus +
    WNTR Net3 setup.

    Args:
        horizon_seconds: simulation horizon for sensitivity runs. Must be
            greater than the baseline repair time (30 h) so that the
            baseline configuration validates. Defaults to 48 h.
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
    return run_benchmark_sensitivity_analysis(
        BENCHMARK_SETUPS["ieee30-net3"], base_config
    )
