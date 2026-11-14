"""Scenario routes.

Endpoints for creating, listing, and running scenarios.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from inframesh.scenarios.scenario import Scenario, ScenarioEvent, EventType
from inframesh.scenarios.runner import ScenarioRunner

router = APIRouter()

# In-memory stores
_scenarios: dict[str, Scenario] = {}
runner = ScenarioRunner()


@router.get("/", response_model=list[dict[str, Any]])
async def list_scenarios() -> list[dict[str, Any]]:
    """List all scenarios."""
    return [
        {
            "scenario_id": s.scenario_id,
            "version": s.version,
            "title": s.title,
            "description": s.description,
            "event_count": len(s.events),
            "horizon_seconds": s.horizon_seconds,
        }
        for s in _scenarios.values()
    ]


@router.post("/", response_model=dict[str, Any], status_code=201)
async def create_scenario(scenario_data: dict[str, Any]) -> dict[str, Any]:
    """Create a new scenario."""
    try:
        scenario = Scenario(
            scenario_id=scenario_data["scenario_id"],
            version=scenario_data.get("version", "1.0"),
            title=scenario_data["title"],
            description=scenario_data.get("description", ""),
            horizon_seconds=scenario_data.get("horizon_seconds", 3600.0),
            macro_step_seconds=scenario_data.get("macro_step_seconds", 300.0),
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    _scenarios[scenario.scenario_id] = scenario
    runner.register_scenario(scenario)
    return {
        "scenario_id": scenario.scenario_id,
        "version": scenario.version,
        "title": scenario.title,
    }


@router.get("/{scenario_id}", response_model=dict[str, Any])
async def get_scenario(scenario_id: str) -> dict[str, Any]:
    """Get a specific scenario by ID."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")
    s = _scenarios[scenario_id]
    return {
        "scenario_id": s.scenario_id,
        "version": s.version,
        "title": s.title,
        "description": s.description,
        "events": [
            {
                "event_id": e.event_id,
                "simulation_time": e.simulation_time,
                "event_type": e.event_type.value,
                "target_asset_id": e.target_asset_id,
            }
            for e in s.events
        ],
        "horizon_seconds": s.horizon_seconds,
    }


@router.post("/{scenario_id}/events", response_model=dict[str, Any])
async def add_scenario_event(
    scenario_id: str, event_data: dict[str, Any]
) -> dict[str, Any]:
    """Add an event to a scenario."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")

    try:
        event = ScenarioEvent(
            event_id=event_data["event_id"],
            simulation_time=event_data["simulation_time"],
            event_type=EventType(event_data["event_type"]),
            target_asset_id=event_data["target_asset_id"],
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    _scenarios[scenario_id].events.append(event)
    return {"event_id": event.event_id}


@router.post("/{scenario_id}/run", response_model=dict[str, Any])
async def run_scenario(scenario_id: str) -> dict[str, Any]:
    """Run a scenario in isolated mode."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")

    runner.register_scenario(_scenarios[scenario_id])
    result = runner.run_isolated(scenario_id)

    return {
        "scenario_id": result.scenario_id,
        "run_mode": result.run_mode,
        "simulation_end_time": result.simulation_end_time,
        "port_availabilities": result.port_availabilities,
        "service_deficits": result.service_deficits,
        "cumulative_deficit": result.cumulative_deficit,
        "events_processed": result.events_processed,
        "run_hash": result.run_hash,
    }
