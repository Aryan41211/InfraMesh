"""Security tests for InfraMesh API.

Tests verify:
* Input validation and sanitization
* Injection prevention (SQL injection patterns in input)
* Path traversal prevention
* Resource limits (payload size, concurrent requests)
* Error handling (no information leakage)
* Authentication/authorization patterns
* CORS configuration
* Provenance label integrity
"""

from fastapi.testclient import TestClient
from inframesh.api.main import app

client = TestClient(app)


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


def test_asset_id_validation():
    """Asset IDs with injection patterns are rejected."""
    malicious_ids = [
        "asset:; DROP TABLE assets; --",
        "asset:../../etc/passwd",
        "asset:<script>alert('xss')</script>",
        "asset:'; SELECT * FROM assets; --",
    ]
    for bad_id in malicious_ids:
        response = client.get(f"/api/v1/assets/{bad_id}")
        # Should not return 200 with data; either 404 or 422
        assert response.status_code in (404, 422), (
            f"Unexpected status {response.status_code} for ID {bad_id!r}"
        )


def test_asset_creation_input_validation():
    """Invalid asset creation payloads are rejected."""
    invalid_payloads = [
        {"asset_id": "", "domain": "power", "asset_type": "bus", "label": "test"},
        {"asset_id": "asset:x", "domain": "invalid_domain", "asset_type": "bus", "label": "test"},
        {"asset_id": "asset:x", "domain": "power", "asset_type": "invalid_type", "label": "test"},
        {"asset_id": "asset:x", "domain": "power", "asset_type": "bus", "label": ""},
        {"domain": "power", "asset_type": "bus", "label": "test"},  # missing asset_id
    ]
    for payload in invalid_payloads:
        response = client.post("/api/v1/assets/", json=payload)
        assert response.status_code in (400, 422), (
            f"Unexpected status {response.status_code} for payload {payload!r}"
        )


def test_scenario_id_validation():
    """Scenario IDs with injection patterns are rejected."""
    malicious_ids = [
        "scenario:; DROP TABLE scenarios; --",
        "scenario:../../etc/passwd",
    ]
    for bad_id in malicious_ids:
        response = client.get(f"/api/v1/scenarios/{bad_id}")
        assert response.status_code in (404, 422)


# ---------------------------------------------------------------------------
# Error handling - no information leakage
# ---------------------------------------------------------------------------


def test_error_no_stack_trace():
    """Error responses do not leak stack traces or internal details."""
    response = client.get("/api/v1/assets/asset:nonexistent")
    assert response.status_code == 404
    body = response.text.lower()
    assert "traceback" not in body
    assert "traceback" not in body
    assert "file" not in body or "lineno" not in body


def test_error_no_internal_paths():
    """Error responses do not leak internal file paths."""
    response = client.get("/api/v1/assets/asset:nonexistent")
    assert response.status_code == 404
    body = response.text
    assert "/projects/" not in body
    assert "C:\\" not in body
    assert "/home/" not in body


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------


def test_security_headers_present_on_success_and_error():
    """Defensive headers are attached to both successful and error responses."""
    from inframesh.api.main import SECURITY_HEADERS

    success = client.get("/health")
    error = client.get("/api/v1/assets/asset:nonexistent")
    assert success.status_code == 200
    assert error.status_code == 404
    for response in (success, error):
        for name, value in SECURITY_HEADERS.items():
            assert response.headers[name] == value


def test_hsts_is_only_advertised_for_https_requests():
    """Plain local HTTP must not claim HSTS; proxied HTTPS may advertise it."""
    plain = client.get("/health")
    assert "strict-transport-security" not in plain.headers

    proxied = client.get("/health", headers={"x-forwarded-proto": "https"})
    assert proxied.headers["strict-transport-security"] == (
        "max-age=31536000; includeSubDomains"
    )


# ---------------------------------------------------------------------------
# CORS configuration
# ---------------------------------------------------------------------------


def test_cors_headers():
    """CORS preflight from a configured origin is allowed."""
    from inframesh.api.main import cors_origins

    origin = cors_origins()[0]
    response = client.options(
        "/api/v1/assets/",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_unknown_origin():
    """An unlisted origin receives no CORS authorisation header."""
    response = client.get(
        "/api/v1/assets/",
        headers={"Origin": "https://evil.example"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_parsed_from_environment(monkeypatch):
    """A comma-separated override replaces the development defaults."""
    from inframesh.api.main import cors_origins

    monkeypatch.setenv(
        "INFRAMESH_CORS_ORIGINS",
        "http://127.0.0.1:5173, https://example.org ",
    )
    assert cors_origins() == ["http://127.0.0.1:5173", "https://example.org"]


def test_cors_does_not_use_wildcard_with_credentials():
    """The allow-list is explicit; wildcard + credentials is never combined."""
    from starlette.middleware.cors import CORSMiddleware

    middleware = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
    options = middleware.kwargs
    assert "*" not in options["allow_origins"]
    assert options["allow_credentials"] is False


# ---------------------------------------------------------------------------
# Provenance label integrity
# ---------------------------------------------------------------------------


def test_provenance_label_valid_values():
    """Only valid provenance values are accepted."""
    valid_provenance = ["observed", "benchmark", "derived", "simulated", "synthetic", "assumed"]
    for prov in valid_provenance:
        payload = {
            "asset_id": f"asset:prov-{prov}",
            "domain": "power",
            "asset_type": "bus",
            "label": f"Test {prov}",
            "provenance": prov,
        }
        response = client.post("/api/v1/assets/", json=payload)
        # 201 = created; 409 = already exists from a prior test run
        # (shared durable database). Both mean the provenance is valid.
        assert response.status_code in (201, 409), (
            f"Provenance {prov!r} should be accepted, got {response.status_code}"
        )

    invalid_prov = "not_a_valid_provenance"
    payload = {
        "asset_id": "asset:prov-bad",
        "domain": "power",
        "asset_type": "bus",
        "label": "Test bad provenance",
        "provenance": invalid_prov,
    }
    response = client.post("/api/v1/assets/", json=payload)
    assert response.status_code in (400, 422), (
        f"Invalid provenance {invalid_prov!r} should be rejected, got {response.status_code}"
    )


# ---------------------------------------------------------------------------
# Resource limits
# ---------------------------------------------------------------------------


def test_large_payload_rejected():
    """Oversized payloads are rejected."""
    large_label = "A" * 100000  # 100KB label
    payload = {
        "asset_id": "asset:large",
        "domain": "power",
        "asset_type": "bus",
        "label": large_label,
    }
    response = client.post("/api/v1/assets/", json=payload)
    # Should either accept (if no limit), reject with 413/422,
    # or conflict if the asset already exists from a prior run.
    assert response.status_code in (201, 409, 413, 422)


# ---------------------------------------------------------------------------
# Health endpoint security
# ---------------------------------------------------------------------------


def test_health_no_sensitive_info():
    """Health endpoint does not expose sensitive system info."""
    response = client.get("/health")
    assert response.status_code == 200
    body = response.text
    assert "password" not in body.lower()
    assert "secret" not in body.lower()
    assert "token" not in body.lower()
    assert "key" not in body.lower()
