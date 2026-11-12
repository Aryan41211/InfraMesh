"""Canonical serialization and deterministic content hashing.

Design rules (architecture/data_model.md; reproducibility requirement):

* Model/run inputs are serialized to a deterministic, canonical form so
  that identical inputs always produce identical bytes.
* Content hash is SHA-256 of the canonical serialization.
* Four hash domains are provided, each with an explicit field-exclusion
  set (not blanket suffix patterns):
  - model_hash:   model content (includes schema_version; excludes object
                  identity fields id/created_at/updated_at).
  - scenario_hash: scenario configuration (excludes created_at/updated_at).
  - run_hash:     run configuration (excludes run execution metadata:
                  run_id, wall-clock times, status, error_class).
  - result_hash:  simulation results (excludes run_id, computed_at,
                  wall_clock).
* schema_version is part of model content and is INCLUDED in model_hash.
* NaN and infinite float values are rejected (never silently serialized).
* No silent unit conversion; units serialize to their symbol.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, Optional

from .units import Quantity, Unit


# ---------------------------------------------------------------------------
# Explicit field-exclusion sets per hash domain.
# These describe *when* or *which run* produced data, not *what* the
# model content is. They are explicit field names, not blanket suffix
# patterns.
# ---------------------------------------------------------------------------

# Default exclusion set for the legacy content_hash() function.
# schema_version is excluded here to preserve existing behaviour: two
# assets that differ only in schema_version have the same content hash.
# run_id is an identity field, not content, so it is excluded.
CONTENT_HASH_DEFAULT_EXCLUDED_FIELDS: set[str] = {
    "id",
    "run_id",
    "created_at",
    "updated_at",
    "schema_version",
}

# model_hash() uses a smaller exclusion set so that schema_version IS part
# of the model identity: a schema-version change produces a different hash.
# run_id is an identity field, not content, so it is excluded.
MODEL_HASH_EXCLUDED_FIELDS: set[str] = {
    "id",
    "run_id",
    "created_at",
    "updated_at",
}

SCENARIO_HASH_EXCLUDED_FIELDS: set[str] = {
    "created_at",
    "updated_at",
}

RUN_HASH_EXCLUDED_FIELDS: set[str] = {
    "run_id",
    "wall_clock_start",
    "wall_clock_end",
    "status",
    "error_class",
    "artefact_manifest",
}

RESULT_HASH_EXCLUDED_FIELDS: set[str] = {
    "run_id",
    "computed_at",
    "wall_clock",
}


def _is_excluded_field(name: str, excluded: Optional[set[str]]) -> bool:
    """True if ``name`` is in the explicit exclusion set for this hash domain."""
    return excluded is not None and name in excluded


def _reject_invalid_float(value: Any, field_name: str = "<value>") -> None:
    """Raise ValueError if ``value`` is NaN or infinite."""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        raise ValueError(
            f"Invalid numeric value in {field_name}: {value!r} "
            "(NaN and infinite values are not serializable)"
        )


def _serialize_value(value: Any, excluded: Optional[set[str]] = None) -> Any:
    """Recursively convert a value to JSON-serializable canonical form.

    NaN and infinite floats are rejected. Enums serialize to their value;
    Quantities to {quantity, unit, temporal_support}; Units to symbol;
    dataclasses recursively (honouring ``excluded``); dicts with sorted
    keys; lists/tuples/sets preserve order.
    """
    # Enums -> their value (stable string).
    if isinstance(value, Enum):
        return value.value
    # Quantity -> value + unit symbol + temporal support.
    if isinstance(value, Quantity):
        _reject_invalid_float(value.value, "Quantity.value")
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
        return _serialize_dataclass(value, excluded)
    # Mappings (dict, MappingProxyType) -> sorted keys for determinism.
    if isinstance(value, Mapping):
        return {k: _serialize_value(v, excluded) for k, v in sorted(value.items())}
    # Lists/tuples -> preserve order.
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_serialize_value(v, excluded) for v in value]
    # Primitives: validate floats, pass others through.
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        _reject_invalid_float(value)
        return value
    # Fallback: string form.
    return str(value)


def _serialize_dataclass(obj: Any, excluded: Optional[set[str]] = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for f in fields(obj):
        if _is_excluded_field(f.name, excluded):
            continue
        out[f.name] = _serialize_value(getattr(obj, f.name), excluded)
    return out


def canonical_dump(obj: Any, excluded: Optional[set[str]] = None) -> str:
    """Return a deterministic JSON string for ``obj``.

    Keys are sorted at every level; floats are serialized with enough
    precision to round-trip; whitespace is minimal. ``excluded`` is an
    optional set of field names to omit from dataclass serialization;
    defaults to the legacy content-hash exclusion set (object identity
    fields plus schema_version) so that canonical_dump is stable across
    schema-version changes unless a different exclusion set is supplied.

    Raises ValueError if any float value is NaN or infinite.
    """
    effective_excluded = (
        CONTENT_HASH_DEFAULT_EXCLUDED_FIELDS if excluded is None else excluded
    )
    return json.dumps(
        _serialize_value(obj, effective_excluded),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def content_hash(obj: Any, excluded: Optional[set[str]] = None) -> str:
    """Return the SHA-256 hex digest of the canonical serialization.

    Two logically-equal model inputs produce the same hash regardless of
    object construction order or wall-clock time. By default excludes
    object identity and schema-version fields (legacy behaviour); pass
    ``excluded`` to override. Use ``model_hash()`` when schema_version
    must be part of the hash identity.
    """
    effective_excluded = (
        CONTENT_HASH_DEFAULT_EXCLUDED_FIELDS if excluded is None else excluded
    )
    return hashlib.sha256(
        canonical_dump(obj, effective_excluded).encode("utf-8")
    ).hexdigest()


def model_hash(obj: Any) -> str:
    """Hash of model content.

    Includes ``schema_version`` (part of model identity). Excludes object
    identity fields (id, created_at, updated_at). Two models with the same
    content and schema version hash identically; a schema-version change
    produces a different hash.
    """
    return content_hash(obj, MODEL_HASH_EXCLUDED_FIELDS)


def scenario_hash(obj: Any) -> str:
    """Hash of scenario configuration.

    Excludes created_at/updated_at (timestamps, not scenario content).
    """
    return content_hash(obj, SCENARIO_HASH_EXCLUDED_FIELDS)


def run_hash(obj: Any) -> str:
    """Hash of run configuration.

    Excludes run execution metadata (run_id, wall-clock times, status,
    error_class, artefact_manifest) so the same run configuration hashes
    identically across executions.
    """
    return content_hash(obj, RUN_HASH_EXCLUDED_FIELDS)


def result_hash(obj: Any) -> str:
    """Hash of simulation results.

    Excludes run_id, computed_at, wall_clock (run metadata, not result
    content). Includes simulation time and output values.
    """
    return content_hash(obj, RESULT_HASH_EXCLUDED_FIELDS)


def hash_excluded_fields() -> list[str]:
    """Return documented field-name patterns excluded from content hashes.

    Legacy helper. Returns the explicit model-hash exclusion set. New code
    should use the per-domain functions (model_hash, scenario_hash,
    run_hash, result_hash) instead of relying on blanket suffix patterns.
    """
    return sorted(MODEL_HASH_EXCLUDED_FIELDS)
