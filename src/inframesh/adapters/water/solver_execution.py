"""Bounded execution and typed failures for the WNTR/EPANET solver.

The water adapter previously called ``WNTRSimulator.run_sim()`` directly in
the coordinator process. Native solver code can block indefinitely for some
networks, so this module owns a spawn-based execution boundary with a hard
timeout. It also defines the failure vocabulary shared by the adapter and
the experiment runner.

WNTR status convention (verified for WNTR 1.5.0):

* ``error_code is None`` means a successful run.
* ``error_code == 0`` is ``ResultsStatus.error``.
* ``error_code == 1`` is ``ResultsStatus.converged``.

This is the inverse of the conventional process-exit-code convention and
must not be reversed.
"""

from __future__ import annotations

import multiprocessing
import os
import pickle
import traceback
import warnings
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from inframesh.adapters.base import AdapterValidationError
from inframesh.simulation.subprocess_isolation import SubprocessTimeoutError

DEFAULT_WATER_SOLVER_TIMEOUT_SECONDS = 120.0

SOLVER_NAME = "WNTR/EPANET"

_NON_CONVERGENCE_MARKERS = (
    "did not converge",
    "no convergence",
    "failed to converge",
    "maximum iterations",
    "maximum number of trials",
    "exceeded the maximum number of trials",
)


class WaterSolverFailureCategory(str, Enum):
    """Typed outcome categories for water solver execution failures."""

    TIMEOUT = "solver_timeout"
    EXECUTION_ERROR = "solver_execution_error"
    NON_CONVERGENCE = "solver_non_convergence"
    INVALID_OUTPUT = "invalid_solver_output"
    MISSING_RESULT = "missing_solver_result"
    SUCCESS = "success"


@dataclass(frozen=True)
class SolverRunDiagnostics:
    """Solver results plus the warnings emitted while producing them."""

    results: Any
    warnings: tuple[str, ...] = ()


class WaterSolverError(AdapterValidationError):
    """A classified water solver failure with reproducible diagnostics."""

    def __init__(
        self,
        category: WaterSolverFailureCategory,
        message: str,
        *,
        solver_name: str = SOLVER_NAME,
        timeout_seconds: Optional[float] = None,
        pid: Optional[int] = None,
        terminated: Optional[bool] = None,
        killed: Optional[bool] = None,
        exit_code: Optional[int] = None,
    ) -> None:
        self.category = category
        self.solver_name = solver_name
        self.timeout_seconds = timeout_seconds
        self.pid = pid
        self.terminated = terminated
        self.killed = killed
        self.exit_code = exit_code
        super().__init__(
            f"{category.value} in {solver_name}: {message}"
            + (
                f" (timeout_seconds={timeout_seconds})"
                if timeout_seconds is not None
                else ""
            )
        )

    def diagnostics(self) -> dict[str, Any]:
        """Return structured diagnostic fields for manifests and tests."""
        return {
            "category": self.category.value,
            "solver_name": self.solver_name,
            "timeout_seconds": self.timeout_seconds,
            "pid": self.pid,
            "terminated": self.terminated,
            "killed": self.killed,
            "exit_code": self.exit_code,
        }


def has_non_convergence_marker(*messages: Any) -> bool:
    """Return True when a message explicitly reports hydraulic non-convergence."""
    text = " ".join(str(message) for message in messages if message).lower()
    return any(marker in text for marker in _NON_CONVERGENCE_MARKERS)


def classify_solver_exception(exc: BaseException) -> WaterSolverFailureCategory:
    """Classify an exception without assuming every error is non-convergence."""
    if isinstance(exc, SubprocessTimeoutError):
        return WaterSolverFailureCategory.TIMEOUT
    if has_non_convergence_marker(exc):
        return WaterSolverFailureCategory.NON_CONVERGENCE
    return WaterSolverFailureCategory.EXECUTION_ERROR


def classify_solver_error_code(
    error_code: Any, warnings: Iterable[Any] = ()
) -> WaterSolverFailureCategory:
    """Classify a WNTR result status code using WNTR's own convention."""
    if error_code is None:
        return WaterSolverFailureCategory.SUCCESS
    try:
        code = int(error_code)
    except (TypeError, ValueError):
        return WaterSolverFailureCategory.INVALID_OUTPUT
    if code == 1:
        return WaterSolverFailureCategory.SUCCESS
    if code == 0:
        if has_non_convergence_marker(*warnings):
            return WaterSolverFailureCategory.NON_CONVERGENCE
        return WaterSolverFailureCategory.EXECUTION_ERROR
    return WaterSolverFailureCategory.INVALID_OUTPUT


def _format_child_traceback(tb_str: Optional[str]) -> str:
    """Return a compact traceback suffix for child-process failures."""
    if not tb_str:
        return ""
    return f"; child traceback: {tb_str.strip().splitlines()[-1]}"


def _solver_worker(
    func_pickle: bytes,
    args_pickle: bytes,
    result_queue: "multiprocessing.Queue[Any]",
) -> None:
    """Unpickle and run a solver callable in a spawn child process."""
    try:
        func = pickle.loads(func_pickle)
        args = pickle.loads(args_pickle)
    except BaseException as exc:  # pragma: no cover - reported to parent
        tb_str = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        result_queue.put(("error", exc, tb_str))
        return

    try:
        result = func(*args)
    except BaseException as exc:  # pragma: no cover - reported to parent
        tb_str = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        result_queue.put(("error", exc, tb_str))
        return

    try:
        result_queue.put(("completed", result, None))
    except BaseException as exc:  # pragma: no cover - reported to parent
        tb_str = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        result_queue.put(("error", exc, tb_str))


def _cleanup_paths(paths: Iterable[Path | str]) -> None:
    """Remove caller-owned temporary artifacts after solver completion."""
    for path in paths:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            # Cleanup is best-effort; failure must not mask the solver result.
            pass


def run_bounded_solver(
    func: Callable[..., Any],
    *args: Any,
    timeout: float = DEFAULT_WATER_SOLVER_TIMEOUT_SECONDS,
    solver_name: str = SOLVER_NAME,
    cleanup_paths: Iterable[Path | str] = (),
) -> Any:
    """Run ``func(*args)`` in a spawn process and enforce a hard timeout.

    On timeout the child is terminated, escalated to kill if still alive,
    and joined. ``WaterSolverError`` records whether termination or kill was
    used so tests can prove that no child was orphaned.
    """
    if timeout <= 0:
        raise WaterSolverError(
            WaterSolverFailureCategory.INVALID_OUTPUT,
            f"invalid timeout {timeout!r}; expected a positive number of seconds",
            solver_name=solver_name,
            timeout_seconds=timeout,
        )

    ctx = multiprocessing.get_context("spawn")
    result_queue: "multiprocessing.Queue[Any]" = ctx.Queue()
    process = ctx.Process(
        target=_solver_worker,
        args=(pickle.dumps(func), pickle.dumps(args), result_queue),
    )
    process.start()

    terminated = False
    killed = False
    try:
        try:
            status, result, tb_str = result_queue.get(timeout=timeout)
        except (multiprocessing.queues.Empty, TimeoutError) as exc:
            process.terminate()
            process.join(timeout=5.0)
            terminated = True
            if process.is_alive():
                process.kill()
                process.join(timeout=5.0)
                killed = True
            # Capture all process state before closing the handle, since
            # accessing pid/exitcode/is_alive on a closed process raises.
            process_pid = process.pid
            process_alive = process.is_alive()
            process_exitcode = process.exitcode
            if not process_alive:
                try:
                    process.close()
                except (ValueError, OSError):
                    pass
            raise WaterSolverError(
                WaterSolverFailureCategory.TIMEOUT,
                f"solver child process exceeded {timeout} seconds; "
                f"pid={process_pid}, terminated={terminated}, killed={killed}, "
                f"alive_after_cleanup={process_alive}, "
                f"exitcode={process_exitcode}",
                solver_name=solver_name,
                timeout_seconds=timeout,
                pid=process_pid,
                terminated=terminated,
                killed=killed,
            ) from exc

        if status == "completed":
            return result
        if isinstance(result, BaseException):
            raise WaterSolverError(
                classify_solver_exception(result),
                f"{result}{_format_child_traceback(tb_str)}",
                solver_name=solver_name,
                timeout_seconds=timeout,
                pid=process.pid,
                exit_code=process.exitcode,
            ) from result
        raise WaterSolverError(
            WaterSolverFailureCategory.EXECUTION_ERROR,
            tb_str or "solver child process reported an unknown error",
            solver_name=solver_name,
            timeout_seconds=timeout,
            pid=process.pid,
            exit_code=process.exitcode,
        )
    finally:
        try:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5.0)
                if process.is_alive():
                    process.kill()
                    process.join(timeout=5.0)
                if not process.is_alive():
                    try:
                        process.close()
                    except (ValueError, OSError):
                        pass
        except (ValueError, OSError):
            # Process handle already closed; nothing more to do.
            pass
        try:
            result_queue.close()
            result_queue.join_thread()
        except (OSError, ValueError):  # pragma: no cover - platform dependent
            pass
        _cleanup_paths(cleanup_paths)


def _run_wntr_simulation(wn: Any) -> Any:
    """Call WNTR in a child process. Must remain top-level for pickling."""
    import wntr

    return wntr.sim.WNTRSimulator(wn).run_sim()


def run_water_solver(
    wn: Any,
    *,
    timeout: float = DEFAULT_WATER_SOLVER_TIMEOUT_SECONDS,
    runner: Optional[Callable[[Any], Any]] = None,
    solver_name: str = SOLVER_NAME,
    cleanup_paths: Iterable[Path | str] = (),
) -> Any:
    """Run one WNTR solve through the bounded, injectable boundary."""
    if runner is None:
        try:
            return run_bounded_solver(
                _run_wntr_simulation,
                wn,
                timeout=timeout,
                solver_name=solver_name,
                cleanup_paths=cleanup_paths,
            )
        except WaterSolverError:
            raise
        except SubprocessTimeoutError as exc:
            raise WaterSolverError(
                WaterSolverFailureCategory.TIMEOUT,
                str(exc),
                solver_name=solver_name,
                timeout_seconds=timeout,
            ) from exc
        except BaseException as exc:
            raise WaterSolverError(
                classify_solver_exception(exc),
                str(exc),
                solver_name=solver_name,
                timeout_seconds=timeout,
            ) from exc

    # Injected runners are used by deterministic failure-path tests. They
    # intentionally execute in-process; their exceptions still receive a
    # typed category so adapter behavior is identical to the real boundary.
    try:
        return runner(wn)
    except WaterSolverError:
        raise
    except BaseException as exc:
        raise WaterSolverError(
            classify_solver_exception(exc),
            str(exc),
            solver_name=solver_name,
            timeout_seconds=timeout,
        ) from exc
    finally:
        _cleanup_paths(cleanup_paths)


def _run_wntr_simulation_captured(wn: Any) -> SolverRunDiagnostics:
    """Run WNTR in a child and return results with child-emitted warnings."""
    import wntr

    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        results = wntr.sim.WNTRSimulator(wn).run_sim()
    return SolverRunDiagnostics(
        results=results,
        warnings=tuple(str(item.message) for item in captured),
    )


def run_water_solver_with_diagnostics(
    wn: Any,
    *,
    timeout: float = DEFAULT_WATER_SOLVER_TIMEOUT_SECONDS,
    runner: Optional[Callable[[Any], Any]] = None,
    solver_function: Callable[[Any], SolverRunDiagnostics] = (
        _run_wntr_simulation_captured
    ),
    solver_name: str = SOLVER_NAME,
    cleanup_paths: Iterable[Path | str] = (),
) -> SolverRunDiagnostics:
    """Run one WNTR solve and preserve solver warnings as typed evidence.

    The real boundary captures warnings inside the child process so they
    survive process isolation. An injected runner runs in-process for
    deterministic failure tests but receives identical classification.
    ``solver_function`` is injectable so the spawn boundary itself can be
    tested without requiring a WNTR network.
    """
    if runner is None:
        try:
            return run_bounded_solver(
                solver_function,
                wn,
                timeout=timeout,
                solver_name=solver_name,
                cleanup_paths=cleanup_paths,
            )
        except WaterSolverError:
            raise
        except SubprocessTimeoutError as exc:
            raise WaterSolverError(
                WaterSolverFailureCategory.TIMEOUT,
                str(exc),
                solver_name=solver_name,
                timeout_seconds=timeout,
            ) from exc
        except BaseException as exc:
            raise WaterSolverError(
                classify_solver_exception(exc),
                str(exc),
                solver_name=solver_name,
                timeout_seconds=timeout,
            ) from exc

    try:
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            results = runner(wn)
        return SolverRunDiagnostics(
            results=results,
            warnings=tuple(str(item.message) for item in captured),
        )
    except WaterSolverError:
        raise
    except SubprocessTimeoutError as exc:
        raise WaterSolverError(
            WaterSolverFailureCategory.TIMEOUT,
            str(exc),
            solver_name=solver_name,
            timeout_seconds=timeout,
        ) from exc
    except BaseException as exc:
        raise WaterSolverError(
            classify_solver_exception(exc),
            str(exc),
            solver_name=solver_name,
            timeout_seconds=timeout,
        ) from exc
    finally:
        _cleanup_paths(cleanup_paths)


def process_is_running(pid: int) -> bool:
    """Return True when a process ID refers to a live, non-zombie process.

    ``os.kill(pid, 0)`` can report success for a reaped child whose PID is
    still visible to the OS. Tests therefore use ``psutil`` when available
    and ignore zombie status; the stdlib fallback remains portable.
    """
    if pid <= 0:
        return False
    try:  # psutil is optional outside tests.
        import psutil
    except ImportError:  # pragma: no cover - environment dependent
        try:
            os.kill(pid, 0)
        except (OSError, ProcessLookupError):
            return False
        return True

    if not psutil.pid_exists(pid):
        return False
    try:
        status = psutil.Process(pid).status()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False
    return status != psutil.STATUS_ZOMBIE
