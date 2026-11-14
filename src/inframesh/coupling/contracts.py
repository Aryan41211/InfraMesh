"""Typed contracts for electricity-to-water pump coupling.

The contracts here are solver-agnostic and depend only on ``domain``.
They make the physical assumptions of a coupling explicit:

* :class:`PumpRating` records the hydraulic design point and the
  efficiency chain used to derive the rated electrical demand.
* :class:`PumpPowerDecision` records the decision taken at one macro
  boundary, including the rule and the reason.

No partial-power-to-flow conversion is implied by these contracts. A
response model must state how supplier availability maps to a pump
operating condition.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any

from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.provenance import Provenance


class PumpResponseModel(str, Enum):
    """Supported pump response models.

    ``ON_OFF_CAPACITY`` enables a pump only when the available electrical
    power at the supplying port meets or exceeds the pump's rated demand.
    Below that threshold the pump is switched off; partial power is never
    converted into proportional hydraulic flow.
    """

    ON_OFF_CAPACITY = "on_off_capacity"


@dataclass(frozen=True)
class PumpRating:
    """Rated design point and efficiency chain for one pump.

    Attributes:
        pump_asset_id: canonical water pump asset identifier.
        rated_hydraulic_kw: hydraulic power at the design point, in kW.
        design_flow_m3s: design flow in cubic metres per second.
        design_head_m: design head gain in metres.
        pump_efficiency: pump hydraulic efficiency in (0, 1].
        motor_efficiency: motor efficiency in (0, 1].
        power_factor: electrical power factor in (0, 1].
        provenance: provenance of the rating inputs.

    The rated electrical demand is derived, not assumed independently::

        P_electrical = P_hydraulic / (eta_pump * eta_motor)
    """

    pump_asset_id: AssetId
    rated_hydraulic_kw: float
    design_flow_m3s: float
    design_head_m: float
    pump_efficiency: float
    motor_efficiency: float
    power_factor: float
    provenance: Provenance = Provenance.DERIVED

    def __post_init__(self) -> None:
        if not self.pump_asset_id.value:
            raise ValueError("pump_asset_id must be non-empty")
        if self.rated_hydraulic_kw <= 0.0:
            raise ValueError("rated_hydraulic_kw must be > 0")
        if self.design_flow_m3s <= 0.0:
            raise ValueError("design_flow_m3s must be > 0")
        if self.design_head_m <= 0.0:
            raise ValueError("design_head_m must be > 0")
        for name, value in (
            ("pump_efficiency", self.pump_efficiency),
            ("motor_efficiency", self.motor_efficiency),
            ("power_factor", self.power_factor),
        ):
            if not 0.0 < value <= 1.0:
                raise ValueError(f"{name} must be in (0, 1], got {value}")

    @property
    def rated_electrical_kw(self) -> float:
        """Rated electrical input power in kW (derived from the chain)."""
        return self.rated_hydraulic_kw / (
            self.pump_efficiency * self.motor_efficiency
        )

    @property
    def rated_reactive_mvar(self) -> float:
        """Rated reactive demand in Mvar implied by the power factor."""
        return (
            self.rated_electrical_kw
            * math.tan(math.acos(self.power_factor))
            / 1000.0
        )

    def as_dict(self) -> dict[str, Any]:
        """Serialize the rating to a JSON-compatible dictionary."""
        return {
            "pump_asset_id": self.pump_asset_id.value,
            "rated_hydraulic_kw": self.rated_hydraulic_kw,
            "design_flow_m3s": self.design_flow_m3s,
            "design_head_m": self.design_head_m,
            "pump_efficiency": self.pump_efficiency,
            "motor_efficiency": self.motor_efficiency,
            "power_factor": self.power_factor,
            "rated_electrical_kw": self.rated_electrical_kw,
            "rated_reactive_mvar": self.rated_reactive_mvar,
            "provenance": self.provenance.value,
        }


@dataclass(frozen=True)
class PumpPowerDecision:
    """Pump operating decision taken at one macro boundary.

    Attributes:
        coupling_id: identifier of the coupling that produced the decision.
        pump_asset_id: canonical water pump asset identifier.
        simulation_time: simulation time of the decision, in seconds.
        supplier_availability: availability fraction of the supplying port.
        available_power_kw: electrical power available to the pump, in kW.
        rated_power_kw: pump rated electrical demand, in kW.
        enabled: True when the pump may run.
        response_model: rule used to reach the decision.
        reason: machine-readable reason for the decision.
        provenance: provenance of the decision.
    """

    coupling_id: str
    pump_asset_id: AssetId
    simulation_time: float
    supplier_availability: float
    available_power_kw: float
    rated_power_kw: float
    enabled: bool
    response_model: PumpResponseModel
    reason: str
    provenance: Provenance = Provenance.DERIVED

    def __post_init__(self) -> None:
        if not self.coupling_id:
            raise ValueError("coupling_id must be non-empty")
        if self.simulation_time < 0.0:
            raise ValueError("simulation_time must be >= 0")
        if not 0.0 <= self.supplier_availability <= 1.0:
            raise ValueError("supplier_availability must be in [0, 1]")
        if self.available_power_kw < 0.0:
            raise ValueError("available_power_kw must be >= 0")
        if self.rated_power_kw <= 0.0:
            raise ValueError("rated_power_kw must be > 0")
        if not isinstance(self.enabled, bool):
            raise TypeError("enabled must be a bool")

    def as_dict(self) -> dict[str, Any]:
        """Serialize the decision to a JSON-compatible dictionary."""
        return {
            "coupling_id": self.coupling_id,
            "pump_asset_id": self.pump_asset_id.value,
            "simulation_time": self.simulation_time,
            "supplier_availability": self.supplier_availability,
            "available_power_kw": self.available_power_kw,
            "rated_power_kw": self.rated_power_kw,
            "enabled": self.enabled,
            "response_model": self.response_model.value,
            "reason": self.reason,
            "provenance": self.provenance.value,
        }


@dataclass(frozen=True)
class CouplingPortPair:
    """Canonical supplier/consumer port pair for one coupling.

    This small contract keeps coupling registration explicit: a supplier
    port provides a service, a consumer port is driven by it, and the
    consumer asset must match the coupling rating.
    """

    supplier_asset_id: AssetId
    supplier_port_id: PortId
    consumer_asset_id: AssetId
    consumer_port_id: PortId

    def __post_init__(self) -> None:
        for name, value in (
            ("supplier_asset_id", self.supplier_asset_id.value),
            ("supplier_port_id", self.supplier_port_id.value),
            ("consumer_asset_id", self.consumer_asset_id.value),
            ("consumer_port_id", self.consumer_port_id.value),
        ):
            if not value:
                raise ValueError(f"{name} must be non-empty")
        if self.supplier_asset_id == self.consumer_asset_id:
            raise ValueError(
                "supplier_asset_id and consumer_asset_id must differ"
            )
