"""InfraMesh FastAPI application.

Creates the FastAPI app with REST endpoints for asset inspection,
scenario management, simulation execution, and results retrieval.

Designed per architecture/system_architecture.md:
- api/ — request/response validation and application-service delegation only.
- No physical solver logic in the API layer; delegates to domain/
  and adapters/ packages.
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from inframesh.api.routes import assets, conditions, scenarios, simulations, metrics, recovery

# Local development origins. Override with a comma-separated
# INFRAMESH_CORS_ORIGINS environment variable (see .env.example); the
# wildcard is deliberately not used so credentialed browser requests cannot
# be answered for arbitrary sites.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def cors_origins() -> list[str]:
    """Return the configured CORS allow-list (comma separated)."""
    raw = os.environ.get("INFRAMESH_CORS_ORIGINS", "")
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


app = FastAPI(
    title="InfraMesh API",
    description=(
        "Simulation-first urban infrastructure testbed API. Not a live "
        "operational digital twin or validated city model."
    ),
    version="1.0.0",
)

# CORS middleware for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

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
app.include_router(metrics.router, prefix="/api/v1/metrics", tags=["metrics"])
app.include_router(
    recovery.router, prefix="/api/v1/recovery", tags=["recovery"]
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    """Root endpoint with API information."""
    return {
        "name": "InfraMesh API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
