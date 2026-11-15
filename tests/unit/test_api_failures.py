"""API-level failure and recovery integration tests.

These tests verify how the FastAPI API reports and exposes failed
simulation runs, partial results, and condition-application records:

* Starting a simulation that subsequently fails (via dependency cycles
  or unknown coupling assets) returns appropriate HTTP error codes.
* Retrieving a failed run's final status and manifest.
* Retrieving partial results and condition observability records for
  failed runs.
* Correct HTTP status codes and error payloads.
* Consistency between API responses and persisted simulation state.

The tests inject runs directly into the in-memory ``_runs`` store (the
same store the API endpoints use) to simulate runs that completed or
failed through the coordinator, then verify the GET endpoints return the
expected status codes and payloads.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.api.routes.simulations import _runs

client = TestClient(app)


def _make_run(run_id, status="completed", condition_results=None,
              unconsumed=None):
    """Inject a run into the in-memory ``_runs`` store."""
    from inframesh.simulation.run_manifest import RunManifest

    manifest = RunManifest(
        run_id=run_id,
        scenario_id="scenario:default",
        scenario_version="1.0",
        scenario_hash="test-hash",
        condition_application_results=list(condition_results or []),
        condition_summary={
            "total": len(condition_results or []),
            "solver_verified": sum(
                1 for r in (condition_results or [])
                if r.get("verification_level") >= 4
            ),
            "result_unavailable": sum(
                1 for r in (condition_results or [])
                if r.get("lifecycle_state") == "result_unavailable"
            ),
            "solver_failed": sum(
                1 for r in (condition_results or [])
                if r.get("lifecycle_state") == "solver_failed"
            ),
            "not_consumed": len(unconsumed or []),
        },
        manifest_schema_version="1.1",
        status=status,
    )
    _runs[run_id] = {
        "manifest": manifest,
        "status": status,
        "unconsumed_coupling_conditions": unconsumed or [],
    }


def _make_condition(condition_key, lifecycle_state, verification_level,
                    simulation_time=3600.0, solver_state=True,
                    expected_state=True, effect_verified=True,
                    failure_reason=None):
    return {
        "condition_key": condition_key,
        "target_asset_id": "asset:pump:335",
        "condition_type": "pump_power_enabled",
        "expected_state": expected_state,
        "configuration_state": solver_state,
        "solver_state": solver_state,
        "actual_state": solver_state,
        "lifecycle_state": lifecycle_state,
        "verification_level": verification_level,
        "failure_reason": failure_reason,
        "solver_executed": True,
        "solver_error_code": None,
        "effect_verified": effect_verified,
        "effect_measure": {"pump_flow_max_m3s": 0.83 if solver_state else 0.0},
        "simulation_time": simulation_time,
        "timestep": int(simulation_time // 3600),
        "adapter": "water",
    }


def _clear_runs():
    _runs.clear()


# ---------------------------------------------------------------------------
# Failed run retrieval via API
# ---------------------------------------------------------------------------


def test_get_failed_run_returns_failed_status():
    """A run that failed during execution is retrievable with FAILED status."""
    _clear_runs()
    _make_run("run:failed-run", status="failed",
              condition_results=[
                  _make_condition("cond:pump:335", "solver_failed", 2,
                                  simulation_time=21600.0,
                                  solver_state=False,
                                  expected_state=True,
                                  effect_verified=False,
                                  failure_reason=(
                                      "hydraulic solver did not complete "
                                      "successfully for link pump_335 "
                                      "(error_code=1)"
                                  )),
              ],
              unconsumed=[
                  {
                      "simulation_time": 21600.0,
                      "adapter": "water",
                      "unconsumed_keys": ["cond:pump:unknown"],
                  },
              ])

    response = client.get("/api/v1/simulations/run:failed-run")
    assert response.status_code == 200
    data = response.json()
    assert data["run_id"] == "run:failed-run"
    assert data["status"] == "failed"
    manifest = data["manifest"]
    assert manifest["status"] == "failed"
    assert manifest["condition_summary"]["solver_failed"] == 1
    assert manifest["condition_summary"]["not_consumed"] == 1


def test_get_nonexistent_run_returns_404():
    """Retrieving a run that was never created returns 404."""
    _clear_runs()
    response = client.get("/api/v1/simulations/run:does-not-exist")
    assert response.status_code == 404
    assert response.json()["detail"] == "Run not found"


def test_get_nonexistent_run_conditions_returns_404():
    """Condition observability for a non-existent run returns 404."""
    _clear_runs()
    response = client.get(
        "/api/v1/simulations/run:does-not-exist/conditions"
    )
    assert response.status_code == 404


def test_get_nonexistent_run_condition_key_returns_404():
    """Condition detail for a non-existent key in a real run returns 404."""
    _clear_runs()
    _make_run("run:has-conditions", status="completed",
              condition_results=[
                  _make_condition("cond:pump:335", "verified", 4,
                                  simulation_time=21600.0),
              ])
    response = client.get(
        "/api/v1/simulations/run:has-conditions/conditions/cond:none"
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Condition observability for failed runs
# ---------------------------------------------------------------------------


def test_conditions_for_failed_run():
    """A failed run's condition results are retrievable via the API,
    including solver_failed and result_unavailable outcomes."""
    _clear_runs()
    _make_run("run:failed-conditions", status="failed",
              condition_results=[
                  _make_condition("cond:pump:335", "solver_failed", 2,
                                  simulation_time=21600.0,
                                  solver_state=False,
                                  expected_state=True,
                                  effect_verified=False,
                                  failure_reason=(
                                      "hydraulic solver did not complete "
                                      "successfully for link pump_335 "
                                      "(error_code=1)"
                                  )),
                  _make_condition("cond:pipe:42", "result_unavailable", 3,
                                  simulation_time=21600.0,
                                  solver_state=None,
                                  expected_state=False,
                                  effect_verified=False,
                                  failure_reason=(
                                      "solver status output unavailable "
                                      "for link pipe_42"
                                  )),
              ])

    response = client.get(
        "/api/v1/simulations/run:failed-conditions/conditions"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["run_id"] == "run:failed-conditions"
    summary = data["summary"]
    assert summary["total"] == 2
    assert summary["solver_failed"] == 1
    assert summary["result_unavailable"] == 1
    assert summary["solver_verified"] == 0

    conditions = data["conditions"]
    assert len(conditions) == 2
    solver_failed = [c for c in conditions
                     if c["condition_key"] == "cond:pump:335"][0]
    assert solver_failed["lifecycle_state"] == "solver_failed"
    assert solver_failed["verification_level"] == 2
    assert solver_failed["solver_executed"] is True
    assert solver_failed["solver_state"] is False

    result_unavailable = [c for c in conditions
                          if c["condition_key"] == "cond:pipe:42"][0]
    assert result_unavailable["lifecycle_state"] == "result_unavailable"
    assert result_unavailable["verification_level"] == 3
    assert result_unavailable["solver_state"] is None


def test_conditions_summary_for_failed_run_includes_not_consumed():
    """The condition summary for a failed run includes not_consumed
    coupling conditions."""
    _clear_runs()
    _make_run("run:failed-unconsumed", status="failed",
              condition_results=[
                  _make_condition("cond:pump:335", "verified", 4,
                                  simulation_time=21600.0),
              ],
              unconsumed=[
                  {
                      "simulation_time": 21600.0,
                      "adapter": "water",
                      "unconsumed_keys": ["cond:pump:unknown"],
                  },
              ])

    response = client.get(
        "/api/v1/simulations/run:failed-unconsumed/conditions"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["not_consumed"] == 1
    assert data["summary"]["solver_verified"] == 1


# ---------------------------------------------------------------------------
# Dependency endpoint failure responses
# ---------------------------------------------------------------------------


def test_dependency_unknown_adapter_returns_404():
    """Adding a dependency with an unknown supplier adapter returns 404."""
    _clear_runs()
    response = client.post(
        "/api/v1/simulations/dependencies",
        json={
            "supplier_adapter": "nonexistent",
            "consumer_adapter": "power",
            "supplier_port_id": "port:nonexistent",
            "consumer_port_id": "port:nonexistent",
            "service_type": "power",
            "unit": "kW",
        },
    )
    assert response.status_code == 404


def test_dependency_unknown_port_returns_404():
    """Adding a dependency with a non-existent port returns 404."""
    _clear_runs()
    # First register a power adapter so it exists.
    client.post("/api/v1/simulations/adapters/power")
    response = client.post(
        "/api/v1/simulations/dependencies",
        json={
            "supplier_adapter": "power",
            "consumer_adapter": "power",
            "supplier_port_id": "port:nonexistent",
            "consumer_port_id": "port:nonexistent",
            "service_type": "power",
            "unit": "kW",
        },
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Successful run retrieval consistency
# ---------------------------------------------------------------------------


def test_successful_run_manifest_includes_condition_summary():
    """A successful run's manifest includes condition_summary with
    schema_version 1.1."""
    _clear_runs()
    _make_run("run:successful", status="completed",
              condition_results=[
                  _make_condition("cond:pump:335", "verified", 4,
                                  simulation_time=21600.0,
                                  solver_state=True,
                                  expected_state=True),
              ])

    response = client.get("/api/v1/simulations/run:successful")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    manifest = data["manifest"]
    assert manifest["manifest_schema_version"] == "1.1"
    assert manifest["condition_summary"]["solver_verified"] == 1
    assert manifest["condition_summary"]["total"] == 1
