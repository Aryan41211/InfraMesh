"""Configuration for the electricity-to-water cascade experiment.

All defaults match the documented default experiment:

* 1 h macro step, 48 h horizon
* power outage at t = 6 h (line 12 removed, islanding bus 10)
* repair at t = 30 h (line 12 restored)
* pump 335 only; pump 10 (Lake source) forced out of service
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExperimentConfig:
    """Parameters of one power->water cascade experiment run.

    Attributes:
        horizon_seconds: simulation horizon in seconds.
        macro_step_seconds: macro-step duration in seconds.
        outage_time_seconds: time at which the supply line is removed.
        repair_time_seconds: time at which the supply line is restored.
        bus_index: pandapower bus index carrying the pump load (IEEE 30-bus
            bus index 10, name ``11``, 135 kV).
        line_index: pandapower line index whose removal islands the pump bus.
        pump_load_kw: rated electrical demand of pump 335 in kW.
        pump_load_kvar: rated reactive demand of pump 335 in kvar.
        pump_hydraulic_kw: rated hydraulic power at the pump 335 design point.
        pump_flow_m3s: design flow in m^3/s.
        pump_head_m: design head gain in metres.
        pump_efficiency: pump hydraulic efficiency.
        motor_efficiency: motor efficiency.
        power_factor: electrical power factor.
        forced_pump10_closed: force Net3 pump 10 (Lake source) closed so the
            only powered pathway is pump 335.
        remove_water_controls: remove all Net3 pump time controls so the
            coordinator owns pump operating conditions.
        demand_model: WNTR demand model (``"PDD"`` or ``"DDA"``). ``"PDD"``
            lets delivered demand fall with pressure; ``"DDA"`` delivers
            full demand or fails.
        minimum_pressure_m: PDD pressure at which delivered demand is zero.
        required_pressure_m: PDD pressure at which demand is fully met.
        pressure_exponent: PDD exponent applied to the pressure ratio.
        output_dir: directory for generated run artefacts (gitignored).
        seed: random seed for deterministic runs.
        provenance: provenance class recorded on scenario and run inputs.
    """

    horizon_seconds: int = 48 * 3600
    macro_step_seconds: int = 3600
    outage_time_seconds: int = 6 * 3600
    repair_time_seconds: int = 30 * 3600
    bus_index: int = 10
    line_index: int = 12
    pump_load_kw: float = 329.13
    pump_load_kvar: float = 108.2
    pump_hydraulic_kw: float = 227.1
    pump_flow_m3s: float = 0.8832627496
    pump_head_m: float = 26.2128
    pump_efficiency: float = 0.75
    motor_efficiency: float = 0.92
    power_factor: float = 0.95
    forced_pump10_closed: bool = True
    remove_water_controls: bool = True
    demand_model: str = "PDD"
    minimum_pressure_m: float = 0.0
    required_pressure_m: float = 20.0
    pressure_exponent: float = 0.5
    output_dir: str = "outputs/power_water"
    seed: int = 42
    provenance: str = "benchmark"

    def __post_init__(self) -> None:
        if self.horizon_seconds <= 0:
            raise ValueError("horizon_seconds must be > 0")
        if self.macro_step_seconds <= 0:
            raise ValueError("macro_step_seconds must be > 0")
        if not 0 <= self.outage_time_seconds < self.horizon_seconds:
            raise ValueError("outage_time_seconds must be within the horizon")
        if not self.outage_time_seconds < self.repair_time_seconds < self.horizon_seconds:
            raise ValueError(
                "repair_time_seconds must be after outage and within horizon"
            )
        if self.pump_load_kw <= 0.0:
            raise ValueError("pump_load_kw must be > 0")
        if self.pump_efficiency <= 0.0 or self.pump_efficiency > 1.0:
            raise ValueError("pump_efficiency must be in (0, 1]")
        if self.motor_efficiency <= 0.0 or self.motor_efficiency > 1.0:
            raise ValueError("motor_efficiency must be in (0, 1]")
        if self.power_factor <= 0.0 or self.power_factor > 1.0:
            raise ValueError("power_factor must be in (0, 1]")
        if self.demand_model not in ("PDD", "DDA"):
            raise ValueError("demand_model must be 'PDD' or 'DDA'")
        if self.minimum_pressure_m < 0.0:
            raise ValueError("minimum_pressure_m must be >= 0")
        if self.required_pressure_m <= self.minimum_pressure_m:
            raise ValueError(
                "required_pressure_m must be greater than minimum_pressure_m"
            )
        if self.pressure_exponent <= 0.0:
            raise ValueError("pressure_exponent must be > 0")

    @property
    def outage_hour(self) -> float:
        """Outage time in hours."""
        return self.outage_time_seconds / 3600.0

    @property
    def repair_hour(self) -> float:
        """Repair time in hours."""
        return self.repair_time_seconds / 3600.0

    @property
    def horizon_hours(self) -> float:
        """Horizon in hours."""
        return self.horizon_seconds / 3600.0

    @property
    def rated_electrical_kw(self) -> float:
        """Rated electrical demand derived from the efficiency chain.

        P_electrical = P_hydraulic / (eta_pump * eta_motor).
        The power factor is recorded on the pump load but does not change the
        real-power capacity comparison used by the ON/OFF capacity rule.
        """
        return self.pump_hydraulic_kw / (self.pump_efficiency * self.motor_efficiency)
