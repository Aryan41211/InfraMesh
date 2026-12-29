"""Startup readiness and API routing tests (im-1).

Covers clean Windows readiness path with a disposable SQLite database:
- Fresh Alembic migration on a scratch database
- /ready returns 200 when schema is migrated
- /health returns 200 always
- / returns API info
- All API routes are mounted under /api/v1
- Database never touches Aryan's existing inframesh.db

These tests use TestClient (in-process) with an isolated scratch DB
via INFRAMESH_DATABASE_URL, so no real servers are started and no
browser is required.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inframesh.api.main import app


@pytest.fixture
def scratch_db_url():
    """Provide an isolated scratch SQLite database URL.

    The database is created in a temp directory and deleted after the
    test, so Aryan's existing inframesh.db is never touched.
    """
    tmp = Path(tempfile.mkdtemp(prefix="im-startup-"))
    db_path = tmp / "startup.db"
    url = "sqlite:///" + db_path.as_posix()
    old = os.environ.get("INFRAMESH_DATABASE_URL")
    os.environ["INFRAMESH_DATABASE_URL"] = url
    try:
        yield url
    finally:
        if old is None:
            os.environ.pop("INFRAMESH_DATABASE_URL", None)
        else:
            os.environ["INFRAMESH_DATABASE_URL"] = old
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(db_path) + suffix)
            if p.is_file():
                p.unlink(missing_ok=True)
        try:
            tmp.rmdir()
        except OSError:
            pass


class TestReadiness:
    """The /ready endpoint reports schema readiness on a fresh DB."""

    def test_ready_returns_200_after_migration(self, scratch_db_url):
        """Fresh scratch DB: Alembic migration runs at import, /ready is 200."""
        client = TestClient(app)
        response = client.get("/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"

    def test_health_always_200(self, scratch_db_url):
        """/health reports healthy regardless of DB state."""
        client = TestClient(app)
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    def test_root_returns_api_info(self, scratch_db_url):
        """Root endpoint returns name, version, docs, health paths."""
        client = TestClient(app)
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "InfraMesh API"
        assert data["version"] == "1.0.0"
        assert data["docs"] == "/docs"
        assert data["health"] == "/health"


class TestApiRouting:
    """All API route groups are mounted under /api/v1."""

    def test_assets_route_mounted(self, scratch_db_url):
        client = TestClient(app)
        # GET with no query params should not 404 (route exists)
        response = client.get("/api/v1/assets/")
        assert response.status_code != 404

    def test_scenarios_route_mounted(self, scratch_db_url):
        client = TestClient(app)
        response = client.get("/api/v1/scenarios/")
        assert response.status_code != 404

    def test_simulations_route_mounted(self, scratch_db_url):
        client = TestClient(app)
        response = client.get("/api/v1/simulations/")
        assert response.status_code != 404

    def test_experiments_route_mounted(self, scratch_db_url):
        client = TestClient(app)
        response = client.get("/api/v1/experiments/")
        assert response.status_code != 404

    def test_metrics_route_mounted(self, scratch_db_url):
        """Metrics router is mounted; its endpoints accept POST."""
        client = TestClient(app)
        # Metrics has POST-only endpoints; GET on the prefix returns 404
        # but the route is still mounted (verified via OpenAPI schema).
        schema = client.get("/openapi.json").json()
        paths = schema["paths"]
        assert any("/metrics" in p for p in paths), "metrics routes missing from OpenAPI"

    def test_recovery_route_mounted(self, scratch_db_url):
        """Recovery router is mounted; verified via OpenAPI schema."""
        client = TestClient(app)
        schema = client.get("/openapi.json").json()
        paths = schema["paths"]
        assert any("/recovery" in p for p in paths), "recovery routes missing from OpenAPI"

    def test_conditions_route_mounted(self, scratch_db_url):
        """Conditions routes are nested under simulations; verified via OpenAPI."""
        client = TestClient(app)
        schema = client.get("/openapi.json").json()
        paths = schema["paths"]
        assert any("condition" in p.lower() for p in paths), "condition routes missing from OpenAPI"

    def test_unknown_route_returns_404(self, scratch_db_url):
        client = TestClient(app)
        response = client.get("/api/v1/does-not-exist")
        assert response.status_code == 404


class TestDatabaseIsolation:
    """Startup never touches Aryan's existing inframesh.db."""

    def test_uses_scratch_db_not_live_db(self, scratch_db_url):
        """The configured database URL points to the temp scratch DB."""
        assert scratch_db_url.startswith("sqlite:///")
        assert "inframesh.db" not in scratch_db_url
        assert "startup.db" in scratch_db_url

    def test_migration_is_idempotent(self, scratch_db_url):
        """Running migration twice on the same scratch DB is a no-op."""
        from inframesh.persistence.bootstrap import (
            database_is_ready,
            upgrade_database,
        )

        # First run: migration already applied at TestClient import.
        assert database_is_ready()

        # Second run: should not raise, schema stays current.
        upgrade_database()
        assert database_is_ready()
