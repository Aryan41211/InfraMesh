"""Deterministic tests for the bounded WNTR solver execution boundary."""

from __future__ import annotations

import os
import time
import warnings
from pathlib import Path

import pytest

from inframesh.adapters.water.solver_execution import (
    WaterSolverError,
    WaterSolverFailureCategory,
    classify_solver_error_code,
    classify_solver_exception,
    SolverRunDiagnostics,
    process_is_running,
    run_bounded_solver,
    run_water_solver,
    run_water_solver_with_diagnostics,
)
from inframesh.simulation.subprocess_isolation import SubprocessTimeoutError


def _echo(value: str) -> str:
    return value


def _raise_execution_error() -> None:
    raise RuntimeError("malformed network input")


def _raise_non_convergence() -> None:
    raise RuntimeError("Simulation did not converge; maximum iterations reached")


def _warn_and_return(value: str) -> str:
    warnings.warn(
        "Simulation did not converge; maximum iterations reached",
        UserWarning,
    )
    return value


def _warn_and_return_diagnostics(value: str) -> SolverRunDiagnostics:
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        result = _warn_and_return(value)
    return SolverRunDiagnostics(
        results=result,
        warnings=tuple(str(item.message) for item in captured),
    )


def _record_pid_and_sleep(pid_path: str) -> None:
    Path(pid_path).write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(30.0)


def _wait_for_pid(path: Path) -> int:
    for _ in range(100):
        if path.exists():
            return int(path.read_text(encoding="utf-8").strip())
        time.sleep(0.01)
    raise AssertionError("timed-out child did not record its PID")


def test_run_bounded_solver_returns_result_and_cleans_temp_file(tmp_path):
    """Successful execution returns the child result and removes temp files."""
    cleanup = tmp_path / "temporary.inp"
    cleanup.write_text("temporary", encoding="utf-8")

    result = run_bounded_solver(
        _echo, "solver-result", timeout=10.0, cleanup_paths=[cleanup]
    )

    assert result == "solver-result"
    assert not cleanup.exists()


def test_run_bounded_solver_classifies_execution_error():
    """A malformed-input exception is not mislabelled non-convergence."""
    with pytest.raises(WaterSolverError) as exc_info:
        run_bounded_solver(_raise_execution_error, timeout=10.0)

    assert exc_info.value.category == WaterSolverFailureCategory.EXECUTION_ERROR
    assert "solver_execution_error" in str(exc_info.value)


def test_run_bounded_solver_classifies_explicit_non_convergence():
    """An explicit solver convergence message is classified correctly."""
    with pytest.raises(WaterSolverError) as exc_info:
        run_bounded_solver(_raise_non_convergence, timeout=10.0)

    assert exc_info.value.category == WaterSolverFailureCategory.NON_CONVERGENCE


def test_run_bounded_solver_timeout_terminates_child_process(tmp_path):
    """Timeout proof: the spawned child is terminated and reaped."""
    pid_path = tmp_path / "child.pid"
    cleanup = tmp_path / "temporary.rpt"
    cleanup.write_text("temporary", encoding="utf-8")

    with pytest.raises(WaterSolverError) as exc_info:
        run_bounded_solver(
            _record_pid_and_sleep,
            str(pid_path),
            timeout=3.0,
            cleanup_paths=[cleanup],
        )

    error = exc_info.value
    assert error.category == WaterSolverFailureCategory.TIMEOUT
    assert error.timeout_seconds == 3.0
    assert error.terminated is True
    assert "alive_after_cleanup=False" in str(error)
    assert process_is_running(error.pid) is False
    assert not cleanup.exists()
    assert "WNTR/EPANET" in str(error)
    assert "timeout_seconds=3.0" in str(error)


def test_diagnostics_capture_injected_runner_warnings():
    """Injected runners preserve warnings with identical diagnostics typing."""
    sentinel = object()
    diagnostics = run_water_solver_with_diagnostics(
        sentinel, timeout=10.0, runner=_warn_and_return
    )

    assert diagnostics.results is sentinel
    assert any("maximum iterations" in message for message in diagnostics.warnings)


def test_bounded_diagnostics_capture_child_warnings():
    """The spawn boundary returns child warnings with the solver result."""
    diagnostics = run_water_solver_with_diagnostics(
        "solver-result",
        timeout=10.0,
        solver_function=_warn_and_return_diagnostics,
    )

    assert diagnostics.results == "solver-result"
    assert any("maximum iterations" in message for message in diagnostics.warnings)


def test_injected_runner_timeout_is_classified():
    """An injected timeout uses the same typed category as the real boundary."""

    def _timeout_runner(_wn):
        raise SubprocessTimeoutError("injected timeout")

    with pytest.raises(WaterSolverError) as exc_info:
        run_water_solver(object(), timeout=1.5, runner=_timeout_runner)

    assert exc_info.value.category == WaterSolverFailureCategory.TIMEOUT
    assert exc_info.value.timeout_seconds == 1.5


def test_classify_solver_exception_does_not_invent_non_convergence():
    """Generic errors stay execution errors; only explicit markers classify."""
    assert (
        classify_solver_exception(RuntimeError("missing reference bus"))
        == WaterSolverFailureCategory.EXECUTION_ERROR
    )
    assert (
        classify_solver_exception(RuntimeError("maximum iterations exceeded"))
        == WaterSolverFailureCategory.NON_CONVERGENCE
    )


@pytest.mark.parametrize(
    ("error_code", "warnings", "expected"),
    [
        (None, [], WaterSolverFailureCategory.SUCCESS),
        (1, [], WaterSolverFailureCategory.SUCCESS),
        (0, ["Maximum iterations reached"], WaterSolverFailureCategory.NON_CONVERGENCE),
        (0, [], WaterSolverFailureCategory.EXECUTION_ERROR),
        (2, [], WaterSolverFailureCategory.INVALID_OUTPUT),
    ],
)
def test_classify_solver_error_code_uses_wntr_convention(
    error_code, warnings, expected
):
    """WNTR None/1 mean success and 0 means error, not the reverse."""
    assert classify_solver_error_code(error_code, warnings) == expected
