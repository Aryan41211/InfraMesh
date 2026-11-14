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

from inframesh.api.main import app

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
    from inframesh.api.routes.assets import _assets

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
# Adapter registration and dependency-driven simulation
# ---------------------------------------------------------------------------


def test_register_adapter():
    """Register a synthetic power adapter via the API."""
    response = client.post("/api/v1/simulations/adapters/power")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "power"
    assert data["status"] == "ready"
    assert data["asset_count"] > 0
    assert data["port_count"] > 0
    assert data["solver_name"] == "pandapower"


def test_register_adapter_unknown_type():
    """Registering an unknown adapter type returns 404."""
    response = client.post("/api/v1/simulations/adapters/nonexistent")
    assert response.status_code == 404


def test_register_adapter_duplicate():
    """Registering the same adapter twice returns 409."""
    client.post("/api/v1/simulations/adapters/water")
    response = client.post("/api/v1/simulations/adapters/water")
    assert response.status_code == 409


def test_list_adapters():
    """List registered adapters with port summaries."""
    client.post("/api/v1/simulations/adapters/transport")
    response = client.get("/api/v1/simulations/adapters")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    transport = next(a for a in data if a["name"] == "transport")
    assert transport["solver_name"] == "NetworkX"
    assert transport["port_count"] > 0


def test_run_with_registered_adapters():
    """Running a simulation with registered adapters includes them."""
    # Clear any previously registered adapters by registering fresh ones.
    client.post("/api/v1/simulations/adapters/power")
    client.post("/api/v1/simulations/adapters/water")
    client.post("/api/v1/simulations/adapters/transport")

    response = client.post(
        "/api/v1/simulations/run",
        params={"horizon_seconds": 600, "macro_step_seconds": 300},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert "run_id" in data
    assert "manifest_hash" in data


def test_run_with_dependency_propagation():
    """Running a simulation with cross-sector dependency records evaluations."""
    # Register power adapter (has supply_mw PROVIDES and demand_mw CONSUMES ports)
    client.post("/api/v1/simulations/adapters/power")

    # Look up port IDs from the adapter listing
    adapters = client.get("/api/v1/simulations/adapters").json()
    power = next(a for a in adapters if a["name"] == "power")
    ports = {p["service_type"] + ":" + p["direction"]: p["port_id"] for p in power["ports"]}
    supply_port_id = ports["power:provides"]  # could be bus or gen, either works
    demand_port_id = ports["power:consumes"]

    # Add a dependency: power supply port -> power demand port
    dep_payload = {
        "supplier_adapter": "power",
        "supplier_port_id": supply_port_id,
        "consumer_adapter": "power",
        "consumer_port_id": demand_port_id,
        "service_type": "power",
        "unit": "kW",
        "response_function": "proportional",
        "delay_seconds": 0.0,
    }
    response = client.post(
        "/api/v1/simulations/dependencies", json=dep_payload
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert "dependency_evaluations" in data
    assert data["dependency_evaluations"] > 0


def test_get_simulation_includes_dependency_details():
    """Get simulation includes dependency propagation details."""
    client.post("/api/v1/simulations/adapters/power")

    adapters = client.get("/api/v1/simulations/adapters").json()
    power = next(a for a in adapters if a["name"] == "power")
    ports = {p["service_type"] + ":" + p["direction"]: p["port_id"] for p in power["ports"]}
    supply_port_id = ports["power:provides"]
    demand_port_id = ports["power:consumes"]

    dep_payload = {
        "supplier_adapter": "power",
        "supplier_port_id": supply_port_id,
        "consumer_adapter": "power",
        "consumer_port_id": demand_port_id,
        "service_type": "power",
        "unit": "kW",
        "response_function": "proportional",
        "delay_seconds": 0.0,
    }
    create_response = client.post(
        "/api/v1/simulations/dependencies", json=dep_payload
    )
    run_id = create_response.json()["run_id"]

    response = client.get(f"/api/v1/simulations/{run_id}")
    assert response.status_code == 200
    data = response.json()
    assert "dependency_evaluations" in data
    assert data["dependency_evaluations"] > 0


def test_dependency_unknown_adapter():
    """Adding a dependency with an unknown adapter returns 404."""
    response = client.post(
        "/api/v1/simulations/dependencies",
        json={
            "supplier_adapter": "nonexistent",
            "consumer_adapter": "power",
            "service_type": "power",
            "unit": "kW",
        },
    )
    assert response.status_code == 404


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


# ---------------------------------------------------------------------------
# Recovery scheduling API
# ---------------------------------------------------------------------------


def test_recovery_schedule_fifo():
    """Schedule recovery tasks with FIFO policy."""
    payload = {
        "tasks": [
            {
                "task_id": "task:1",
                "asset_id": "asset:a1",
                "required_skill": "electrical",
                "duration_hours": 4.0,
                "precedence_tasks": [],
                "asset_criticality": 0.8,
                "failure_time_hours": 0.0,
            }
        ],
        "resources": [
            {
                "resource_id": "resource:r1",
                "skill": {"name": "electrical", "proficiency": 1.0},
                "quantity": 1,
                "depot_id": "depot:d1",
            }
        ],
        "policy": "fifo",
        "depot_distances_km": {
            "depot:d1": {"asset:a1": 10.0}
        },
    }
    response = client.post("/api/v1/recovery/schedule", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["policy_type"] == "fifo"
    assert data["makespan_hours"] > 0
    assert data["total_downtime_hours"] > 0
    assert data["all_tasks_completed"] is True
    assert len(data["schedules"]) == 1
    assert data["tasks_completed"] == 1
    assert data["tasks_pending"] == 0


def test_recovery_schedule_unknown_policy():
    """Unknown recovery policy returns 400."""
    payload = {
        "tasks": [
            {
                "task_id": "task:1",
                "asset_id": "asset:a1",
                "required_skill": "electrical",
                "duration_hours": 4.0,
                "precedence_tasks": [],
            }
        ],
        "resources": [
            {
                "resource_id": "resource:r1",
                "skill": {"name": "electrical"},
                "quantity": 1,
            }
        ],
        "policy": "nonexistent",
    }
    response = client.post("/api/v1/recovery/schedule", json=payload)
    assert response.status_code == 400


def test_recovery_schedule_no_tasks():
    """No tasks provided returns 400."""
    payload = {
        "tasks": [],
        "resources": [
            {
                "resource_id": "resource:r1",
                "skill": {"name": "electrical"},
                "quantity": 1,
            }
        ],
        "policy": "fifo",
    }
    response = client.post("/api/v1/recovery/schedule", json=payload)
    assert response.status_code == 400


def test_recovery_compare_policies():
    """Compare multiple recovery policies on the same tasks."""
    payload = {
        "tasks": [
            {
                "task_id": "task:1",
                "asset_id": "asset:a1",
                "required_skill": "electrical",
                "duration_hours": 4.0,
                "precedence_tasks": [],
                "asset_criticality": 0.8,
                "failure_time_hours": 0.0,
            }
        ],
        "resources": [
            {
                "resource_id": "resource:r1",
                "skill": {"name": "electrical", "proficiency": 1.0},
                "quantity": 1,
                "depot_id": "depot:d1",
            }
        ],
        "policies": ["fifo", "shortest_duration", "criticality_first"],
    }
    response = client.post("/api/v1/recovery/compare", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "policies" in data
    assert set(data["policies"].keys()) == {"fifo", "shortest_duration", "criticality_first"}
    for name, result in data["policies"].items():
        assert "makespan_hours" in result
        assert "total_downtime_hours" in result
        assert "all_tasks_completed" in result
