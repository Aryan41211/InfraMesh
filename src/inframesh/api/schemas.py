"""Shared Pydantic schemas for InfraMesh API (Prompt 5B foundation).

This module centralizes reusable API contract types. It is intentionally small:
only components that are genuinely reusable across endpoint groups belong here.

Design notes:
- Pydantic v2 (project pins pydantic>=2.13 in practice via environment).
- Do not force a single error response shape onto all endpoints yet; existing
  routes return a mix of string ``detail`` values and structured objects in
  some simulation paths. Error unification is handled per-endpoint migration.
- Prefer backward-compatible, additive changes when migrating routes later.

Simulation-run contract conflict (documented for Step 1, do not fix here):
- Frontend (``frontend/src/services/api.ts``) posts JSON body to
  ``POST /api/v1/simulations/run``.
- Backend (``src/inframesh/api/routes/simulations.py``) currently reads query
  parameters (``horizon_seconds``, ``macro_step_seconds``, ``seed``).
- Existing API tests (``tests/test_api.py``) call the endpoint with query params.
Any future migration must reconcile all three consistently and document the
preferred JSON-body contract.
"""

from __future__ import annotations

import math
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field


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
