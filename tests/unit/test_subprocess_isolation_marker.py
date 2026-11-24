"""Regression tests for the subprocess_isolated pytest marker helper."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


def _load_tests_conftest():
    path = Path(__file__).resolve().parents[1] / "conftest.py"
    spec = importlib.util.spec_from_file_location("inframesh_tests_conftest", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("marker", "expected_timeout"),
    [
        (SimpleNamespace(args=(17,), kwargs={}), 17),
        (SimpleNamespace(args=(), kwargs={"timeout": 23}), 23),
        (SimpleNamespace(args=(), kwargs={}), 600.0),
    ],
)
def test_subprocess_marker_timeout(monkeypatch, marker, expected_timeout):
    """The harness honors positional and keyword timeout declarations."""
    conftest = _load_tests_conftest()
    calls: list[float] = []
    monkeypatch.setattr(
        conftest,
        "run_test_in_subprocess_or_raise",
        lambda func, timeout: calls.append(timeout),
    )
    item = SimpleNamespace(obj=lambda: None, get_closest_marker=lambda name: marker)

    assert conftest.pytest_pyfunc_call(item) is True
    assert calls == [expected_timeout]
