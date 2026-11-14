"""Stable InfraMesh identifiers.

Design rules (architecture/data_model.md):

* Stable InfraMesh IDs are independent of source-native IDs.
* Internal IDs use a documented stable scheme (UUID).
* Source IDs are preserved with namespace and dataset version.
* Coordinates are never a primary key.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass


ID_SEPARATOR = ":"


def make_id(prefix: str) -> str:
    """Generate a new random InfraMesh-scoped identifier.

    Args:
        prefix: namespace prefix, e.g. ``"asset"``, ``"port"``,
            ``"dependency"``, ``"edge"``, ``"scenario"``, ``"run"``.

    Returns:
        A string of the form ``"<prefix>:<uuid4>"``.
    """
    return f"{prefix}{ID_SEPARATOR}{uuid.uuid4()}"


@dataclass(frozen=True)
class AssetId:
    """Stable identifier for an infrastructure asset.

    Independent of any source-native ID. The source-native ID (if any)
    is recorded separately on the asset record.
    """

    value: str

    @classmethod
    def generate(cls) -> "AssetId":
        return cls(make_id("asset"))

    @classmethod
    def from_source(cls, namespace: str, native_id: str) -> "AssetId":
        """Derive a deterministic ID from a source namespace + native ID.

        Useful when importing benchmark/test networks so the same source
        asset always maps to the same InfraMesh asset ID.
        """
        derived = uuid.uuid5(uuid.NAMESPACE_URL, f"{namespace}::{native_id}")
        return cls(f"asset{ID_SEPARATOR}{derived}")


@dataclass(frozen=True)
class PortId:
    """Stable identifier for a service port on an asset."""

    value: str

    @classmethod
    def generate(cls, asset_id: AssetId, port_name: str) -> "PortId":
        derived = uuid.uuid5(
            uuid.NAMESPACE_URL, f"port:{asset_id.value}::{port_name}"
        )
        return cls(f"port{ID_SEPARATOR}{derived}")


@dataclass(frozen=True)
class DependencyId:
    """Stable identifier for a supplier-to-consumer dependency."""

    value: str

    @classmethod
    def generate(cls) -> "DependencyId":
        return cls(make_id("dependency"))

    @classmethod
    def from_source(cls, namespace: str, native_id: str) -> "DependencyId":
        derived = uuid.uuid5(
            uuid.NAMESPACE_URL, f"dependency:{namespace}::{native_id}"
        )
        return cls(f"dependency{ID_SEPARATOR}{derived}")


@dataclass(frozen=True)
class EdgeId:
    """Stable identifier for a topology edge."""

    value: str

    @classmethod
    def generate(cls) -> "EdgeId":
        return cls(make_id("edge"))
