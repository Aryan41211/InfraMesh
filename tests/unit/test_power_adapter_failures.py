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

import time
from types import SimpleNamespace

import pandas as pd
import pytest

try:  # optional solver dependency
    import pandapower as pp
except ImportError:  # pragma: no cover - exercised only without pandapower
    pp = None

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.power.power_adapter import PowerSolverError
from inframesh.domain.port import ConditionLifecycleState

_SOLVER_BOUNDARY = "inframesh.adapters.power.power_adapter.run_solver_in_subprocess"


_DEFAULT_OPTIONS = object()


def _fake_solved_net(
    *, converged: bool = True, options: object = _DEFAULT_OPTIONS
):
    """Return a tiny solved-network stub with all assessed fields present."""
    return SimpleNamespace(
        converged=converged,
        _options=({"iterations": 3} if options is _DEFAULT_OPTIONS else options),
        res_bus=pd.DataFrame({"vm_pu": [1.0, 1.02]}),
        res_line=pd.DataFrame(),
        res_trafo=pd.DataFrame(),
        res_gen=pd.DataFrame({"p_mw": [10.0]}),
        res_ext_grid=pd.DataFrame(),
        load=pd.DataFrame({"p_mw": [10.0]}),
        line=pd.DataFrame(),
        gen=pd.DataFrame(),
    )


def _adapter_with_net(net):
    adapter = PowerAdapter()
    adapter._last_net = net
    return adapter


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


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_power_flow_convergence_failure_propagates(monkeypatch):
    """A solver exception at the isolated boundary never becomes success."""
    adapter = _adapter_with_net(object())

    def _failing_boundary(func, net, timeout):
        raise RuntimeError("Newton-Raphson did not converge")

    # pp.runpp executes in the child process, so patching pp.runpp in this
    # process cannot affect step(). Patch the injectable boundary itself.
    monkeypatch.setattr(_SOLVER_BOUNDARY, _failing_boundary)

    with pytest.raises(
        PowerSolverError, match="pandapower power flow failed"
    ) as excinfo:
        adapter.step(0.0, 300)
    assert excinfo.value.category == "solver_failed"


# ---------------------------------------------------------------------------
# Verified convergence gates and typed result failures
# ---------------------------------------------------------------------------


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_step_rejects_silent_non_convergence(monkeypatch):
    """converged=False in a returned result is not healthy service."""
    adapter = _adapter_with_net(_fake_solved_net(converged=False))
    monkeypatch.setattr(
        _SOLVER_BOUNDARY, lambda func, net, timeout: net
    )

    with pytest.raises(
        PowerSolverError, match="result not verified"
    ) as excinfo:
        adapter.step(0.0, 300)

    assert excinfo.value.category == "non_convergence"
    assert adapter.service_availability() is None
    assert adapter.get_power_flow_assessment().result_verified is False


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_step_rejects_none_solver_options(monkeypatch):
    """``_options=None`` means no trustworthy solve, even if converged is true."""
    adapter = _adapter_with_net(_fake_solved_net(options=None))
    monkeypatch.setattr(
        _SOLVER_BOUNDARY, lambda func, net, timeout: net
    )

    with pytest.raises(PowerSolverError) as excinfo:
        adapter.step(0.0, 300)

    assert excinfo.value.category == "invalid_result"
    assert "solver_options_unavailable" in str(excinfo.value)


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_step_records_partial_nan_bus_voltage_as_deenergized(monkeypatch):
    """An islanded bus with NaN voltage scores zero, not a failed solve."""
    net = _fake_solved_net()
    net.res_bus.loc[1, "vm_pu"] = float("nan")
    adapter = _adapter_with_net(net)
    monkeypatch.setattr(
        _SOLVER_BOUNDARY, lambda func, net, timeout: net
    )

    adapter.step(0.0, 300)

    assessment = adapter.get_power_flow_assessment()
    assert assessment is not None
    assert assessment.result_verified is True
    assert assessment.deenergized_buses == [1]
    assert assessment.max_voltage_pu == pytest.approx(1.0)


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_step_rejects_all_non_finite_bus_voltage(monkeypatch):
    """A result with no finite bus voltage cannot support service scoring."""
    net = _fake_solved_net()
    net.res_bus.loc[:, "vm_pu"] = float("nan")
    adapter = _adapter_with_net(net)
    monkeypatch.setattr(
        _SOLVER_BOUNDARY, lambda func, net, timeout: net
    )

    with pytest.raises(PowerSolverError) as excinfo:
        adapter.step(0.0, 300)

    assert excinfo.value.category == "invalid_result"
    assert "non_finite_bus_voltage" in str(excinfo.value)


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_step_rejects_infinite_bus_voltage(monkeypatch):
    """Infinity is malformed solver output, not a de-energized bus."""
    net = _fake_solved_net()
    net.res_bus.loc[1, "vm_pu"] = float("inf")
    adapter = _adapter_with_net(net)
    monkeypatch.setattr(
        _SOLVER_BOUNDARY, lambda func, net, timeout: net
    )

    with pytest.raises(PowerSolverError) as excinfo:
        adapter.step(0.0, 300)

    assert excinfo.value.category == "invalid_result"
    assert "non_finite_bus_voltage" in str(excinfo.value)


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_step_records_time_and_advances_adapter_clock(monkeypatch):
    """A verified step records wall-clock duration and coordinator time."""
    adapter = _adapter_with_net(_fake_solved_net())

    def _slow_boundary(func, net, timeout):
        time.sleep(0.01)
        return net

    monkeypatch.setattr(_SOLVER_BOUNDARY, _slow_boundary)
    result = adapter.step(600.0, 300)

    assert result is adapter.last_result()
    assert adapter.simulation_time == 600.0
    assert adapter.timestep == 2
    assessment = adapter.get_power_flow_assessment()
    assert assessment.result_verified is True
    assert assessment.step_duration_seconds >= 0.01


@pytest.mark.skipif(pp is None, reason="pandapower not installed")
def test_run_power_flow_rejects_malformed_result(monkeypatch):
    """run_power_flow also fails closed on a malformed solver result."""
    net = _fake_solved_net(options=None)
    monkeypatch.setattr(pp, "runpp", lambda solved_net: None)

    with pytest.raises(PowerSolverError) as excinfo:
        PowerAdapter().run_power_flow(net)

    assert excinfo.value.category == "invalid_result"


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
