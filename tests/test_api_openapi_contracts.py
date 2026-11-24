"""OpenAPI contract tests for the FastAPI service.

These tests verify that the generated OpenAPI document exposes named request
and response models instead of generic dictionaries, so external clients and
the frontend can rely on stable schemas.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from inframesh.api.main import app

client = TestClient(app)


RESPONSE_MODELS = {
    ("/health", "get", "200"): "HealthResponse",
    ("/ready", "get", "200"): "ReadyResponse",
    ("/", "get", "200"): "RootResponse",
    ("/api/v1/assets/", "get", "200"): "AssetSummaryResponse",
    ("/api/v1/assets/", "post", "201"): "AssetCreateResponse",
    ("/api/v1/assets/map", "get", "200"): "MapAssetResponse",
    ("/api/v1/assets/{asset_id}", "get", "200"): "AssetResponse",
    ("/api/v1/scenarios/", "get", "200"): "ScenarioSummaryResponse",
    ("/api/v1/scenarios/", "post", "201"): "ScenarioCreateResponse",
    ("/api/v1/scenarios/{scenario_id}", "get", "200"): "ScenarioDetailResponse",
    (
        "/api/v1/scenarios/{scenario_id}/events",
        "post",
        "200",
    ): "ScenarioEventCreateResponse",
    ("/api/v1/scenarios/{scenario_id}/run", "post", "200"): "ScenarioRunResponse",
    (
        "/api/v1/simulations/adapters/{name}",
        "post",
        "200",
    ): "AdapterRegistrationResponse",
    ("/api/v1/simulations/adapters", "get", "200"): "AdapterSummaryResponse",
    ("/api/v1/simulations/dependencies", "post", "200"): "DependencyRunResponse",
    ("/api/v1/simulations/run", "post", "200"): "SimulationRunResponse",
    ("/api/v1/simulations/{run_id}", "get", "200"): "SimulationRunDetailResponse",
    ("/api/v1/simulations/", "get", "200"): "SimulationRunSummaryResponse",
    (
        "/api/v1/simulations/{run_id}/conditions",
        "get",
        "200",
    ): "ConditionListResponse",
    (
        "/api/v1/simulations/{run_id}/conditions/{condition_key}",
        "get",
        "200",
    ): "ConditionDetailResponse",
    ("/api/v1/metrics/resilience", "post", "200"): "ResilienceResponse",
    ("/api/v1/metrics/deficit", "post", "200"): "DeficitResponse",
    ("/api/v1/metrics/t90", "post", "200"): "T90Response",
    ("/api/v1/recovery/schedule", "post", "200"): "RecoveryScheduleResponse",
    ("/api/v1/recovery/compare", "post", "200"): "RecoveryCompareResponse",
}


REQUEST_MODELS = {
    ("/api/v1/assets/", "post"): "AssetCreateRequestApi",
    ("/api/v1/scenarios/", "post"): "ScenarioCreateRequest",
    ("/api/v1/scenarios/{scenario_id}/events", "post"): "ScenarioEventCreateRequest",
    ("/api/v1/simulations/dependencies", "post"): "DependencyCreateRequest",
    ("/api/v1/metrics/resilience", "post"): "ServiceCurveRequest",
    ("/api/v1/metrics/deficit", "post"): "ServiceCurveRequest",
    ("/api/v1/metrics/t90", "post"): "ServiceCurveRequest",
    ("/api/v1/recovery/schedule", "post"): "RecoveryScheduleRequest",
    ("/api/v1/recovery/compare", "post"): "RecoveryCompareRequest",
}


def _json_schema(schema: dict) -> str | None:
    """Return the named schema referenced by a response or list response."""
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    items = schema.get("items")
    if isinstance(items, dict) and "$ref" in items:
        return items["$ref"].rsplit("/", 1)[-1]
    return None


@pytest.mark.parametrize(
    ("path", "method", "status", "model"),
    [
        (*route, model)
        for route, model in RESPONSE_MODELS.items()
    ],
)
def test_routes_declare_named_response_models(path, method, status, model):
    """Every stable JSON endpoint exposes a named OpenAPI response schema."""
    paths = app.openapi()["paths"]
    response = paths[path][method]["responses"][status]
    schema = response["content"]["application/json"]["schema"]
    assert _json_schema(schema) == model


@pytest.mark.parametrize(
    ("path", "method", "model"),
    [(*route, model) for route, model in REQUEST_MODELS.items()],
)
def test_body_routes_declare_named_request_models(path, method, model):
    """Every JSON body endpoint exposes a named OpenAPI request schema."""
    operation = app.openapi()["paths"][path][method]
    schema = operation["requestBody"]["content"]["application/json"]["schema"]
    assert schema.get("$ref", "").rsplit("/", 1)[-1] == model


@pytest.mark.parametrize(
    "endpoint",
    ["/api/v1/metrics/resilience", "/api/v1/metrics/deficit", "/api/v1/metrics/t90"],
)
def test_metric_endpoints_reject_out_of_range_availability(endpoint):
    """Availability above one is rejected before reaching domain code."""
    response = client.post(
        endpoint,
        json={
            "service_id": "service:test",
            "points": [{"time": 0.0, "availability": 1.5}],
        },
    )
    assert response.status_code == 422
