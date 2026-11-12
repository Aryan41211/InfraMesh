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
from types import MappingProxyType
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


@dataclass(frozen=True)
class PropertySchema:
    """Typed schema for domain-specific asset properties.

    ``required`` keys must be present in ``properties``.
    ``prohibited`` keys must not be present.
    ``types`` maps property keys to their expected Python type; any
    property key not listed here is rejected (no unrestricted
    arbitrary properties bypass domain validation).
    """

    required: frozenset[str] = frozenset()
    prohibited: frozenset[str] = frozenset()
    types: dict[str, type] = field(default_factory=dict)

    def validate(self, properties: dict[str, Any]) -> None:
        for key in self.required:
            if key not in properties:
                raise ValueError(
                    f"Required property '{key}' missing for asset properties"
                )
        for key in self.prohibited:
            if key in properties:
                raise ValueError(
                    f"Prohibited property '{key}' present in asset properties"
                )
        for key, expected_type in self.types.items():
            if key in properties and not isinstance(
                properties[key], expected_type
            ):
                raise ValueError(
                    f"Property '{key}' must be {expected_type.__name__}, "
                    f"got {type(properties[key]).__name__}"
                )
        for key in properties:
            if key not in self.types:
                raise ValueError(
                    f"Undeclared property '{key}' not allowed; declare it "
                    f"in the property schema for this asset type"
                )


# Property schemas by (domain, asset_type). Every supported asset type has
# an entry; assets of types without a schema may not carry properties.
_PROPERTY_SCHEMAS: dict[tuple[AssetDomain, AssetType], PropertySchema] = {
    # --- Power ---
    (AssetDomain.POWER, AssetType.BUS): PropertySchema(
        types={"nominal_voltage_kv": float},
    ),
    (AssetDomain.POWER, AssetType.LINE): PropertySchema(
        types={"length_km": float, "impedance": float},
    ),
    (AssetDomain.POWER, AssetType.TRANSFORMER): PropertySchema(
        types={"rating_mva": float, "ratio": float},
    ),
    (AssetDomain.POWER, AssetType.GENERATOR): PropertySchema(
        types={"capacity_mw": float},
    ),
    (AssetDomain.POWER, AssetType.LOAD): PropertySchema(
        types={"demand_mw": float},
    )
    # --- Water ---
    , (AssetDomain.WATER, AssetType.JUNCTION): PropertySchema(
        types={"elevation_m": float},
    ),
    (AssetDomain.WATER, AssetType.PIPE): PropertySchema(
        types={"diameter_mm": float, "length_km": float, "roughness": float},
    ),
    (AssetDomain.WATER, AssetType.PUMP): PropertySchema(
        types={"power_kw": float, "head_m": float},
    ),
    (AssetDomain.WATER, AssetType.RESERVOIR): PropertySchema(
        types={"level_m": float},
    ),
    (AssetDomain.WATER, AssetType.TANK): PropertySchema(
        types={"diameter_m": float, "level_m": float},
    )
    # --- Transport ---
    , (AssetDomain.TRANSPORT, AssetType.ROAD_NODE): PropertySchema(
        types={"latitude": float, "longitude": float},
    )
    , (AssetDomain.TRANSPORT, AssetType.ROAD_SEGMENT): PropertySchema(
        types={"length_m": float, "width_m": float},
    )
    # --- Facilities ---
    , (AssetDomain.FACILITY, AssetType.FACILITY): PropertySchema(
        types={"demand_mw": float},
    ),
    (AssetDomain.FACILITY, AssetType.DEPOT): PropertySchema(
        types={"capacity": float},
    ),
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
        schema = _PROPERTY_SCHEMAS.get((self.domain, self.asset_type))
        if schema is None:
            if self.properties:
                raise ValueError(
                    f"No property schema for {self.domain.value}/"
                    f"{self.asset_type.value}; properties must be empty"
                )
        else:
            schema.validate(self.properties)
        # Freeze properties into a read-only mapping so that no caller can
        # mutate them after validation and bypass domain invariants.
        object.__setattr__(self, "properties", MappingProxyType(dict(self.properties)))

    @property
    def source_lineage(self) -> Optional[tuple[str, str]]:
        """Return (dataset, native_id) if both are set, else None."""
        if self.source_dataset and self.source_native_id:
            return (self.source_dataset, self.source_native_id)
        return None
