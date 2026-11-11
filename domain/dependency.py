"""Supplier-to-consumer dependency relationships.

Design rules (cosimulation_design.md §5; mvp_domain_spec.md §5):

* Directed supplier -> consumer dependency with source/destination
  service ports.
* Specifies service type and unit, response function id, nominal
  demand/capacity, delay, thresholds, backup behaviour, confidence and
  provenance.
* Every unsupported physical relationship is explicitly labelled
  ASSUMED.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .ids import AssetId, DependencyId, PortId
from .provenance import Provenance
from .units import Quantity, Unit


class DependencyResponse(str, Enum):
    """Shape of the supplier->consumer response function."""

    LINEAR = "linear"          # consumer = slope * supplier + intercept
    STEP = "step"              # on/off at threshold
    PROPORTIONAL = "proportional"  # consumer fraction == supplier fraction
    ASSUMED_CUSTOM = "assumed_custom"  # qualitative, to be swept


@dataclass(frozen=True)
class Dependency:
    """Directed dependency: supplier service port -> consumer service port."""

    dependency_id: DependencyId
    supplier_asset_id: AssetId
    consumer_asset_id: AssetId
    supplier_port_id: PortId
    consumer_port_id: PortId
    service_type: str  # e.g. "power", "water_flow", "pressure"
    unit: Unit
    response_function: DependencyResponse = DependencyResponse.ASSUMED_CUSTOM
    nominal_demand: Optional[Quantity] = None
    capacity: Optional[Quantity] = None
    delay_seconds: float = 0.0
    fail_threshold: Optional[float] = None  # supplier fraction below which consumer fails
    restore_threshold: Optional[float] = None  # supplier fraction above which restored
    backup_endurance_hours: Optional[float] = None
    confidence: Optional[float] = None
    provenance: Provenance = Provenance.ASSUMED

    def __post_init__(self) -> None:
        if not self.service_type or not self.service_type.strip():
            raise ValueError("service_type must be non-empty")
        if self.nominal_demand is not None and not self.nominal_demand.unit.is_compatible_with(
            self.unit
        ):
            raise ValueError(
                f"nominal_demand unit {self.nominal_demand.unit.symbol} incompatible "
                f"with dependency unit {self.unit.symbol}"
            )
        if self.capacity is not None and not self.capacity.unit.is_compatible_with(
            self.unit
        ):
            raise ValueError(
                f"capacity unit {self.capacity.unit.symbol} incompatible "
                f"with dependency unit {self.unit.symbol}"
            )
        if self.delay_seconds < 0:
            raise ValueError("delay_seconds must be non-negative")
        if self.fail_threshold is not None and not 0.0 <= self.fail_threshold <= 1.0:
            raise ValueError("fail_threshold must be in [0, 1]")
        if self.restore_threshold is not None and not 0.0 <= self.restore_threshold <= 1.0:
            raise ValueError("restore_threshold must be in [0, 1]")
        if (
            self.fail_threshold is not None
            and self.restore_threshold is not None
            and self.restore_threshold < self.fail_threshold
        ):
            raise ValueError("restore_threshold must be >= fail_threshold (hysteresis)")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0, 1]")

    @property
    def is_assumed(self) -> bool:
        return self.provenance == Provenance.ASSUMED or self.response_function == DependencyResponse.ASSUMED_CUSTOM
