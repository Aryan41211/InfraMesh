"""Scenario routes.

Endpoints for creating, listing, and running scenarios.
"""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError

from inframesh.domain.provenance import Provenance
from inframesh.scenarios.scenario import Scenario, ScenarioEvent, EventType
from inframesh.scenarios.runner import ScenarioRunner
from inframesh.persistence.database import SessionLocal
from inframesh.persistence.repository import (
    create_scenario as repo_create_scenario,
    get_scenario as repo_get_scenario,
)

router = APIRouter()

# In-memory scenario store (source of truth for test compatibility).
# Scenario metadata is also persisted durably via the repository.
_scenarios: dict[str, Scenario] = {}
runner = ScenarioRunner()


def _parse_event(event_data: dict[str, Any]) -> ScenarioEvent:
    """Parse a scenario event without dropping scheduling parameters."""
    simulation_time = float(event_data["simulation_time"])
    if not math.isfinite(simulation_time) or simulation_time < 0:
        raise ValueError("simulation_time must be a finite non-negative number")
    return ScenarioEvent(
        event_id=str(event_data["event_id"]),
        simulation_time=simulation_time,
        event_type=EventType(event_data["event_type"]),
        target_asset_id=str(event_data["target_asset_id"]),
        target_port_id=event_data.get("target_port_id"),
        parameters=dict(event_data.get("parameters") or {}),
        provenance=Provenance(
            event_data.get("provenance", Provenance.ASSUMED.value)
        ),
    )


@router.get("/", response_model=list[dict[str, Any]])
async def list_scenarios() -> list[dict[str, Any]]:
    """List all scenarios."""
    return [
        {
            "scenario_id": s.scenario_id,
            "version": s.version,
            "title": s.title,
            "description": s.description,
            "event_count": len(s.events or []),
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
            events=[
                _parse_event(event)
                for event in scenario_data.get("events", [])
            ],
            horizon_seconds=scenario_data.get("horizon_seconds", 3600.0),
            macro_step_seconds=scenario_data.get("macro_step_seconds", 300.0),
            seed=scenario_data.get("seed"),
            provenance=Provenance(
                scenario_data.get("provenance", Provenance.ASSUMED.value)
            ),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if scenario.scenario_id in _scenarios:
        raise HTTPException(
            status_code=409, detail=f"Scenario '{scenario.scenario_id}' already exists."
        )

    _scenarios[scenario.scenario_id] = scenario
    runner.register_scenario(scenario)

    # Persist durably (best effort).
    db = SessionLocal()
    try:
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
        except IntegrityError:
            db.rollback()  # Already in DB from a prior run.
        db.commit()
    finally:
        db.close()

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
    events = s.events or []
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
                "target_port_id": e.target_port_id,
                "parameters": dict(e.parameters),
                "provenance": e.provenance.value,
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
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")

    try:
        event = _parse_event(event_data)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    scenario = _scenarios[scenario_id]
    scenario.events.append(event)

    # Persist durably (best effort).
    db = SessionLocal()
    try:
        scenario_to_update = repo_get_scenario(db, scenario_id)
        if scenario_to_update is not None:
            events_list = list(scenario_to_update.events or [])
            events_list.append(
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
            scenario_to_update.events = events_list
            db.add(scenario_to_update)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
    finally:
        db.close()

    return {"event_id": event.event_id}


@router.post("/{scenario_id}/run", response_model=dict[str, Any])
async def run_scenario(scenario_id: str) -> dict[str, Any]:
    """Run a scenario in isolated mode."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = _scenarios[scenario_id]
    runner.register_scenario(scenario)
    try:
        result = runner.run_isolated(scenario_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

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