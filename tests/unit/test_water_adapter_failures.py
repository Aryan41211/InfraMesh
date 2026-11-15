"""Failure-path regression tests for adapters/water/water_adapter.py.

These tests cover realistic failure scenarios:

* ``step`` raises when WNTR is unavailable.
* ``step`` raises when no WNTR template was built.
* WNTR simulation failure (``run_sim`` raises) propagates as an
  ``AdapterValidationError`` and never becomes a successful result.
* Invalid pump operating conditions (unknown pump link, non-boolean
  enabled) are recorded as rejected/unresolved and never become
  solver-verified.
* ``apply_operating_conditions`` rejects conditions that do not satisfy
  the OperatingCondition protocol.

These tests do not change solver behaviour; they verify that failures are
reported accurately and never silently become successful results.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

try:  # optional solver dependency
    import wntr
    import wntr.network
except ImportError:  # pragma: no cover - exercised only without WNTR
    wntr = None

from inframesh.adapters.base import AdapterValidationError
from inframesh.adapters.water import WaterAdapter


def _net3_path():
    """Return the path to the bundled Net3.inp fixture, or None."""
    if wntr is None:
        return None
    inp = os.path.join(
        os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp"
    )
    return inp if os.path.exists(inp) else None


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


# ---------------------------------------------------------------------------
# WNTR simulation failure
# ---------------------------------------------------------------------------


def test_wntr_simulation_failure_propagates(monkeypatch):
    """A WNTR run_sim() exception propagates as AdapterValidationError, never success."""
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    # Mock WNTRSimulator.run_sim to raise, simulating a hydraulic failure.
    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    monkeypatch.setattr(
        "inframesh.adapters.water.water_adapter.wntr.sim.WNTRSimulator",
        _FailingSim,
    )

    with pytest.raises(
        AdapterValidationError, match="WNTR simulation failed"
    ):
        adapter.step(0.0, 3600)


def test_empty_solver_result_is_rejected(monkeypatch):
    """A zero-row WNTR result is rejected instead of crashing on iloc[-1].

    WNTR can return a result object with no rows when the implied hydraulic
    state is unsolvable (observed on KY4 after a 24 h pump outage when the
    pump is restored). The adapter must report that as a validation error
    naming the timestep, not as an opaque pandas IndexError.
    """
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    import pandas as pd

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    class _EmptyResultSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            empty = pd.DataFrame()
            return SimpleNamespace(
                error_code=0,
                node={"demand": empty, "head": empty, "pressure": empty},
                link={"flowrate": empty, "setting": empty},
            )

    monkeypatch.setattr(
        "inframesh.adapters.water.water_adapter.wntr.sim.WNTRSimulator",
        _EmptyResultSim,
    )

    with pytest.raises(
        AdapterValidationError, match="no hydraulic results"
    ):
        adapter.step(3600.0, 3600)


def test_empty_solver_result_reports_status_and_warnings(monkeypatch):
    """Zero-row diagnostics name the WNTR status and keep solver warnings.

    ``ResultsStatus.error`` is 0, so a message that only prints
    ``error_code=0`` reads as success. The diagnostic must name the
    status, and the solver's own non-convergence warning must be kept as
    evidence instead of being dropped.
    """
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    import warnings

    import pandas as pd

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    class _EmptyResultWithWarningSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            warnings.warn(
                "Simulation did not converge at time 0.0. "
                "Maximum iterations reached",
                UserWarning,
            )
            empty = pd.DataFrame()
            return SimpleNamespace(
                error_code=0,
                node={"demand": empty, "head": empty, "pressure": empty},
                link={"flowrate": empty, "setting": empty},
            )

    monkeypatch.setattr(
        "inframesh.adapters.water.water_adapter.wntr.sim.WNTRSimulator",
        _EmptyResultWithWarningSim,
    )

    with pytest.raises(AdapterValidationError) as excinfo:
        adapter.step(3600.0, 3600)

    message = str(excinfo.value)
    assert "status=error" in message
    assert "Maximum iterations reached" in message
    assert any(
        "Maximum iterations reached" in warning
        for warning in adapter.last_solver_warnings
    )


def test_partial_step_result_is_rejected(monkeypatch):
    """A step solved only to its start is not an end-of-step service state.

    WNTR stops at the failing timestep and returns the rows solved before
    it. For a one-step run that is the t=0 row: the start, not the end, of
    the macro step. Accepting it would carry a stale tank state forward
    and score demand that was never solved at the end of the step.
    """
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    import pandas as pd

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    class _PartialStepSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            row = pd.DataFrame(
                {"j": [0.0]}, index=[0]
            )
            return SimpleNamespace(
                error_code=0,
                time=[0],
                node={"demand": row, "head": row, "pressure": row},
                link={"flowrate": row, "setting": row},
            )

    monkeypatch.setattr(
        "inframesh.adapters.water.water_adapter.wntr.sim.WNTRSimulator",
        _PartialStepSim,
    )

    with pytest.raises(
        AdapterValidationError, match="did not complete the macro step"
    ):
        adapter.step(3600.0, 3600)


def test_short_result_without_error_code_is_also_rejected(monkeypatch):
    """A short result is rejected even when WNTR left error_code unset."""
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    import pandas as pd

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    class _ShortStepSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            row = pd.DataFrame({"j": [0.0]}, index=[0])
            return SimpleNamespace(
                error_code=None,
                time=[0],
                node={"demand": row, "head": row, "pressure": row},
                link={"flowrate": row, "setting": row},
            )

    monkeypatch.setattr(
        "inframesh.adapters.water.water_adapter.wntr.sim.WNTRSimulator",
        _ShortStepSim,
    )

    with pytest.raises(
        AdapterValidationError, match="did not complete the macro step"
    ):
        adapter.step(3600.0, 3600)


# ---------------------------------------------------------------------------
# Invalid pump operating conditions
# ---------------------------------------------------------------------------


def _pump_asset_id(adapter):
    """Return the canonical asset id of a pump from the adapter result, or None."""
    for a in adapter.last_result().assets:
        if a.asset_type.value == "pump":
            return a.asset_id
    return None


def test_apply_operating_conditions_rejects_unknown_pump():
    """apply_operating_conditions raises for unknown pump link."""
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    from inframesh.domain.ids import AssetId

    # Condition targets an unknown pump asset id.
    decision = SimpleNamespace(enabled=True, reason="test")
    unknown_id = AssetId("wntr:pump:nonexistent")
    with pytest.raises(AdapterValidationError, match="unknown pump"):
        adapter.apply_operating_conditions({unknown_id: decision})


def test_apply_operating_conditions_rejects_non_bool_enabled():
    """apply_operating_conditions raises for non-boolean enabled."""
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    pump_asset_id = _pump_asset_id(adapter)
    if pump_asset_id is None:
        pytest.skip("No pump asset found in Net3")

    bad_condition = SimpleNamespace(enabled="yes", reason="string not bool")

    # Non-boolean enabled is rejected by the water adapter.
    with pytest.raises(AdapterValidationError, match="boolean"):
        adapter.apply_operating_conditions({pump_asset_id: bad_condition})


def test_handle_event_unsupported_type_is_noop():
    """handle_event ignores events it does not understand (defensive)."""
    inp = _net3_path()
    if inp is None:
        pytest.skip("Net3.inp not available (WNTR not installed or fixture missing)")

    adapter = WaterAdapter()
    wn = wntr.network.WaterNetworkModel(inp)
    adapter.build(wn)
    adapter.validate()

    event = SimpleNamespace(
        event_type=SimpleNamespace(value="unknown_event"),
        parameters={},
    )
    # Should not raise.
    adapter.handle_event(event)
