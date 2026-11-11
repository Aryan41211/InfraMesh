"""Common asset metadata with domain-specific properties.

Design rules (architecture/data_model.md):

* Every asset carries stable ``asset_id``, domain, label, provenance and
  optional source lineage (dataset + native ID).
* Common metadata is kept separate from domain-specific properties.
* Domain-specific physical properties live in ``properties`` and are NOT
  forced into one generic schema.
* Coordinates are never a primary key (spatial model is optional;
  ``geometry`` may be ``None``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .ids import AssetId
from .provenance import Provenance
from .units import Unit


class AssetDomain(str, Enum):  # type: ignore[misc]
    """High-level infrastructure domain."""

    POWER = "power"
    WATER = "water"
    TRANSPORT = "transport"
    FACILITY = "facility"


class AssetType(str, Enum):  # type: ignore[misc]
    """Concrete asset type within a domain."""

    # Power
    BUS = "bus"
    LINE = "line"
    TRANSFORMER = "transformer"
    GENERATOR = "generator"
    LOAD = "load"
    # Water
    JUNCTION = "junction"
    PIPE = "pipe"
    PUMP = "pump"
    RESERVOIR = "reservoir"
    TANK = "tank"
    # Transport
    ROAD_NODE = "road_node"
    ROAD_SEGMENT = "road_segment"
    # Facilities
    FACILITY = "facility"
    DEPOT = "depot"


_VALID_TYPE_BY_DOMAIN = {
    AssetDomain.POWER: {
        AssetType.BUS, AssetType.LINE, AssetType.TRANSFORMER,
        AssetType.GENERATOR, AssetType.LOAD,
    },
    AssetDomain.WATER: {
        AssetType.JUNCTION, AssetType.PIPE, AssetType.PUMP,
        AssetType.RESERVOIR, AssetType.TANK,
    },
    AssetDomain.TRANSPORT: {AssetType.ROAD_NODE, AssetType.ROAD_SEGMENT},
    AssetDomain.FACILITY: {AssetType.FACILITY, AssetType.DEPOT},
}


class AssetStatus(str, Enum):  # type: ignore[misc]
    ACTIVE = "active"
    INACTIVE = "inactive"
    OUT_OF_SERVICE = "out_of_service"


@dataclass(frozen=True)
class Asset:
    """Canonical infrastructure asset.

    ``properties`` holds domain-specific physical attributes (e.g. bus
    nominal voltage, pipe diameter) so the common schema stays lean.
    """

    asset_id: AssetId
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus = AssetStatus.ACTIVE
    provenance: Provenance = Provenance.ASSUMED
    source_dataset: Optional[str] = None
    source_native_id: Optional[str] = None
    evidence_uri: Optional[str] = None
    confidence: Optional[float] = None
    schema_version: str = "1.0"
    properties: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.label or not self.label.strip():
            raise ValueError("asset label must be non-empty")
        if self.asset_type not in _VALID_TYPE_BY_DOMAIN[self.domain]:
            raise ValueError(
                f"asset_type {self.asset_type.value} is not valid for "
                f"domain {self.domain.value}"
            )
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0, 1]")

    @property
    def source_lineage(self) -> Optional[tuple[str, str]]:
        """Return (dataset, native_id) if both are set, else None."""
        if self.source_dataset and self.source_native_id:
            return (self.source_dataset, self.source_native_id)
        return None
