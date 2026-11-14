"""Tests for adapters/base.py: the canonical adapter interface contract.

These tests verify that the adapter base class defines a stable contract
that all domain adapters (power, water, transport) must implement. They
are adapter-independent: no pandapower, WNTR or NetworkX imports.
"""

from __future__ import annotations

import pytest

from inframesh.adapters.base import (
    AdapterResult,
    AdapterStatus,
    AdapterValidationError,
    BaseAdapter,
)


class ConcreteAdapter(BaseAdapter):
    """Minimal concrete adapter for testing the base contract."""

    @property
    def solver_name(self) -> str:
        return "test-solver"

    @property
    def domain(self):
        from inframesh.domain.asset import AssetDomain

        return AssetDomain.POWER

    def _build_impl(self, solver_input=None):
        return AdapterResult(status=AdapterStatus.READY)

    def validate(self):
        self.status = AdapterStatus.VALIDATED
        return True


def test_base_adapter_cannot_be_instantiated_directly():
    """BaseAdapter is abstract: build/validate/solver_name/domain raise."""
    with pytest.raises(NotImplementedError):
        BaseAdapter().solver_name


def test_base_adapter_status_defaults_to_not_ready():
    """A new adapter starts in NOT_READY status."""
    adapter = ConcreteAdapter()
    assert adapter.status == AdapterStatus.NOT_READY


def test_base_adapter_build_sets_ready():
    """After build(), the adapter is in READY status."""
    adapter = ConcreteAdapter()
    result = adapter.build()
    assert adapter.status == AdapterStatus.READY
    assert result.status == AdapterStatus.READY


def test_base_adapter_validate_sets_validated():
    """After validate(), the adapter is in VALIDATED status."""
    adapter = ConcreteAdapter()
    assert adapter.validate() is True
    assert adapter.status == AdapterStatus.VALIDATED


def test_base_adapter_is_ready_after_validation():
    """is_ready() returns True only after build/validate."""
    adapter = ConcreteAdapter()
    assert adapter.is_ready() is False
    adapter.build()
    assert adapter.is_ready() is True


def test_base_adapter_config_hash_none_when_empty():
    """config_hash() returns None when no config is set."""
    adapter = ConcreteAdapter()
    assert adapter.config_hash() is None


def test_base_adapter_config_hash_deterministic():
    """config_hash() is deterministic for the same config."""
    adapter1 = ConcreteAdapter(config={"macro_step": 60, "solver": "pandapower"})
    adapter2 = ConcreteAdapter(config={"macro_step": 60, "solver": "pandapower"})
    h1 = adapter1.config_hash()
    h2 = adapter2.config_hash()
    assert h1 is not None
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_adapter_result_defaults():
    """AdapterResult has sensible defaults."""
    result = AdapterResult(status=AdapterStatus.NOT_READY)
    assert result.assets == []
    assert result.ports == []
    assert result.dependencies == []
    assert result.topology is None
    assert result.errors == []
    assert result.warnings == []
    assert result.config_hash is None
    assert result.solver_version is None
    assert result.solver_name is None


def test_adapter_validation_error_is_exception():
    """AdapterValidationError is a proper exception."""
    err = AdapterValidationError("adapter failed validation")
    assert str(err) == "adapter failed validation"
    assert isinstance(err, Exception)
