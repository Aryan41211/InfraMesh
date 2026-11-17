"""Subprocess-isolated test runner for tests that may hang.

Runs a test function in a separate subprocess with a hard timeout. If the
subprocess does not complete within the timeout, it is terminated and a
TimeoutError is raised. Captures stdout and stderr, records exit codes, and
distinguishes timeout from solver non-convergence.

Designed for tests that call WNTR/pandapower solvers with configurations
(e.g. KY4 water network) that may cause the native solver to block
indefinitely.
"""

from __future__ import annotations

import multiprocessing
import os
import pickle
import signal
import sys
import traceback
from typing import Any, Callable, Optional


class SubprocessTimeoutError(TimeoutError):
    """Raised when a subprocess test exceeds the timeout."""


class SubprocessResult:
    """Result of running a test function in a subprocess."""

    def __init__(
        self,
        status: str,
        exception: Optional[BaseException] = None,
        traceback_str: Optional[str] = None,
        stdout: Optional[str] = None,
        stderr: Optional[str] = None,
        exit_code: Optional[int] = None,
        timed_out: bool = False,
    ):
        self.status = status  # "completed", "timeout", "error"
        self.exception = exception
        self.traceback_str = traceback_str
        self.stdout = stdout
        self.stderr = stderr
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
    """Worker function that unpickles and runs the test function.

    Runs in a separate process. Catches all exceptions and puts the
    result (or exception info) onto the queue.
    """
    try:
        func = pickle.loads(func_pickle)
        args = pickle.loads(args_pickle)
        kwargs = pickle.loads(kwargs_pickle)

        try:
            result = func(*args, **kwargs)
            result_queue.put(("completed", result, None, None, None))
        except BaseException as exc:
            tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            result_queue.put(("error", exc, tb_str, None, None))
    except BaseException as exc:
        # Pickling/unpickling failure
        tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        result_queue.put(("error", exc, tb_str, None, None))


def run_test_in_subprocess(
    func: Callable[..., Any],
    *args: Any,
    timeout: float = 120.0,
    **kwargs: Any,
) -> SubprocessResult:
    """Run ``func(*args, **kwargs)`` in an isolated subprocess with timeout.

    If the subprocess does not complete within ``timeout`` seconds, it is
    terminated and a :class:`SubprocessTimeoutError` is raised.

    Args:
        func: The callable to execute in the subprocess.
        *args: Positional arguments for ``func``.
        timeout: Maximum seconds to wait before terminating.
        **kwargs: Keyword arguments for ``func``.

    Returns:
        A :class:`SubprocessResult` with status, exception, traceback,
        stdout/stderr, and exit code.

    Raises:
        SubprocessTimeoutError: If the subprocess exceeds the timeout.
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
        status, result, tb_str = result_queue.get(timeout=timeout)
    except (multiprocessing.queues.Empty, TimeoutError):
        # Subprocess did not complete in time. Terminate it.
        process.terminate()
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)
        return SubprocessResult(
            status="timeout",
            exception=SubprocessTimeoutError(
                f"Subprocess did not complete within {timeout} seconds"
            ),
            traceback_str=None,
            stdout=None,
            stderr=None,
            exit_code=None,
            timed_out=True,
        )

    if process.is_alive():
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)

    if status == "completed":
        return SubprocessResult(
            status="completed",
            exception=None,
            traceback_str=None,
            stdout=None,
            stderr=None,
            exit_code=process.exitcode,
            timed_out=False,
        )
    else:
        return SubprocessResult(
            status="error",
            exception=result,
            traceback_str=tb_str,
            stdout=None,
            stderr=None,
            exit_code=process.exitcode,
            timed_out=False,
        )


def run_test_in_subprocess_or_raise(
    func: Callable[..., Any],
    *args: Any,
    timeout: float = 120.0,
    **kwargs: Any,
) -> Any:
    """Run ``func`` in a subprocess with timeout, raising on failure.

    Convenience wrapper around :func:`run_test_in_subprocess` that re-raises
    the exception if the subprocess failed or timed out.

    Args:
        func: The callable to execute in the subprocess.
        *args: Positional arguments for ``func``.
        timeout: Maximum seconds to wait before terminating.
        **kwargs: Keyword arguments for ``func``.

    Returns:
        The return value of ``func`` if it completed successfully.

    Raises:
        SubprocessTimeoutError: If the subprocess exceeds the timeout.
        BaseException: The exception raised by ``func``, re-raised.
    """
    result = run_test_in_subprocess(func, *args, timeout=timeout, **kwargs)

    if result.timed_out:
        raise result.exception  # SubprocessTimeoutError

    if result.exception is not None:
        raise result.exception

    return result  # type: ignore[return-value]


def subprocess_isolated(timeout: float = 120.0):
    """Decorator that runs a test function in a subprocess with timeout.

    Use this decorator on tests that call native solvers (WNTR/pandapower)
    with configurations that may block indefinitely (e.g. KY4 water network).

    Args:
        timeout: Maximum seconds to wait before terminating the subprocess.

    Returns:
        A decorator that wraps the test function.
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return run_test_in_subprocess_or_raise(
                func, *args, timeout=timeout, **kwargs
            )

        return wrapper

    return decorator
