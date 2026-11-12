"""Tests for the FastAPI API.

Tests verify:
* Health check endpoint
* Asset CRUD operations
* Scenario CRUD and event management
* Scenario execution
* Simulation run
* Metrics computation (resilience, deficit, T90)
"""

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


# ---------------------------------------------------------------------------
# Health and root
# ---------------------------------------------------------------------------


def test_health():
    """Health check endpoint returns healthy."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_root():
    """Root endpoint returns API info."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["name"] == "InfraMesh API"


# ---------------------------------------------------------------------------
# Asset routes
# ---------------------------------------------------------------------------


def test_list_assets_empty():
    """List assets returns empty list when the in-memory store is empty."""
    from api.routes.assets import _assets

    _assets.clear()
    response = client.get("/api/v1/assets/")
    assert response.status_code == 200
    assert response.json() == []


def test_create_and_get_asset():
    """Create an asset and retrieve it."""
    asset_data = {
        "asset_id": "asset:test-1",
        "domain": "power",
        "asset_type": "bus",
        "label": "Test Bus",
        "status": "active",
        "provenance": "synthetic",
        "properties": {"nominal_voltage_kv": 132.0},
    }
    response = client.post("/api/v1/assets/", json=asset_data)
    assert response.status_code == 201
    assert response.json()["asset_id"] == "asset:test-1"

    response = client.get("/api/v1/assets/asset:test-1")
    assert response.status_code == 200
    assert response.json()["label"] == "Test Bus"
    assert response.json()["properties"]["nominal_voltage_kv"] == 132.0


def test_list_assets_by_domain():
    """List assets filtered by domain."""
    response = client.get("/api/v1/assets/?domain=power")
    assert response.status_code == 200
    assets = response.json()
    assert all(a["domain"] == "power" for a in assets)


def test_get_nonexistent_asset():
    """Get nonexistent asset returns 404."""
    response = client.get("/api/v1/assets/asset:nonexistent")
    assert response.status_code == 404


def test_list_domains():
    """List domains endpoint."""
    response = client.get("/api/v1/assets/domains/")
    assert response.status_code == 200
    domains = response.json()
    assert "power" in domains
    assert "water" in domains


# ---------------------------------------------------------------------------
# Scenario routes
# ---------------------------------------------------------------------------


def test_list_scenarios_empty():
    """List scenarios returns empty list initially."""
    response = client.get("/api/v1/scenarios/")
    assert response.status_code == 200
    assert response.json() == []


def test_create_and_get_scenario():
    """Create a scenario and retrieve it."""
    scenario_data = {
        "scenario_id": "scenario:test-1",
        "title": "Test Scenario",
        "description": "A test scenario",
        "horizon_seconds": 3600.0,
    }
    response = client.post("/api/v1/scenarios/", json=scenario_data)
    assert response.status_code == 201
    assert response.json()["scenario_id"] == "scenario:test-1"

    response = client.get("/api/v1/scenarios/scenario:test-1")
    assert response.status_code == 200
    assert response.json()["title"] == "Test Scenario"


def test_add_scenario_event():
    """Add an event to a scenario."""
    event_data = {
        "event_id": "evt:test-1",
        "simulation_time": 300.0,
        "event_type": "power_disruption",
        "target_asset_id": "asset:gen_a",
    }
    response = client.post(
        "/api/v1/scenarios/scenario:test-1/events", json=event_data
    )
    assert response.status_code == 200
    assert response.json()["event_id"] == "evt:test-1"


def test_run_scenario():
    """Run a scenario."""
    response = client.post("/api/v1/scenarios/scenario:test-1/run")
    assert response.status_code == 200
    data = response.json()
    assert data["scenario_id"] == "scenario:test-1"
    assert data["run_mode"] == "isolated"
    assert "run_hash" in data


def test_get_nonexistent_scenario():
    """Get nonexistent scenario returns 404."""
    response = client.get("/api/v1/scenarios/scenario:nonexistent")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Simulation routes
# ---------------------------------------------------------------------------


def test_run_simulation():
    """Run a co-simulation."""
    response = client.post(
        "/api/v1/simulations/run",
        params={"horizon_seconds": 600, "macro_step_seconds": 300},
    )
    assert response.status_code == 200
    data = response.json()
    assert "run_id" in data
    assert data["status"] == "completed"
    assert "manifest_hash" in data


def test_get_simulation():
    """Get a simulation run by ID."""
    # First create a run
    create_response = client.post(
        "/api/v1/simulations/run",
        params={"horizon_seconds": 300, "macro_step_seconds": 300},
    )
    run_id = create_response.json()["run_id"]

    response = client.get(f"/api/v1/simulations/{run_id}")
    assert response.status_code == 200
    assert response.json()["run_id"] == run_id


def test_list_simulations():
    """List simulation runs."""
    response = client.get("/api/v1/simulations/")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


# ---------------------------------------------------------------------------
# Metrics routes
# ---------------------------------------------------------------------------


def test_compute_resilience():
    """Compute resilience metrics."""
    metric_data = {
        "service_id": "service:test",
        "baseline_availability": 1.0,
        "points": [
            {"time": 0.0, "availability": 1.0},
            {"time": 500.0, "availability": 0.5},
            {"time": 1000.0, "availability": 1.0},
        ],
        "horizon_seconds": 1000.0,
    }
    response = client.post("/api/v1/metrics/resilience", json=metric_data)
    assert response.status_code == 200
    data = response.json()
    assert data["service_id"] == "service:test"
    assert data["resilience_score"] > 0.0
    assert data["resilience_score"] <= 1.0


def test_compute_deficit():
    """Compute deficit metrics."""
    metric_data = {
        "service_id": "service:test",
        "baseline_availability": 1.0,
        "points": [
            {"time": 0.0, "availability": 1.0},
            {"time": 500.0, "availability": 0.5},
            {"time": 1000.0, "availability": 1.0},
        ],
        "horizon_seconds": 1000.0,
    }
    response = client.post("/api/v1/metrics/deficit", json=metric_data)
    assert response.status_code == 200
    data = response.json()
    assert data["service_id"] == "service:test"
    assert data["max_deficit"] == 0.5


def test_compute_t90():
    """Compute T90 recovery time."""
    metric_data = {
        "service_id": "service:test",
        "baseline_availability": 1.0,
        "points": [
            {"time": 0.0, "availability": 1.0},
            {"time": 100.0, "availability": 0.3},
            {"time": 500.0, "availability": 1.0},
        ],
        "threshold_fraction": 0.9,
        "dwell_seconds": 0.0,
    }
    response = client.post("/api/v1/metrics/t90", json=metric_data)
    assert response.status_code == 200
    data = response.json()
    assert data["service_id"] == "service:test"
    assert data["recovered"] is True
    assert data["t90_seconds"] is not None
