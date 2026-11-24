"""Pytest configuration for InfraMesh tests.

Adds the src/ directory to sys.path so that the inframesh package
can be imported from tests.
"""

import multiprocessing
import pickle
import sys
import traceback
from pathlib import Path

# Add src/ to sys.path so that inframesh package is importable
src_path = Path(__file__).parent.parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

import pytest  # noqa: E402, F401


def _subprocess_worker(func_pickle, args_pickle, kwargs_pickle, result_queue):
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
        tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        result_queue.put(("error", exc, tb_str, None, None))


class SubprocessTimeoutError(TimeoutError):
    """Raised when a subprocess test exceeds the timeout."""


def run_test_in_subprocess_or_raise(func, *args, timeout=120.0, **kwargs):
    """Run func(*args, **kwargs) in an isolated subprocess with timeout.

    Returns the return value of func if successful.
    Raises the exception from the subprocess if it failed.
    Raises SubprocessTimeoutError if the subprocess timed out.
    """
    ctx = multiprocessing.get_context("spawn")
    result_queue = ctx.Queue()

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
        status, result, tb_str, stdout, stderr = result_queue.get(timeout=timeout)
    except (multiprocessing.queues.Empty, TimeoutError):
        process.terminate()
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)
        raise SubprocessTimeoutError(
            f"Subprocess did not complete within {timeout} seconds"
        )

    if process.is_alive():
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)

    if status == "completed":
        return result
    else:
        raise result


def pytest_pyfunc_call(pyfuncitem):
    """Run tests marked with ``@pytest.mark.subprocess_isolated`` in a
    subprocess.

    Any test marked with
    ``@pytest.mark.subprocess_isolated(timeout=...)`` is executed in a
    separate subprocess with the given timeout. If the subprocess does
    not complete within the timeout, it is terminated and a
    SubprocessTimeoutError is raised (reported as a test failure).

    Tests without the marker run normally in-process.
    """
    marker = pyfuncitem.get_closest_marker("subprocess_isolated")
    if marker is None:
        return  # Run normally via pytest's default mechanism

    timeout = marker.args[0] if marker.args else marker.kwargs.get("timeout", 600.0)
    run_test_in_subprocess_or_raise(pyfuncitem.obj, timeout=timeout)
    return True  # Prevent default test execution
