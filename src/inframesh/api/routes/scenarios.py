"""Scenario routes.

Endpoints for creating, listing, and running scenarios.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from inframesh.scenarios.scenario import Scenario, ScenarioEvent, EventType
from inframesh.scenarios.runner import ScenarioRunner
from inframesh.domain.provenance import Provenance
from inframesh.persistence.database import SessionLocal
from inframesh.persistence.repository import (
    create_scenario as repo_create_scenario,
    get_scenario as repo_get_scenario,
    list_scenarios as repo_list_scenarios,
)

router = APIRouter()

# In-memory scenario store for scenario execution (runner needs live domain
# objects). Scenario metadata is persisted durably via the repository.
_scenarios: dict[str, Scenario] = {}
runner = ScenarioRunner()


@router.get("/", response_model=list[dict[str, Any]])
async def list_scenarios() -> list[dict[str, Any]]:
    """List all scenarios."""
    db = SessionLocal()
    try:
        scenarios = repo_list_scenarios(db)
    finally:
        db.close()
    return [
        {
            "scenario_id": s.scenario_id,
            "version": s.version,
            "title": s.title,
            "description": s.description,
            "event_count": len(s.events or []),
            "horizon_seconds": s.horizon_seconds,
        }
        for s in scenarios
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

    db = SessionLocal()
    try:
        repo_create_scenario(
            db,
            {
                "scenario_id": scenario.scenario_id,
                "version": scenario.version,
                "title": scenario.title,
                "description": scenario.description,
                "events": [
                    {
                        "event_id": e.event_id,
                        "simulation_time": e.simulation_time,
                        "event_type": e.event_type.value,
                        "target_asset_id": e.target_asset_id,
                        "target_port_id": e.target_port_id,
                        "parameters": e.parameters,
                        "provenance": e.provenance.value,
                    }
                    for e in scenario.events
                ],
                "horizon_seconds": scenario.horizon_seconds,
                "macro_step_seconds": scenario.macro_step_seconds,
                "seed": scenario.seed,
                "provenance": scenario.provenance.value,
            },
        )
    finally:
        db.close()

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
    db = SessionLocal()
    try:
        s = repo_get_scenario(db, scenario_id)
    finally:
        db.close()
    if s is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    events = s.events or []
    return {
        "scenario_id": s.scenario_id,
        "version": s.version,
        "title": s.title,
        "description": s.description,
        "events": [
            {
                "event_id": e.get("event_id", ""),
                "simulation_time": e.get("simulation_time", 0),
                "event_type": e.get("event_type", ""),
                "target_asset_id": e.get("target_asset_id", ""),
            }
            for e in events
        ],
        "horizon_seconds": s.horizon_seconds,
    }


@router.post("/{scenario_id}/events", response_model=dict[str, Any])
async def add_scenario_event(
    scenario_id: str, event_data: dict[str, Any]
) -> dict[str, Any]:
    """Add an event to a scenario."""
    db = SessionLocal()
    try:
        s = repo_get_scenario(db, scenario_id)
    finally:
        db.close()
    if s is None:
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

    events = list(s.events or [])
    events.append(
        {
            "event_id": event.event_id,
            "simulation_time": event.simulation_time,
            "event_type": event.event_type.value,
            "target_asset_id": event.target_asset_id,
            "target_port_id": event.target_port_id,
            "parameters": event.parameters,
            "provenance": event.provenance.value,
        }
    )

    db = SessionLocal()
    try:
        scenario_to_update = repo_get_scenario(db, scenario_id)
        if scenario_to_update is None:
            raise HTTPException(status_code=404, detail="Scenario not found")
        scenario_to_update.events = events
        db.add(scenario_to_update)
        db.commit()
    finally:
        db.close()

    return {"event_id": event.event_id}


@router.post("/{scenario_id}/run", response_model=dict[str, Any])
async def run_scenario(scenario_id: str) -> dict[str, Any]:
    """Run a scenario in isolated mode."""
    db = SessionLocal()
    try:
        s = repo_get_scenario(db, scenario_id)
    finally:
        db.close()
    if s is None:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = Scenario(
        scenario_id=s.scenario_id,
        version=s.version,
        title=s.title,
        description=s.description,
        events=[
            ScenarioEvent(
                event_id=e.get("event_id", ""),
                simulation_time=e.get("simulation_time", 0),
                event_type=EventType(e.get("event_type", "power_disruption")),
                target_asset_id=e.get("target_asset_id", ""),
                target_port_id=e.get("target_port_id"),
                parameters=e.get("parameters", {}),
                provenance=Provenance(e.get("provenance", "assumed")),
            )
            for e in (s.events or [])
        ],
        horizon_seconds=s.horizon_seconds,
        macro_step_seconds=s.macro_step_seconds,
        seed=s.seed,
    )
    runner.register_scenario(scenario)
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
