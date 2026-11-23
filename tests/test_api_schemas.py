"""Focused tests for shared API schema foundation (Prompt 5B Step 1)."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from inframesh.api.schemas import (
    ErrorDetail,
    ErrorResponse,
    FiniteFloat,
    InfraMeshBaseModel,
)


class SampleModel(InfraMeshBaseModel):
    value: FiniteFloat
    label: str | None = None


def test_schema_imports_and_basic_model() -> None:
    m = SampleModel(value=1.25, label="ok")
    assert m.value == 1.25
    assert m.label == "ok"


def test_finite_float_rejects_nan() -> None:
    with pytest.raises(ValidationError):
        SampleModel(value=float("nan"))


def test_finite_float_rejects_inf() -> None:
    with pytest.raises(ValidationError):
        SampleModel(value=float("inf"))
    with pytest.raises(ValidationError):
        SampleModel(value=float("-inf"))


def test_finite_float_rejects_bool() -> None:
    with pytest.raises(ValidationError):
        SampleModel(value=True)  # type: ignore[arg-type]


def test_error_response_allows_string_detail() -> None:
    err = ErrorResponse(detail="Not found")
    assert err.detail == "Not found"


def test_error_response_allows_structured_detail() -> None:
    err = ErrorResponse(detail={"error": "bad", "run_id": "run:1"})
    assert isinstance(err.detail, dict)
    assert err.detail["run_id"] == "run:1"


def test_error_detail_optional_fields() -> None:
    d = ErrorDetail()
    assert d.code is None
    assert d.message is None
    assert d.details is None
