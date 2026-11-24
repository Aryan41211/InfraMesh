"""Restart-persistence test for WP-C.

Verifies that simulation run data persists across API restarts.
"""

import pytest
from fastapi.testclient import TestClient

from inframesh.api.main import app
from inframesh.api.routes.simulations import _adapters


@pytest.fixture(autouse=True)
def isolated_adapter_registry():
    """Give each API restart test a clean runtime adapter registry.

    The registry is process-global in the application, so earlier API tests
    can leave adapters registered. A simulated restart must begin from the
    same empty registry as a newly started process.
    """
    original = dict(_adapters)
    _adapters.clear()
    try:
        yield
    finally:
        _adapters.clear()
        _adapters.update(original)


def test_persistence_across_restart():
    """Run created via API persists in SQLite and is retrievable after
    a simulated restart (new TestClient instance).
    """
    client = TestClient(app)

    # 1. Register adapters
    r = client.post("/api/v1/simulations/adapters/power")
    assert r.status_code == 200, r.text
    print("1. Power adapter registered")

    r = client.post("/api/v1/simulations/adapters/water")
    assert r.status_code == 200, r.text
    print("2. Water adapter registered")

    # 2. Run a simulation
    r = client.post(
        "/api/v1/simulations/run",
        json={"horizon_seconds": 7200, "macro_step_seconds": 3600, "seed": 42},
    )
    assert r.status_code == 200, r.text
    run_data = r.json()
    run_id = run_data["run_id"]
    manifest_hash = run_data["manifest_hash"]
    status = run_data["status"]
    print(f"3. Run created: run_id={run_id}, status={status}, manifest_hash={manifest_hash}")

    # 3. Retrieve the run
    r = client.get(f"/api/v1/simulations/{run_id}")
    assert r.status_code == 200, r.text
    manifest = r.json()["manifest"]
    manifest_hash_before = manifest["manifest_hash"]
    assert manifest_hash_before == manifest_hash
    print(f'4. Run retrieved, manifest_hash={manifest_hash_before}')

    # 4. List runs
    r = client.get("/api/v1/simulations/")
    assert r.status_code == 200
    runs = r.json()
    assert any(run["run_id"] == run_id for run in runs)
    print(f"5. Run found in list of {len(runs)} runs")

    # 5. Simulate restart - new TestClient
    client2 = TestClient(app)

    # 6. Retrieve the run after restart
    r = client2.get(f"/api/v1/simulations/{run_id}")
    assert r.status_code == 200, r.text
    manifest_after = r.json()["manifest"]
    manifest_hash_after = manifest_after["manifest_hash"]
    print(f"6. Post-restart manifest hash: {manifest_hash_after}")
    assert manifest_hash_after == manifest_hash
    assert manifest_hash_after == manifest_hash_before

    print("PASS: Restart-persistence verified!")
