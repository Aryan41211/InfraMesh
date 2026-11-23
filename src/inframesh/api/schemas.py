"""Shared Pydantic schemas for InfraMesh API (Prompt 5B foundation).

This module centralizes reusable API contract types. It is intentionally small:
only components that are genuinely reusable across endpoint groups belong here.

Design notes:
- Pydantic v2 (project pins pydantic>=2.13 in practice via environment).
- Do not force a single error response shape onto all endpoints yet; existing
  routes return a mix of string ``detail`` values and structured objects in
  some simulation paths. Error unification is handled per-endpoint migration.
- Prefer backward-compatible, additive changes when migrating routes later.
"""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from inframesh.domain.asset import AssetDomain, AssetStatus, AssetType
from inframesh.domain.provenance import Provenance
from inframesh.scenarios.scenario import EventType


def _reject_bool(v: Any) -> Any:
    if isinstance(v, bool):
        raise ValueError("boolean values are not allowed for numeric fields")
    return v


def _validate_finite_number(value: Any) -> float:
    """Reject NaN and infinity for finite numeric API fields."""
    value = _reject_bool(value)
    if isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
    if not isinstance(value, (int, float)):
        raise ValueError("value must be a number")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError("value must be a finite number (not NaN or infinity)")
    return f


FiniteFloat = Annotated[float, BeforeValidator(_reject_bool), AfterValidator(_validate_finite_number)]


class InfraMeshBaseModel(BaseModel):
    """Base model with JSON-friendly serialization defaults."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ErrorDetail(InfraMeshBaseModel):
    """Optional structured error detail.

    Kept flexible to avoid breaking existing clients that expect string
    ``detail`` in FastAPI ``HTTPException`` responses.
    """

    code: str | None = None
    message: str | None = None
    details: Any | None = None


class ErrorResponse(InfraMeshBaseModel):
    """Common error response envelope shape (for documentation/OpenAPI alignment).

    Runtime behavior is not changed by defining this model here; routes continue
    to raise ``HTTPException`` with their current ``detail`` formats until
    migrated.
    """

    detail: str | ErrorDetail | list[Any] | dict[str, Any]


# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------


class AssetCreateRequest(InfraMeshBaseModel):
    """Request body for creating an asset.

    ``properties`` accepts domain-specific keys validated by the domain layer.
    Numeric values inside ``properties`` must be finite when provided as JSON
    numbers (NaN/Infinity are not valid JSON). Pydantic may coerce ints to
    floats for float-typed domain fields; booleans are rejected for numeric
    domain fields by the domain validators.
    """

    asset_id: str = Field(..., min_length=1, description="Stable asset identifier (non-empty).")
    domain: AssetDomain
    asset_type: AssetType
    label: str = Field(..., min_length=1, description="Human-readable label (non-empty).")
    status: AssetStatus = AssetStatus.ACTIVE
    provenance: Provenance = Provenance.ASSUMED
    properties: dict[str, Any] = Field(default_factory=dict)


class AssetResponse(InfraMeshBaseModel):
    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus
    provenance: Provenance
    properties: dict[str, Any] | None = None


class AssetSummaryResponse(InfraMeshBaseModel):
    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus
    provenance: Provenance


class MapAssetResponse(InfraMeshBaseModel):
    """Map-ready asset view with optional WGS 84 point coordinates."""

    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus
    provenance: Provenance
    latitude: float | None = None
    longitude: float | None = None
    crs: Literal["EPSG:4326"] | None = None


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------


class ScenarioEventCreateRequest(InfraMeshBaseModel):
    """Request body for adding an event to a scenario.

    ``simulation_time`` is simulation time in seconds (non-negative, finite).
    """

    event_id: str = Field(..., min_length=1)
    simulation_time: FiniteFloat = Field(..., ge=0.0, description="Simulation time in seconds (>= 0).")
    event_type: EventType
    target_asset_id: str = Field(..., min_length=1)
    target_port_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    provenance: Provenance = Provenance.ASSUMED


class ScenarioCreateRequest(InfraMeshBaseModel):
    """Request body for creating a scenario.

    ``horizon_seconds`` and ``macro_step_seconds`` are simulation durations in
    seconds. ``seed`` is an optional deterministic seed for stochastic behavior.
    """

    scenario_id: str = Field(..., min_length=1)
    version: str = Field(default="1.0", min_length=1)
    title: str = Field(..., min_length=1)
    description: str = ""
    events: list[ScenarioEventCreateRequest] = Field(default_factory=list)
    horizon_seconds: FiniteFloat = Field(default=3600.0, ge=0.0)
    macro_step_seconds: FiniteFloat = Field(default=300.0, gt=0.0)
    seed: int | None = None
    provenance: Provenance = Provenance.ASSUMED


class ScenarioSummaryResponse(InfraMeshBaseModel):
    scenario_id: str
    version: str
    title: str
    description: str
    event_count: int
    horizon_seconds: float


class ScenarioEventResponse(InfraMeshBaseModel):
    event_id: str
    simulation_time: float
    event_type: EventType
    target_asset_id: str
    target_port_id: str | None = None
    parameters: dict[str, Any]
    provenance: Provenance


class ScenarioDetailResponse(InfraMeshBaseModel):
    scenario_id: str
    version: str
    title: str
    description: str
    events: list[ScenarioEventResponse]
    horizon_seconds: float


class ScenarioCreateResponse(InfraMeshBaseModel):
    scenario_id: str
    version: str
    title: str


class ScenarioEventCreateResponse(InfraMeshBaseModel):
    event_id: str


class ScenarioRunResponse(InfraMeshBaseModel):
    scenario_id: str
    run_mode: str
    simulation_end_time: float
    port_availabilities: dict[str, float]
    service_deficits: dict[str, float]
    cumulative_deficit: float
    events_processed: int
    run_hash: str
