"""Simulation routes.

Endpoints for running co-simulation and retrieving run manifests.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from simulation.coordinator import (
    SimulationCoordinator,
    CoordinatorConfig,
    CoordinatorStatus,
)

router = APIRouter()

# In-memory run store
_runs: dict[str, Any] = {}


@router.post("/run", response_model=dict[str, Any])
async def run_simulation(
    horizon_seconds: int = 3600,
    macro_step_seconds: int = 300,
    seed: int | None = None,
) -> dict[str, Any]:
    """Run a co-simulation with registered adapters."""
    config = CoordinatorConfig(
        horizon_seconds=horizon_seconds,
        macro_step_seconds=macro_step_seconds,
        seed=seed,
    )
    coordinator = SimulationCoordinator(config)

    try:
        manifest = coordinator.run(scenario_hash="api-run")
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    run_id = manifest.run_id
    _runs[run_id] = {
        "manifest": manifest,
        "status": coordinator.status.value,
    }

    return {
        "run_id": run_id,
        "status": coordinator.status.value,
        "simulation_end_time": manifest.simulation_end_time,
        "events_processed": coordinator.events_processed,
        "manifest_hash": manifest.manifest_hash(),
    }


@router.get("/{run_id}", response_model=dict[str, Any])
async def get_simulation(run_id: str) -> dict[str, Any]:
    """Get a simulation run by ID."""
    if run_id not in _runs:
        raise HTTPException(status_code=404, detail="Run not found")
    run = _runs[run_id]
    manifest = run["manifest"]
    return {
        "run_id": run_id,
        "status": run["status"],
        "manifest": manifest.to_dict(),
    }


@router.get("/", response_model=list[dict[str, Any]])
async def list_simulations() -> list[dict[str, Any]]:
    """List all simulation runs."""
    return [
        {
            "run_id": run_id,
            "status": run["status"],
            "manifest_hash": run["manifest"].manifest_hash(),
        }
        for run_id, run in _runs.items()
    ]
