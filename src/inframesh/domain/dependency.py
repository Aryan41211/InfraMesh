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

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .ids import AssetId, DependencyId, PortId
from .port import PortDirection, ServicePort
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
    """Directed dependency: supplier service port -> consumer service port.

    ``enabled=False`` marks an explicitly disabled edge. It is distinct
    from a dependency layer with no edges at all, which is reported as
    not configured.
    """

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
    enabled: bool = True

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
        if self.backup_endurance_hours is not None and self.backup_endurance_hours < 0:
            raise ValueError("backup_endurance_hours must be non-negative")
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

    def validate(self, ports: dict[PortId, ServicePort]) -> None:
        """Validate port ownership, direction, service type, and invariants.

        Args:
            ports: Mapping of PortId to ServicePort for all ports in the model.

        Raises:
            ValueError: If any port ownership, direction, service type, or
                invariant check fails.
        """
        supplier_port = ports.get(self.supplier_port_id)
        consumer_port = ports.get(self.consumer_port_id)

        if supplier_port is None:
            raise ValueError(
                f"Supplier port {self.supplier_port_id.value} not found in port registry"
            )
        if consumer_port is None:
            raise ValueError(
                f"Consumer port {self.consumer_port_id.value} not found in port registry"
            )

        # Port ownership: supplier port must belong to the supplier asset.
        if supplier_port.asset_id != self.supplier_asset_id:
            raise ValueError(
                f"Supplier port {self.supplier_port_id.value} belongs to asset "
                f"{supplier_port.asset_id.value}, not {self.supplier_asset_id.value}"
            )
        # Port ownership: consumer port must belong to the consumer asset.
        if consumer_port.asset_id != self.consumer_asset_id:
            raise ValueError(
                f"Consumer port {self.consumer_port_id.value} belongs to asset "
                f"{consumer_port.asset_id.value}, not {self.consumer_asset_id.value}"
            )

        # Port direction: supplier provides, consumer consumes.
        if supplier_port.direction != PortDirection.PROVIDES:
            raise ValueError(
                f"Supplier port {self.supplier_port_id.value} must have direction "
                f"'provides', got {supplier_port.direction.value}"
            )
        if consumer_port.direction != PortDirection.CONSUMES:
            raise ValueError(
                f"Consumer port {self.consumer_port_id.value} must have direction "
                f"'consumes', got {consumer_port.direction.value}"
            )

        # Service type compatibility: both ports and the dependency agree.
        if supplier_port.service_type != self.service_type:
            raise ValueError(
                f"Supplier port service_type '{supplier_port.service_type}' does not "
                f"match dependency service_type '{self.service_type}'"
            )
        if consumer_port.service_type != self.service_type:
            raise ValueError(
                f"Consumer port service_type '{consumer_port.service_type}' does not "
                f"match dependency service_type '{self.service_type}'"
            )

        # Unit dimensional compatibility: dependency unit must match both port units.
        if not self.unit.is_compatible_with(supplier_port.unit):
            raise ValueError(
                f"Dependency unit {self.unit.symbol} incompatible with supplier "
                f"port unit {supplier_port.unit.symbol}"
            )
        if not self.unit.is_compatible_with(consumer_port.unit):
            raise ValueError(
                f"Dependency unit {self.unit.symbol} incompatible with consumer "
                f"port unit {consumer_port.unit.symbol}"
            )

        # Hysteresis at exact boundary: restore == fail is allowed (stable),
        # restore < fail is rejected (already enforced in __post_init__).
        if (
            self.fail_threshold is not None
            and self.restore_threshold is not None
            and self.restore_threshold == self.fail_threshold
        ):
            # restore == fail: no hysteresis band; allowed but noted as zero-band.
            pass
