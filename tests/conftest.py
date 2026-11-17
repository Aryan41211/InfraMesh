"""Pytest configuration for InfraMesh tests.

Adds the src/ directory to sys.path so that the inframesh package
can be imported from tests.
"""

import sys
from pathlib import Path

# Add src/ to sys.path so that inframesh package is importable
src_path = Path(__file__).parent.parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

import pytest  # noqa: E402


def _subprocess_worker(func_pickle, args_pickle, kwargs_pickle, result_queue):
    """Worker function that unpickles and runs the test function.

    Runs in a separate process. Catches all exceptions and puts the
    result (or exception info) onto the queue.
    """
    import pickle
    import traceback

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


def _run_test_in_subprocess(func, *args, timeout=120.0, **kwargs):
    """Run func(*args, **kwargs) in an isolated subprocess with timeout.

    Returns a dict with status, exception, traceback_str, stdout, stderr,
    exit_code, timed_out.
    """
    import multiprocessing
    import pickle
    import traceback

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
        status, result, tb_str = result_queue.get(timeout=timeout)
    except (multiprocessing.queues.Empty, TimeoutError):
        process.terminate()
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)
        return {
            "status": "timeout",
            "exception": SubprocessTimeoutError(
                f"Subprocess did not complete within {timeout} seconds"
            ),
            "traceback_str": None,
            "stdout": None,
            "stderr": None,
            "exit_code": None,
            "timed_out": True,
        }

    if process.is_alive():
        process.join(timeout=5.0)
        if process.is_alive():
            process.kill()
            process.join(timeout=5.0)

    if status == "completed":
        return {
            "status": "completed",
            "exception": None,
            "traceback_str": None,
            "stdout": None,
            "stderr": None,
            "exit_code": process.exitcode,
            "timed_out": False,
        }
    else:
        return {
            "status": "error",
            "exception": result,
            "traceback_str": tb_str,
            "stdout": None,
            "stderr": None,
            "exit_code": process.exitcode,
            "timed_out": False,
        }


class SubprocessTimeoutError(TimeoutError):
    """Raised when a subprocess test exceeds the timeout."""


def run_test_in_subprocess_or_raise(func, *args, timeout=120.0, **kwargs):
    """Run func in a subprocess with timeout, re-raising on failure.

    Convenience wrapper around _run_test_in_subprocess that re-raises
    the exception if the subprocess failed or timed out.
    """
    result = _run_test_in_subprocess(func, *args, timeout=timeout, **kwargs)

    if result["timed_out"]:
        raise result["exception"]

    if result["exception"] is not None:
        raise result["exception"]

    return result


@pytest.fixture
def subprocess_isolated(request):
    """Run a test in a subprocess with a hard timeout if marked with
    ``@pytest.mark.subprocess_isolated(timeout=...)``.

    Use this for tests that call native solvers (WNTR/pandapower) with
    configurations that may block indefinitely (e.g. KY4 water network).
    The subprocess is terminated if it exceeds the timeout, preventing
    the entire test suite from hanging.
    """
    marker = request.node.get_closest_marker("subprocess_isolated")
    if marker is None:
        yield
        return

    timeout = marker.args[0] if marker.args else 120.0

    try:
        run_test_in_subprocess_or_raise(request.node.obj, timeout=timeout)
    except SubprocessTimeoutError as exc:
        pytest.fail(f"Test timed out after {timeout} seconds in subprocess: {exc}")
