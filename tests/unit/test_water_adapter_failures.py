"""Failure-path regression tests for adapters/water/water_adapter.py.

These tests cover realistic failure scenarios through the injectable
bounded solver boundary:

* ``step`` raises when WNTR is unavailable or no template was built.
* Solver exceptions, WNTR error status, empty/partial results and NaN
  values never become successful results.
* Invalid pump operating conditions are rejected.
* Disruption and repair overrides have an explicit lifecycle and do not
  pin a coupled pump open after repair.

The injected runner executes in-process for deterministic assertions; the
production default remains the bounded spawn boundary covered separately.
"""

from __future__ import annotations

import os
import warnings
from types import SimpleNamespace
from typing import Any, Callable, Optional

import pandas as pd
import pytest

try:  # optional solver dependency
    import wntr
    import wntr.network
except ImportError:  # pragma: no cover - exercised only without WNTR
    wntr = None

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.water import WaterAdapter
from inframesh.adapters.water.solver_execution import (
    WaterSolverError,
    WaterSolverFailureCategory,
)
from inframesh.domain.port import ConditionLifecycleState


def _net3_path():
    """Return the path to the bundled Net3.inp fixture, or None."""
    if wntr is None:
        return None
    inp = os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )
    return inp if os.path.exists(inp) else None


def _make_result(
    wn: Any,
    macro_step: int,
    *,
    delivered: float = 1.0,
    pressure: float = 20.0,
    error_code: Optional[int] = None,
    index: Optional[list[float]] = None,
) -> Any:
    """Build a structurally valid WNTR-like result for one macro step."""
    names = list(wn.junction_name_list)
    offsets = [macro_step] if index is None else index
    demand = pd.DataFrame(
        {name: [delivered] * len(offsets) for name in names}, index=offsets
    )
    pressure_frame = pd.DataFrame(
        {name: [pressure] * len(offsets) for name in names}, index=offsets
    )
    head_names = list(dict.fromkeys(names + list(wn.tank_name_list)))
    head = pd.DataFrame(
        {name: [pressure + 10.0] * len(offsets) for name in head_names},
        index=offsets,
    )
    return SimpleNamespace(
        error_code=error_code,
        time=list(offsets),
        node={"demand": demand, "pressure": pressure_frame, "head": head},
        link={},
    )


def _runner(factory: Callable[[Any], Any]) -> Callable[[Any], Any]:
    return factory


def _build_adapter(runner: Callable[[Any], Any]) -> WaterAdapter:
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")
    adapter = WaterAdapter(solver_runner=runner)
    adapter.build(wntr.network.WaterNetworkModel(inp))
    adapter.validate()
    return adapter


def _pump_asset_id(adapter):
    """Return the canonical asset id of a pump from the adapter result."""
    for asset in adapter.last_result().assets:
        if asset.asset_type.value == "pump":
            return asset.asset_id
    return None


# ---------------------------------------------------------------------------
# WNTR-unavailable degradation
# ---------------------------------------------------------------------------


def test_step_raises_when_wntr_unavailable(monkeypatch):
    """step() raises AdapterValidationError when WNTR is not installed."""
    adapter = WaterAdapter()
    monkeypatch.setattr(
        "inframesh.adapters.water.water_adapter.WNTR_AVAILABLE", False
    )
    with pytest.raises(AdapterValidationError, match="WNTR is not installed"):
        adapter.step(0.0, 300)


def test_step_raises_when_no_template_built():
    """step() raises AdapterValidationError when no WNTR template was built."""
    adapter = WaterAdapter()
    with pytest.raises(
        AdapterValidationError, match="No WNTR template available"
    ):
        adapter.step(0.0, 300)


def test_invalid_solver_timeout_rejected():
    """A non-positive timeout cannot silently disable the safety boundary."""
    from inframesh.adapters.water import WaterAdapterConfig

    with pytest.raises(ValueError, match="positive"):
        WaterAdapterConfig(solver_timeout_seconds=0.0)


# ---------------------------------------------------------------------------
# WNTR simulation failure and malformed results
# ---------------------------------------------------------------------------


def test_wntr_simulation_failure_propagates():
    """A solver exception is classified and never becomes a successful result."""

    def _failing_runner(_wn):
        raise RuntimeError("Hydraulic solver did not converge")

    adapter = _build_adapter(_failing_runner)
    with pytest.raises(WaterSolverError) as exc_info:
        adapter.step(0.0, 3600)

    assert (
        exc_info.value.category
        is WaterSolverFailureCategory.NON_CONVERGENCE
    )


def test_generic_solver_error_is_not_non_convergence():
    """A generic solver exception keeps its execution-error category."""

    def _failing_runner(_wn):
        raise RuntimeError("malformed network input")

    adapter = _build_adapter(_failing_runner)
    with pytest.raises(WaterSolverError) as exc_info:
        adapter.step(0.0, 3600)

    assert (
        exc_info.value.category
        is WaterSolverFailureCategory.EXECUTION_ERROR
    )


def test_empty_solver_result_is_rejected():
    """A zero-row WNTR result cannot produce a service state."""
    adapter = _build_adapter(
        _runner(lambda wn: _make_result(wn, 3600, index=[]))
    )

    with pytest.raises(AdapterValidationError, match="no hydraulic results"):
        adapter.step(3600.0, 3600)


def test_empty_solver_result_reports_status_and_warnings():
    """WNTR error status and solver warnings survive the boundary."""

    def _warning_runner(wn):
        warnings.warn(
            "Simulation did not converge at time 0.0. "
            "Maximum iterations reached",
            UserWarning,
        )
        return _make_result(wn, 3600, index=[], error_code=0)

    adapter = _build_adapter(_warning_runner)
    with pytest.raises(AdapterValidationError) as excinfo:
        adapter.step(3600.0, 3600)

    message = str(excinfo.value)
    assert "status=error" in message
    assert "Maximum iterations reached" in message
    assert any(
        "Maximum iterations reached" in warning
        for warning in adapter.last_solver_warnings
    )


def test_partial_step_result_is_rejected():
    """A step solved only to its start is not an end-of-step service state."""
    adapter = _build_adapter(
        _runner(lambda wn: _make_result(wn, 3600, index=[0]))
    )

    with pytest.raises(
        AdapterValidationError, match="did not complete the macro step"
    ):
        adapter.step(3600.0, 3600)


def test_non_finite_demand_is_rejected_before_service_scoring():
    """NaN demand must never reach service availability or metrics."""
    adapter = _build_adapter(
        _runner(
            lambda wn: _make_result(wn, 3600, delivered=float("nan"))
        )
    )

    with pytest.raises(AdapterValidationError, match="non-finite|not finite"):
        adapter.step(0.0, 3600)
    assert adapter.service_availability() is None


def test_wntr_error_code_zero_is_rejected_with_populated_results():
    """WNTR code 0 means error even when result tables are populated."""
    adapter = _build_adapter(
        _runner(lambda wn: _make_result(wn, 3600, error_code=0))
    )

    with pytest.raises(AdapterValidationError, match="status=error"):
        adapter.step(0.0, 3600)


# ---------------------------------------------------------------------------
# Invalid pump operating conditions
# ---------------------------------------------------------------------------


def test_apply_operating_conditions_rejects_unknown_pump():
    """apply_operating_conditions raises for unknown pump link."""
    adapter = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))

    from inframesh.domain.ids import AssetId

    decision = SimpleNamespace(enabled=True, reason="test")
    unknown_id = AssetId("wntr:pump:nonexistent")
    with pytest.raises(AdapterValidationError, match="unknown pump"):
        adapter.apply_operating_conditions({unknown_id: decision})


def test_apply_operating_conditions_rejects_non_bool_enabled():
    """apply_operating_conditions raises for non-boolean enabled."""
    adapter = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))

    pump_asset_id = _pump_asset_id(adapter)
    if pump_asset_id is None:
        pytest.skip("No pump asset found in Net3")
    bad_condition = SimpleNamespace(enabled="yes", reason="string not bool")

    with pytest.raises(AdapterValidationError, match="boolean"):
        adapter.apply_operating_conditions({pump_asset_id: bad_condition})


def test_handle_event_unsupported_type_is_noop():
    """handle_event ignores events it does not understand (defensive)."""
    adapter = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))

    event = SimpleNamespace(
        event_type=SimpleNamespace(value="unknown_event"),
        parameters={},
    )
    adapter.handle_event(event)


# ---------------------------------------------------------------------------
# Pump override lifecycle
# ---------------------------------------------------------------------------


def _event(
    event_type: str, link_name: str, event_id: str, simulation_time: float
) -> Any:
    return SimpleNamespace(
        event_id=event_id,
        simulation_time=simulation_time,
        event_type=SimpleNamespace(value=event_type),
        parameters={"element_type": "pump", "element_key": link_name},
    )


def _pump_port_availability(adapter):
    pump_id = _pump_asset_id(adapter)
    for port in adapter.last_result().ports:
        if port.asset_id == pump_id:
            return port.availability
    raise AssertionError("pump port not found")


def test_pump_override_lifecycle_restores_coupling_control():
    """Disruption wins, repair restores one step, then coupling resumes."""
    adapter = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))
    pump_id = _pump_asset_id(adapter)
    link_name = adapter._pump_link_by_asset[pump_id.value]
    enabled = SimpleNamespace(enabled=True, reason="power available")
    disabled = SimpleNamespace(enabled=False, reason="power unavailable")

    adapter.handle_event(
        _event("water_disruption", link_name, "event:outage", 0.0)
    )
    adapter.step(0.0, 3600, {pump_id: enabled})
    assert _pump_port_availability(adapter) == 0.0
    assert (
        adapter._applied_condition_results[0].lifecycle_state
        is ConditionLifecycleState.UNRESOLVED
    )

    adapter.handle_event(
        _event("repair_complete", link_name, "event:repair", 3600.0)
    )
    adapter.step(3600.0, 3600, {pump_id: disabled})
    assert _pump_port_availability(adapter) == 1.0
    assert (
        adapter._applied_condition_results[0].lifecycle_state
        is ConditionLifecycleState.UNRESOLVED
    )

    adapter.step(7200.0, 3600, {pump_id: disabled})
    assert _pump_port_availability(adapter) == 0.0
    assert adapter._pump_overrides.records() == ()


def test_pump_override_checkpoint_preserves_provenance():
    """Checkpoint/restore keeps override provenance and expiry."""
    adapter = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))
    pump_id = _pump_asset_id(adapter)
    link_name = adapter._pump_link_by_asset[pump_id.value]
    adapter.handle_event(
        _event("water_disruption", link_name, "event:outage", 0.0)
    )

    checkpoint = adapter.checkpoint()
    restored = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))
    restored.restore_from_checkpoint(checkpoint)

    assert restored.checkpoint()["pump_overrides"] == checkpoint["pump_overrides"]
    record = restored._pump_overrides.records()[0]
    assert record.provenance == "scenario_event"
    assert record.event_id == "event:outage"


def test_legacy_link_override_checkpoint_is_converted():
    """Old boolean override checkpoints remain loadable with explicit provenance."""
    adapter = _build_adapter(_runner(lambda wn: _make_result(wn, 3600)))
    legacy = adapter.checkpoint()
    legacy.pop("pump_overrides")
    legacy["link_overrides"] = {"335": False}

    adapter.restore_from_checkpoint(legacy)

    assert adapter._link_enabled("335") is False
    record = adapter._pump_overrides.records()[0]
    assert record.provenance == "legacy_checkpoint"
