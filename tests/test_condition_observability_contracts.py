"""Regression tests for condition observability API contracts.

These tests cover real run-manifest shapes that the existing API tests do not
inject directly: missing verification levels and unconsumed-condition records
stored on the manifest rather than at the top level of the in-memory run.
"""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.api.routes.simulations import _runs

client = TestClient(app)


def test_condition_summary_handles_missing_verification_level():
    """A condition without a verification level yields a 200 summary."""
    run_id = "run:contract-missing-level"
    _runs[run_id] = {
        "manifest": SimpleNamespace(
            condition_application_results=[
                {
                    "condition_key": "cond:missing-level",
                    "lifecycle_state": "received",
                    "verification_level": None,
                }
            ],
            unconsumed_coupling_conditions=[],
        ),
        "status": "completed",
    }
    try:
        response = client.get(f"/api/v1/simulations/{run_id}/conditions")
        assert response.status_code == 200
        summary = response.json()["summary"]
        assert summary["total"] == 1
        assert summary["solver_verified"] == 0
        assert summary["configuration_verified"] == 0
    finally:
        _runs.pop(run_id, None)


def test_condition_summary_reads_manifest_unconsumed_records():
    """Unconsumed coupling conditions are counted from the run manifest."""
    run_id = "run:contract-manifest-unconsumed"
    _runs[run_id] = {
        "manifest": SimpleNamespace(
            condition_application_results=[],
            unconsumed_coupling_conditions=[
                {"adapter": "water", "unconsumed_keys": ["cond:pump:1"]}
            ],
        ),
        "status": "completed",
    }
    try:
        response = client.get(f"/api/v1/simulations/{run_id}/conditions")
        assert response.status_code == 200
        assert response.json()["summary"]["not_consumed"] == 1
    finally:
        _runs.pop(run_id, None)
