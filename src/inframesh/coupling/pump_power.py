"""Electricity-to-water pump coupling response model.

The coupling reads the availability of a supplying power port and
produces a typed :class:`PumpPowerDecision` for a water pump. The only
implemented rule is ``ON_OFF_CAPACITY``: the pump runs when the available
electrical power meets its rated demand and is switched off otherwise.

Why no proportional flow rule:

* a bus voltage or availability fraction is not a pump speed command;
* without a documented variable-frequency drive or affinity-law
  calibration, converting partial power into partial flow would invent
  physical behaviour.

The coupling is therefore conservative and explicit about its limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from inframesh.domain.ids import AssetId, PortId
from inframesh.domain.provenance import Provenance

from .contracts import (
    CouplingPortPair,
    PumpPowerDecision,
    PumpRating,
    PumpResponseModel,
)


@dataclass(frozen=True)
class PumpPowerCoupling:
    """Coupling between a power supply port and a water pump.

    Attributes:
        coupling_id: stable identifier of the coupling.
        ports: canonical supplier/consumer port pair.
        rating: pump design point and efficiency chain.
        response_model: rule mapping supplier availability to pump state.
        tolerance_kw: numerical tolerance for the capacity comparison.
        provenance: provenance of the coupling definition.
    """

    coupling_id: str
    ports: CouplingPortPair
    rating: PumpRating
    response_model: PumpResponseModel = PumpResponseModel.ON_OFF_CAPACITY
    tolerance_kw: float = 1e-9
    provenance: Provenance = Provenance.DERIVED

    def __post_init__(self) -> None:
        if not self.coupling_id:
            raise ValueError("coupling_id must be non-empty")
        if self.rating.pump_asset_id != self.ports.consumer_asset_id:
            raise ValueError(
                "rating.pump_asset_id must equal ports.consumer_asset_id"
            )
        if self.tolerance_kw < 0.0:
            raise ValueError("tolerance_kw must be >= 0")

    @property
    def supplier_asset_id(self) -> AssetId:
        """Canonical asset providing electrical power."""
        return self.ports.supplier_asset_id

    @property
    def supplier_port_id(self) -> PortId:
        """Canonical power service port read by the coupling."""
        return self.ports.supplier_port_id

    @property
    def consumer_asset_id(self) -> AssetId:
        """Canonical water pump asset driven by the coupling."""
        return self.ports.consumer_asset_id

    @property
    def consumer_port_id(self) -> PortId:
        """Canonical water pump service port driven by the coupling."""
        return self.ports.consumer_port_id

    @property
    def rated_power_kw(self) -> float:
        """Rated electrical demand in kW."""
        return self.rating.rated_electrical_kw

    def evaluate(
        self, simulation_time: float, supplier_availability: float
    ) -> PumpPowerDecision:
        """Evaluate the pump decision for one macro boundary.

        Args:
            simulation_time: simulation time in seconds.
            supplier_availability: availability fraction of the supplying
                power port, in [0, 1].

        Returns:
            A :class:`PumpPowerDecision` recording the rule and reason.

        Raises:
            ValueError: if ``supplier_availability`` is outside [0, 1].
        """
        if not 0.0 <= supplier_availability <= 1.0:
            raise ValueError(
                "supplier_availability must be in [0, 1], got "
                f"{supplier_availability}"
            )

        rated_kw = self.rated_power_kw
        available_kw = rated_kw * supplier_availability

        if self.response_model == PumpResponseModel.ON_OFF_CAPACITY:
            enabled = available_kw + self.tolerance_kw >= rated_kw
            reason = "capacity_met" if enabled else "insufficient_capacity"
        else:  # pragma: no cover - guarded by the enum
            raise ValueError(
                f"unsupported pump response model: {self.response_model}"
            )

        return PumpPowerDecision(
            coupling_id=self.coupling_id,
            pump_asset_id=self.consumer_asset_id,
            simulation_time=simulation_time,
            supplier_availability=supplier_availability,
            available_power_kw=available_kw,
            rated_power_kw=rated_kw,
            enabled=enabled,
            response_model=self.response_model,
            reason=reason,
            provenance=self.provenance,
        )

    def provenance_record(self) -> dict[str, Any]:
        """Return a JSON-compatible provenance record for the coupling."""
        return {
            "coupling_id": self.coupling_id,
            "supplier_asset_id": self.supplier_asset_id.value,
            "supplier_port_id": self.supplier_port_id.value,
            "consumer_asset_id": self.consumer_asset_id.value,
            "consumer_port_id": self.consumer_port_id.value,
            "response_model": self.response_model.value,
            "tolerance_kw": self.tolerance_kw,
            "rating": self.rating.as_dict(),
            "provenance": self.provenance.value,
        }
