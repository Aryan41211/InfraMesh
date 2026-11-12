"""InfraMesh FastAPI application.

Creates the FastAPI app with REST endpoints for asset inspection,
scenario management, simulation execution, and results retrieval.

Designed per architecture/system_architecture.md:
- api/ — request/response validation and application-service delegation only.
- No physical solver logic in the API layer; delegates to domain/
  and adapters/ packages.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import assets, scenarios, simulations, metrics

app = FastAPI(
    title="InfraMesh API",
    description="City-Scale Critical Infrastructure Digital Twin API",
    version="1.0.0",
)

# CORS middleware for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include route routers
app.include_router(assets.router, prefix="/api/v1/assets", tags=["assets"])
app.include_router(
    scenarios.router, prefix="/api/v1/scenarios", tags=["scenarios"]
)
app.include_router(
    simulations.router, prefix="/api/v1/simulations", tags=["simulations"]
)
app.include_router(metrics.router, prefix="/api/v1/metrics", tags=["metrics"])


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
