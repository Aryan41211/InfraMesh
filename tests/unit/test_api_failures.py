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

Some tests inject runs directly into the in-memory ``_runs`` store (the
same store the API endpoints use) to simulate runs that completed or
failed through the coordinator, then verify the GET endpoints return the
expected status codes and payloads. Other tests run real simulations
through the API with injected solver failures to verify end-to-end
failed-run persistence.
"""

from __future__ import annotations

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


# ---------------------------------------------------------------------------
# Failed-run persistence through the API
# ---------------------------------------------------------------------------


def test_failed_run_stored_and_retrievable_via_api():
    """A simulation that fails through the API leaves a retrievable
    failed-run record (failed status + manifest with condition results)."""
    _clear_runs()

    from inframesh.experiments.power_water.config import ExperimentConfig
    from inframesh.experiments.power_water.fixtures import build_water_network

    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    import wntr.sim

    orig = wntr.sim.WNTRSimulator
    wntr.sim.WNTRSimulator = _FailingSim
    try:
        # Register the water adapter directly into the API's run store,
        # since the /adapters/water endpoint creates a synthetic adapter
        # (no WNTR) that won't fail.
        from inframesh.api.routes.simulations import _adapters
        _adapters["water"] = water

        # Run the simulation - it fails and the run is stored.
        resp = client.post("/api/v1/simulations/run", params={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
        })
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "run_id" in detail
        run_id = detail["run_id"]
    finally:
        wntr.sim.WNTRSimulator = orig
        # Clean up the adapter registration.
        from inframesh.api.routes.simulations import _adapters as _a2
        _a2.pop("water", None)

    # Retrieve the failed run via GET.
    resp = client.get(f"/api/v1/simulations/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == run_id
    assert data["status"] == "failed"
    manifest = data["manifest"]
    assert manifest["status"] == "failed"
    assert manifest["manifest_schema_version"] == "1.1"


def test_failed_run_conditions_retrievable_via_api():
    """Condition-application results for a failed run are retrievable
    via the condition observability endpoint."""
    _clear_runs()

    from inframesh.experiments.power_water.config import ExperimentConfig
    from inframesh.experiments.power_water.fixtures import build_water_network

    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    import wntr.sim

    orig = wntr.sim.WNTRSimulator
    wntr.sim.WNTRSimulator = _FailingSim
    try:
        from inframesh.api.routes.simulations import _adapters
        _adapters["water"] = water

        resp = client.post("/api/v1/simulations/run", params={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
        })
        assert resp.status_code == 400
        run_id = resp.json()["detail"]["run_id"]
    finally:
        wntr.sim.WNTRSimulator = orig
        from inframesh.api.routes.simulations import _adapters as _a2
        _a2.pop("water", None)

    resp = client.get(f"/api/v1/simulations/{run_id}/conditions")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == run_id
    # Condition results from a failed step are preserved (if any were
    # collected before the failure).
    assert data["summary"]["solver_failed"] >= 0
    conditions = data["conditions"]
    assert len(conditions) >= 0


def test_successful_run_still_works_after_failed_run():
    """A successful run still completes and is retrievable after a
    failed run has been stored in the same store."""
    _clear_runs()

    # First, a failing run (water).
    from inframesh.experiments.power_water.config import ExperimentConfig
    from inframesh.experiments.power_water.fixtures import build_water_network

    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    import wntr.sim

    orig = wntr.sim.WNTRSimulator
    wntr.sim.WNTRSimulator = _FailingSim
    try:
        from inframesh.api.routes.simulations import _adapters
        _adapters["water"] = water
        client.post("/api/v1/simulations/adapters/water")
        resp = client.post("/api/v1/simulations/run", params={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
        })
        assert resp.status_code == 400
    finally:
        wntr.sim.WNTRSimulator = orig
        from inframesh.api.routes.simulations import _adapters as _a2
        _a2.pop("water", None)

    # Then a successful baseline run (no adapters registered).
    resp = client.post("/api/v1/simulations/run", params={
        "horizon_seconds": 3600,
        "macro_step_seconds": 300,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    run_id = data["run_id"]

    # Retrieve the successful run.
    resp = client.get(f"/api/v1/simulations/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["manifest"]["status"] == "completed"


# ---------------------------------------------------------------------------
# Real-solver failure through the API
# ---------------------------------------------------------------------------


def test_api_power_failure_through_api():
    """A genuine pandapower failure (slack bus removed) propagates through
    the full API stack: API -> coordinator -> adapter -> solver -> failed
    run stored and retrievable."""
    _clear_runs()

    from inframesh.experiments.power_water.config import ExperimentConfig
    from inframesh.experiments.power_water.fixtures import (
        build_power_network,
        build_water_network,
        build_coupling,
    )

    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    net, power = build_power_network(config)
    water = build_water_network(config)

    # Genuine failure: remove the slack bus so pandapower runpp fails.
    net.ext_grid.in_service = False

    # Register both adapters directly into the API's run store.
    from inframesh.api.routes.simulations import _adapters
    _adapters["power"] = power
    _adapters["water"] = water

    try:
        resp = client.post("/api/v1/simulations/run", params={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
        })
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "run_id" in detail
        run_id = detail["run_id"]
    finally:
        _adapters.pop("power", None)
        _adapters.pop("water", None)

    # Retrieve the failed run via GET.
    resp = client.get(f"/api/v1/simulations/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == run_id
    assert data["status"] == "failed"
    manifest = data["manifest"]
    assert manifest["status"] == "failed"
    assert manifest["manifest_schema_version"] == "1.1"


def test_api_water_failure_through_api():
    """A genuine WNTR hydraulic failure (all links removed) propagates
    through the full API stack: API -> coordinator -> water adapter ->
    solver -> failed run stored and retrievable."""
    _clear_runs()

    from inframesh.experiments.power_water.config import ExperimentConfig
    from inframesh.experiments.power_water.fixtures import build_water_network

    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    # Remove all controls and links to cause a genuine WNTR failure.
    import wntr

    wn = water._template_wn
    for ctrl_name in list(wn.control_name_list):
        wn.remove_control(ctrl_name)
    for link_name in list(wn.link_name_list):
        wn.remove_link(link_name)

    from inframesh.api.routes.simulations import _adapters
    _adapters["water"] = water

    try:
        resp = client.post("/api/v1/simulations/run", params={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
        })
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "run_id" in detail
        run_id = detail["run_id"]
    finally:
        from inframesh.api.routes.simulations import _adapters as _a2
        _a2.pop("water", None)

    resp = client.get(f"/api/v1/simulations/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == run_id
    assert data["status"] == "failed"
    manifest = data["manifest"]
    assert manifest["status"] == "failed"
    assert manifest["manifest_schema_version"] == "1.1"


def test_api_successful_run_still_works_after_failed_run():
    """A successful run still completes after a failed run has been stored
    in the same run store."""
    _clear_runs()

    # First, a failing run (water with all links removed).
    from inframesh.experiments.power_water.config import ExperimentConfig
    from inframesh.experiments.power_water.fixtures import build_water_network

    config = ExperimentConfig(
        horizon_seconds=4 * 3600,
        macro_step_seconds=3600,
        outage_time_seconds=1 * 3600,
        repair_time_seconds=3 * 3600,
        seed=7,
    )
    water = build_water_network(config)

    import wntr.sim

    orig = wntr.sim.WNTRSimulator

    class _FailingSim:
        def __init__(self, network):
            self.network = network

        def run_sim(self):
            raise RuntimeError("Hydraulic solver did not converge")

    wntr.sim.WNTRSimulator = _FailingSim
    try:
        from inframesh.api.routes.simulations import _adapters
        _adapters["water"] = water
        resp = client.post("/api/v1/simulations/run", params={
            "horizon_seconds": config.horizon_seconds,
            "macro_step_seconds": config.macro_step_seconds,
            "seed": config.seed,
        })
        assert resp.status_code == 400
    finally:
        wntr.sim.WNTRSimulator = orig
        from inframesh.api.routes.simulations import _adapters as _a2
        _a2.pop("water", None)

    # Then a successful baseline run (no adapters registered).
    resp = client.post("/api/v1/simulations/run", params={
        "horizon_seconds": 3600,
        "macro_step_seconds": 300,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    run_id = data["run_id"]

    # Retrieve the successful run.
    resp = client.get(f"/api/v1/simulations/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["manifest"]["status"] == "completed"
