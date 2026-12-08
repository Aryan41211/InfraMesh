"""InfraMesh FastAPI application.

Creates the FastAPI app with REST endpoints for asset inspection,
scenario management, simulation execution, and results retrieval.

Designed per architecture/system_architecture.md:
- api/ — request/response validation and application-service delegation only.
- No physical solver logic in the API layer; delegates to domain/
  and adapters/ packages.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from inframesh.api.routes import (
    assets,
    conditions,
    experiments,
    scenarios,
    simulations,
    metrics,
    recovery,
)
from inframesh.api.schemas import HealthResponse, ReadyResponse, RootResponse
from inframesh.persistence.bootstrap import database_is_ready, upgrade_database

logger = logging.getLogger(__name__)

# Local development origins. Override with a comma-separated
# INFRAMESH_CORS_ORIGINS environment variable (see .env.example); the
# wildcard is deliberately not used so credentialed browser requests cannot
# be answered for arbitrary sites.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)

# Security headers applied to every response. These are defensive headers
# that reduce the attack surface: they prevent MIME sniffing, clickjacking
# via frames, and control referrer information. HSTS is only sent when the
# request is over HTTPS (or behind a TLS-terminating proxy).
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-XSS-Protection": "0",  # legacy; CSP is the modern control
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to every HTTP response."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        # Only advertise HSTS over HTTPS (or behind a TLS-terminating proxy).
        if request.url.scheme == "https" or request.headers.get(
            "x-forwarded-proto"
        ) == "https":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response


def cors_origins() -> list[str]:
    """Return the configured CORS allow-list (comma separated)."""
    raw = os.environ.get("INFRAMESH_CORS_ORIGINS", "")
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Apply Alembic migrations before the API accepts requests."""
    try:
        upgrade_database()
    except Exception:
        logger.exception("Database bootstrap failed during API startup")
        raise
    yield


app = FastAPI(
    title="InfraMesh API",
    description=(
        "Simulation-first urban infrastructure testbed API. Not a live "
        "operational digital twin or validated city model."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# Security headers middleware (defense in depth)
app.add_middleware(SecurityHeadersMiddleware)

# Include route routers
app.include_router(assets.router, prefix="/api/v1/assets", tags=["assets"])
app.include_router(
    scenarios.router, prefix="/api/v1/scenarios", tags=["scenarios"]
)
app.include_router(
    simulations.router, prefix="/api/v1/simulations", tags=["simulations"]
)
app.include_router(
    conditions.router, prefix="/api/v1/simulations", tags=["conditions"]
)
app.include_router(
    experiments.router, prefix="/api/v1/experiments", tags=["experiments"]
)
app.include_router(metrics.router, prefix="/api/v1/metrics", tags=["metrics"])
app.include_router(
    recovery.router, prefix="/api/v1/recovery", tags=["recovery"]
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    """Health check endpoint."""
    return HealthResponse(status="healthy")


@app.get("/ready", response_model=ReadyResponse, tags=["system"])
async def ready() -> ReadyResponse:
    """Readiness check: report 503 until the database schema exists."""
    try:
        schema_ready = database_is_ready()
    except SQLAlchemyError as exc:
        logger.exception("Database readiness check failed")
        raise HTTPException(
            status_code=503, detail="Database is unavailable"
        ) from exc
    if not schema_ready:
        raise HTTPException(status_code=503, detail="Database schema is not ready")
    return ReadyResponse(status="ready")


@app.get("/", response_model=RootResponse, tags=["system"])
async def root() -> RootResponse:
    """Root endpoint with API information."""
    return RootResponse(
        name="InfraMesh API",
        version="1.0.0",
        docs="/docs",
        health="/health",
    )
