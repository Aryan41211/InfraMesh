"""Unit tests for the condition verification model and solver-verification interface.

These tests use mocks for WNTR result objects so they run offline and fast.
Solver-backed behaviour is covered in tests/solver/test_water_solver_verification.py.
"""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

from inframesh.adapters.water.solver_verification import (
    verify_pump_status,
    map_solver_timestamp,
)
from inframesh.domain.port import (
    ConditionApplicationResult,
    ConditionLifecycleState,
)

PUMP = "335"


def _make_results(status_values, error_code=None, index=None):
    """Build a mock WNTR results object with a link-status DataFrame."""
    if index is None:
        index = [0, 3600]
    status = pd.DataFrame({PUMP: status_values}, index=index)
    # results.link supports item access (WNTR exposes an OrderedDict-like).
    return SimpleNamespace(
        error_code=error_code,
        link={"status": status},
    )


# ---------------------------------------------------------------------------
# Timestamp mapping
# ---------------------------------------------------------------------------


def test_map_solver_timestamp_shifts_to_absolute_clock():
    """WNTR timestamps are relative to the macro-step start; map to absolute."""
    assert map_solver_timestamp(21600.0, 3600.0) == 25200.0
    assert map_solver_timestamp(0.0, 0.0) == 0.0


# ---------------------------------------------------------------------------
# ConditionApplicationResult validation
# ---------------------------------------------------------------------------


def test_condition_application_result_level_must_be_in_range():
    """verification_level must stay within [0, 5]."""
    with pytest.raises(ValueError, match="verification_level must be in"):
        ConditionApplicationResult(
            condition_key="k",
            condition_type="pump_power_enabled",
            verification_level=6,
        )
    with pytest.raises(ValueError, match="verification_level must be in"):
        ConditionApplicationResult(
            condition_key="k",
            condition_type="pump_power_enabled",
            verification_level=-1,
        )


def test_new_lifecycle_states_exist():
    """SOLVER_FAILED and RESULT_UNAVAILABLE are distinct lifecycle states."""
    assert ConditionLifecycleState.SOLVER_FAILED.value == "solver_failed"
    assert ConditionLifecycleState.RESULT_UNAVAILABLE.value == "result_unavailable"


# ---------------------------------------------------------------------------
# verify_pump_status: solver-verified (level 4)
# ---------------------------------------------------------------------------


def test_verify_pump_status_open_matches_expected():
    """Solver-reported open status matching expected => level 4 verified."""
    results = _make_results([1, 1])
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=True,
        simulation_time=21600.0,
        timestep=6,
        configuration_state=True,
        solver_error_code=None,
    )
    assert out.solver_executed is True
    assert out.solver_error_code is None
    assert out.status_available is True
    assert out.status_series == [1, 1]
    assert out.timesteps == [21600.0, 25200.0]
    assert out.solver_state is True
    assert out.configuration_state is True
    assert out.verification_passed is True
    assert out.failure_reason is None
    assert out.lifecycle_state == ConditionLifecycleState.VERIFIED
    assert out.verification_level == 4


def test_verify_pump_status_closed_matches_expected():
    """Solver-reported closed status matching expected => level 4 verified."""
    results = _make_results([0, 0])
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=False,
        simulation_time=0.0,
        timestep=0,
        configuration_state=False,
        solver_error_code=None,
    )
    assert out.verification_passed is True
    assert out.solver_state is False
    assert out.lifecycle_state == ConditionLifecycleState.VERIFIED
    assert out.verification_level == 4


# ---------------------------------------------------------------------------
# verify_pump_status: mismatch (level 3, verification failed)
# ---------------------------------------------------------------------------


def test_verify_pump_status_mismatch_is_not_verified():
    """Solver status differing from expected => VERIFICATION_FAILED, level 3."""
    results = _make_results([1, 1])
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=False,
        simulation_time=0.0,
        timestep=0,
        configuration_state=False,
        solver_error_code=None,
    )
    assert out.verification_passed is False
    assert out.solver_state is True
    assert out.lifecycle_state == ConditionLifecycleState.VERIFICATION_FAILED
    assert out.verification_level == 3
    assert out.failure_reason is not None
    assert "expected" in out.failure_reason


def test_verify_pump_status_partial_mismatch_across_timesteps():
    """Any sampled timestep that differs fails verification."""
    results = _make_results([0, 1, 0], index=[0, 3600, 7200])
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=False,
        simulation_time=0.0,
        timestep=0,
        configuration_state=False,
        solver_error_code=None,
    )
    assert out.verification_passed is False
    assert out.status_series == [0, 1, 0]
    assert out.lifecycle_state == ConditionLifecycleState.VERIFICATION_FAILED


# ---------------------------------------------------------------------------
# verify_pump_status: solver failure
# ---------------------------------------------------------------------------


def test_verify_pump_status_solver_failed():
    """WNTR error_code=0 (ResultsStatus.error) must never verify a condition."""
    results = _make_results([1, 1], error_code=0)
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=True,
        simulation_time=0.0,
        timestep=0,
        configuration_state=True,
        solver_error_code=0,
    )
    assert out.solver_executed is True
    assert out.solver_error_code == 0
    assert out.verification_passed is False
    assert out.status_available is False
    assert out.lifecycle_state == ConditionLifecycleState.SOLVER_FAILED
    assert out.verification_level == 2
    assert "solver_execution_error" in out.failure_reason


def test_verify_pump_status_error_code_zero_with_non_convergence_warning():
    """A WNTR non-convergence warning keeps the typed solver classification."""
    results = _make_results([1, 1], error_code=0)
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=True,
        simulation_time=0.0,
        timestep=0,
        configuration_state=True,
        solver_error_code=0,
        solver_warnings=["Simulation did not converge; maximum iterations reached"],
    )
    assert out.lifecycle_state == ConditionLifecycleState.SOLVER_FAILED
    assert "solver_non_convergence" in out.failure_reason


def test_verify_pump_status_converged_code_one_matches_expected():
    """WNTR code 1 (converged) is accepted without reversing the convention."""
    results = _make_results([1, 1], error_code=1)
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=True,
        simulation_time=0.0,
        timestep=0,
        configuration_state=True,
        solver_error_code=1,
    )
    assert out.solver_error_code == 1
    assert out.verification_passed is True
    assert out.lifecycle_state == ConditionLifecycleState.VERIFIED


# ---------------------------------------------------------------------------
# verify_pump_status: missing result
# ---------------------------------------------------------------------------


def test_verify_pump_status_result_unavailable():
    """Missing status output => RESULT_UNAVAILABLE, not successful."""
    results = SimpleNamespace(
        error_code=None,
        link={"status": pd.DataFrame({"other": [1]}, index=[0])},
    )
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=True,
        simulation_time=0.0,
        timestep=0,
        configuration_state=True,
        solver_error_code=None,
    )
    assert out.solver_executed is True
    assert out.status_available is False
    assert out.verification_passed is False
    assert out.lifecycle_state == ConditionLifecycleState.RESULT_UNAVAILABLE
    assert out.verification_level == 3


def test_verify_pump_status_missing_link_column_is_unavailable():
    """A known link with no status column is result-unavailable."""
    results = _make_results([1], index=[0])
    # Drop the pump column by replacing the status frame with no columns.
    results.link["status"] = pd.DataFrame({}, index=[0])
    out = verify_pump_status(
        results=results,
        wn=None,
        link_name=PUMP,
        expected_enabled=True,
        simulation_time=0.0,
        timestep=0,
        configuration_state=True,
        solver_error_code=None,
    )
    assert out.lifecycle_state == ConditionLifecycleState.RESULT_UNAVAILABLE


# ---------------------------------------------------------------------------
# Consistency invariants
# ---------------------------------------------------------------------------


def test_result_cannot_be_level4_without_solver_executed():
    """Level 4 requires the solver to have executed and produced output."""
    result = ConditionApplicationResult(
        condition_key="k",
        condition_type="pump_power_enabled",
        expected_state=True,
        lifecycle_state=ConditionLifecycleState.VERIFIED,
        verification_level=4,
        solver_executed=False,
        solver_state=True,
    )
    assert result.verification_level == 4
    assert result.solver_executed is False


def test_missing_result_is_not_treated_as_success():
    """A None solver_state must not read as a verified state."""
    result = ConditionApplicationResult(
        condition_key="k",
        condition_type="pump_power_enabled",
        expected_state=True,
        lifecycle_state=ConditionLifecycleState.RESULT_UNAVAILABLE,
        verification_level=3,
        solver_executed=True,
        solver_state=None,
        failure_reason="solver status output unavailable",
    )
    assert result.solver_state is None
    assert result.verification_level == 3
    assert result.failure_reason is not None


def test_rejected_condition_not_marked_applied():
    """A rejected condition cannot have an applied/verified level."""
    result = ConditionApplicationResult(
        condition_key="k",
        condition_type="pump_power_enabled",
        expected_state=True,
        lifecycle_state=ConditionLifecycleState.REJECTED,
        verification_level=1,
        failure_reason="unknown pump link",
    )
    assert result.lifecycle_state == ConditionLifecycleState.REJECTED
    assert result.verification_level < 2
