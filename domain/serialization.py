"""Canonical serialization and deterministic content hashing.

Design rules (architecture/data_model.md; reproducibility requirement):

* Model/run inputs are serialized to a deterministic, canonical form so
  that identical inputs always produce identical bytes.
* Content hash is SHA-256 of the canonical serialization.
* Fields that are temporal or run-specific (wall-clock timestamps,
  ``run_id``, ``updated_at``) are EXCLUDED from content hashes because
  they do not describe model content; two runs of the same model with
  different wall-clock times must hash identically.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from typing import Any

from .units import Quantity, Unit


# Field-name patterns excluded from content hashes. These describe *when*
# or *which run* produced data, not *what* the model content is.
HASH_EXCLUDED_SUFFIXES = (
    "_at",
    "_utc",
    "_timestamp",
    "wall_clock",
    "run_id",
    "schema_version",
)
HASH_EXCLUDED_EXACT = {"id", "created_at", "updated_at"}


def _is_excluded_field(name: str) -> bool:
    """True if ``name`` describes temporal/run metadata, not content."""
    if name in HASH_EXCLUDED_EXACT:
        return True
    return any(name.endswith(suffix) for suffix in HASH_EXCLUDED_SUFFIXES)


def _serialize_value(value: Any) -> Any:
    """Recursively convert a value to JSON-serializable canonical form."""
    # Enums -> their value (stable string).
    if isinstance(value, Enum):
        return value.value
    # Quantity -> value + unit symbol + temporal support.
    if isinstance(value, Quantity):
        return {
            "quantity": value.value,
            "unit": value.unit.symbol,
            "temporal_support": value.temporal_support,
        }
    # Unit -> symbol.
    if isinstance(value, Unit):
        return value.symbol
    # Dataclass instances (AssetId, PortId, Asset, ServicePort, ...).
    if is_dataclass(value):
        return _serialize_dataclass(value)
    # Dicts -> sorted keys for determinism.
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in sorted(value.items())}
    # Lists/tuples -> preserve order.
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_serialize_value(v) for v in value]
    # Primitives.
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    # Fallback: string form.
    return str(value)


def _serialize_dataclass(obj: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for f in fields(obj):
        if _is_excluded_field(f.name):
            continue
        out[f.name] = _serialize_value(getattr(obj, f.name))
    return out


def canonical_dump(obj: Any) -> str:
    """Return a deterministic JSON string for ``obj``.

    Keys are sorted at every level; floats are serialized with enough
    precision to round-trip; whitespace is minimal.
    """
    return json.dumps(
        _serialize_value(obj),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def content_hash(obj: Any) -> str:
    """Return the SHA-256 hex digest of the canonical serialization.

    Two logically-equal model inputs produce the same hash regardless of
    object construction order or wall-clock time.
    """
    return hashlib.sha256(canonical_dump(obj).encode("utf-8")).hexdigest()


def hash_excluded_fields() -> list[str]:
    """Return documented field-name patterns excluded from content hashes.

    These are temporal/run-specific fields that do not describe model
    content, so they are intentionally excluded so that re-running the
    same model yields an identical content hash.
    """
    return sorted(
        set(HASH_EXCLUDED_EXACT) | set(HASH_EXCLUDED_SUFFIXES)
    )
