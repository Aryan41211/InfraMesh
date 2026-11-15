"""Failure-path regression tests for adapters/power/power_adapter.py.

These tests cover realistic failure scenarios:

* ``step`` raises when pandapower is unavailable.
* ``step`` raises when no network has been built.
* ``run_power_flow`` raises when pandapower is unavailable.
* Power-flow convergence failure (``pp.runpp`` raises) propagates as an
  ``AdapterValidationError`` and never becomes a successful result.
* Invalid operating conditions are recorded as rejected (the power adapter
  uses the base class contract which does not raise).
* Unsupported event types are ignored defensively.

These tests do not change solver behaviour; they verify that failures are
reported accurately and never silently become successful results.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

try:  # optional solver dependency
    import pandapower as pp
except ImportError:  # pragma: no cover - exercised only without pandapower
    pp = None

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.power import PowerAdapter, PowerAdapterConfig
from inframesh.domain.port import ConditionLifecycleState


# ---------------------------------------------------------------------------
# Pandapower-unavailable degradation
# ---------------------------------------------------------------------------


def test_step_raises_when_pandapower_unavailable(monkeypatch):
    """step() raises AdapterValidationError when pandapower is not installed."""
    adapter = PowerAdapter()
    monkeypatch.setattr(
        "inframesh.adapters.power.power_adapter.PANDAPOWER_AVAILABLE", False
    )
    with pytest.raises(AdapterValidationError, match="pandapower is not installed"):
        adapter.step(0.0, 300)


def test_step_raises_when_no_network_built():
    """step() raises AdapterValidationError when no pandapower network was built."""
    adapter = PowerAdapter()
    with pytest.raises(
        AdapterValidationError, match="No pandapower network available"
    ):
        adapter.step(0.0, 300)


def test_run_power_flow_raises_when_pandapower_unavailable(monkeypatch):
    """run_power_flow() raises AdapterValidationError when pandapower is unavailable."""
    adapter = PowerAdapter()
    monkeypatch.setattr(
        "inframesh.adapters.power.power_adapter.PANDAPOWER_AVAILABLE", False
    )
    # The availability check happens before pp.runpp, so the net value is
    # irrelevant here.
    with pytest.raises(AdapterValidationError, match="pandapower is not installed"):
        adapter.run_power_flow(None)


# ---------------------------------------------------------------------------
# Power-flow convergence failure
# ---------------------------------------------------------------------------


def test_power_flow_convergence_failure_propagates(monkeypatch):
    """A pp.runpp() exception propagates as AdapterValidationError, never success."""
    adapter = PowerAdapter()

    # Build a real pandapower network so _last_net is not None.
    net = pp.networks.case30()
    adapter.build(net)

    # Mock pp.runpp to raise, simulating a convergence failure.
    def _failing_runpp(*args, **kwargs):
        raise RuntimeError("Newton-Raphson did not converge")

    monkeypatch.setattr(pp, "runpp", _failing_runpp)

    with pytest.raises(
        AdapterValidationError, match="pandapower power flow failed"
    ):
        adapter.step(0.0, 300)


# ---------------------------------------------------------------------------
# Invalid operating conditions (base class records rejected, does not raise)
# ---------------------------------------------------------------------------


def test_apply_operating_conditions_records_rejected_for_missing_enabled():
    """apply_operating_conditions records a rejected result for missing enabled."""
    adapter = PowerAdapter()
    adapter.build()

    # A condition missing the ``enabled`` attribute.
    bad_condition = SimpleNamespace(reason="no enabled attribute")

    # The base class records rejected but does not raise.
    adapter.apply_operating_conditions({"asset:power:bus_a": bad_condition})

    results = adapter.applied_condition_results
    assert len(results) == 1
    assert results[0].lifecycle_state == ConditionLifecycleState.REJECTED
    assert "OperatingCondition" in (results[0].failure_reason or "")


def test_apply_operating_conditions_passes_protocol_for_non_bool_enabled():
    """apply_operating_conditions passes protocol check for non-bool enabled.

    The OperatingCondition protocol (runtime_checkable) only checks for the
    *presence* of ``enabled`` and ``reason`` attributes, not their types.
    So a condition with a non-boolean ``enabled`` passes the protocol check
    at the adapter boundary; type validation happens elsewhere if at all.
    """
    adapter = PowerAdapter()
    adapter.build()

    bad_condition = SimpleNamespace(enabled="yes", reason="string not bool")

    # Passes the protocol check (has both attributes), no rejection recorded.
    adapter.apply_operating_conditions({"asset:power:bus_a": bad_condition})

    results = adapter.applied_condition_results
    assert len(results) == 0


def test_handle_event_unsupported_type_is_noop():
    """handle_event ignores events it does not understand (defensive)."""
    adapter = PowerAdapter()
    adapter.build()

    event = SimpleNamespace(
        event_type=SimpleNamespace(value="unknown_event"),
        parameters={},
    )
    # Should not raise.
    adapter.handle_event(event)
