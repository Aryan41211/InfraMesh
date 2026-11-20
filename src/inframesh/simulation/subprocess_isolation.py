"""Subprocess isolation for native solver calls.

Native solver calls (pandapower ``pp.runpp``, WNTR ``WNTRSimulator.run_sim``)
can block indefinitely inside native extensions for certain network
configurations (for example, the KY4 water network fails to converge and can
block the solver thread). To prevent a single hung solver from blocking the
entire co-simulation coordinator, solver operations that may block are
executed in an isolated subprocess with a hard timeout.

This module mirrors the test-time ``tests/subprocess_runner.py`` but is
designed for production use: it pickles the solver callable and its
arguments, runs them in a spawn subprocess, and terminates the process if it
exceeds the configured timeout.

Solver non-convergence is distinguished from a subprocess timeout: a
non-convergent solver raises an exception inside the subprocess (which is
re-raised here), while a timeout terminates the subprocess and raises
:class:`SubprocessTimeoutError`.

Example::

    from inframesh.simulation.subprocess_isolation import run_solver_in_subprocess

    try:
        result = run_solver_in_subprocess(pp.runpp, net, timeout=120.0)
    except SubprocessTimeoutError:
        # The solver did not return within the timeout.
        record_failure()
    except Exception as exc:
        # The solver ran but reported non-convergence or another error.
        record_failure(exc)
"""

from __future__ import annotations

import multiprocessing
import pickle
import traceback
from typing import Any, Callable, Optional


class SubprocessTimeoutError(TimeoutError):
    """Raised when a solver subprocess exceeds the configured timeout."""


class SubprocessResult:
    """Result of running a solver call in an isolated subprocess."""

    def __init__(
        self,
        status: str,
        exception: Optional[BaseException] = None,
        traceback_str: Optional[str] = None,
        exit_code: Optional[int] = None,
        timed_out: bool = False,
    ) -> None:
        self.status = status  # "completed", "timeout", "error"
        self.exception = exception
        self.traceback_str = traceback_str
        self.exit_code = exit_code
        self.timed_out = timed_out

    @property
    def succeeded(self) -> bool:
        return self.status == "completed" and self.exception is None

    @property
    def failed(self) -> bool:
        return self.status in ("error", "timeout") or self.exception is not None


def _subprocess_worker(
    func_pickle: bytes,
    args_pickle: bytes,
    kwargs_pickle: bytes,
    result_queue: "multiprocessing.Queue[Any]",
) -> None:
    """Worker function that unpickles and runs the solver callable.

    Runs in a separate process. Catches all exceptions and puts the
    result (or exception info) onto the queue.
    """
    try:
        func = pickle.loads(func_pickle)
        args = pickle.loads(args_pickle)
        kwargs = pickle.loads(kwargs_pickle)

        try:
            result = func(*args, **kwargs)
            result_queue.put(("completed", result, None, None))
        except BaseException as exc:
            tb_str = "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )
            result_queue.put(("error", exc, tb_str, None))
    except BaseException as exc:
        # Pickling/unpickling failure.
        tb_str = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        result_queue.put(("error", exc, tb_str, None))


def run_solver_in_subprocess(
    func: Callable[..., Any],
    *args: Any,
    timeout: float = 120.0,
    **kwargs: Any,
) -> Any:
    """Run ``func(*args, **kwargs)`` in an isolated subprocess with timeout.

    If the subprocess does not complete within ``timeout`` seconds, it is
    terminated and :class:`SubprocessTimeoutError` is raised. If the
    function raises, the exception is re-raised here (distinguishing solver
    non-convergence from a hard timeout).

    Args:
        func: The callable to execute in the subprocess (for example
            ``pp.runpp`` or ``WNTRSimulator.run_sim``).
        *args: Positional arguments for ``func``.
        timeout: Maximum seconds to wait before terminating the
            subprocess.
        **kwargs: Keyword arguments for ``func``.

    Returns:
        The return value of ``func`` if it completed successfully.

    Raises:
        SubprocessTimeoutError: If the subprocess exceeds the timeout.
        BaseException: The exception raised by ``func``, re-raised.
    """
    ctx = multiprocessing.get_context("spawn")
    result_queue: "multiprocessing.Queue[Any]" = ctx.Queue()

    process = ctx.Process(
        target=_subprocess_worker,
        args=(
            pickle.dumps(func),
            pickle.dumps(args),
            pickle.dumps(kwargs),
            result_queue,
        ),
    )

    process.start()

    try:
        status, result, tb_str, _ = result_queue.get(timeout=timeout)
    except (multiprocessing.queues.Empty, TimeoutError):
        # Subprocess did not complete in time. Terminate it.
        process.terminate()
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)
        raise SubprocessTimeoutError(
            f"Solver subprocess did not complete within {timeout} seconds"
        )

    if process.is_alive():
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)

    if status == "completed":
        return result  # type: ignore[return-value]
    else:
        if tb_str:
            exc_with_tb = result
            raise exc_with_tb
        raise result


def subprocess_isolated(timeout: float = 120.0):
    """Decorator that runs a solver callable in an isolated subprocess.

    Use this on adapter ``step()`` or solver wrapper methods that invoke
    native solvers which may hang (for example, WNTR networks that fail to
    converge).

    Args:
        timeout: Maximum seconds to wait before terminating the
            subprocess.

    Returns:
        A decorator that wraps the solver callable.
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return run_solver_in_subprocess(
                func, *args, timeout=timeout, **kwargs
            )

        return wrapper

    return decorator
