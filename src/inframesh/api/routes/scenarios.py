"""Scenario routes.

Endpoints for creating, listing, and running scenarios.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError

from inframesh.api.schemas import (
    ScenarioCreateRequest,
    ScenarioCreateResponse,
    ScenarioDetailResponse,
    ScenarioEventCreateRequest,
    ScenarioEventCreateResponse,
    ScenarioEventResponse,
    ScenarioRunResponse,
    ScenarioSummaryResponse,
)
from inframesh.scenarios.scenario import Scenario, ScenarioEvent
from inframesh.scenarios.runner import ScenarioRunner
from inframesh.persistence.database import session_scope
from inframesh.persistence.repository import (
    create_scenario as repo_create_scenario,
    get_scenario as repo_get_scenario,
)

router = APIRouter()

# In-memory scenario store (source of truth for test compatibility).
# Scenario metadata is also persisted durably via the repository.
_scenarios: dict[str, Scenario] = {}
runner = ScenarioRunner()


def _parse_event_request(event_data: ScenarioEventCreateRequest) -> ScenarioEvent:
    """Parse a typed scenario event request into a domain event."""
    return ScenarioEvent(
        event_id=event_data.event_id,
        simulation_time=float(event_data.simulation_time),
        event_type=event_data.event_type,
        target_asset_id=event_data.target_asset_id,
        target_port_id=event_data.target_port_id,
        parameters=dict(event_data.parameters or {}),
        provenance=event_data.provenance,
    )


@router.get("/", response_model=list[ScenarioSummaryResponse])
async def list_scenarios() -> list[ScenarioSummaryResponse]:
    """List all scenarios."""
    return [
        ScenarioSummaryResponse(
            scenario_id=s.scenario_id,
            version=s.version,
            title=s.title,
            description=s.description,
            event_count=len(s.events or []),
            horizon_seconds=float(s.horizon_seconds),
        )
        for s in _scenarios.values()
    ]


@router.post("/", response_model=ScenarioCreateResponse, status_code=201)
async def create_scenario(scenario_data: ScenarioCreateRequest) -> ScenarioCreateResponse:
    """Create a new scenario."""
    try:
        scenario = Scenario(
            scenario_id=scenario_data.scenario_id,
            version=scenario_data.version,
            title=scenario_data.title,
            description=scenario_data.description,
            events=[_parse_event_request(event) for event in scenario_data.events],
            horizon_seconds=float(scenario_data.horizon_seconds),
            macro_step_seconds=float(scenario_data.macro_step_seconds),
            seed=scenario_data.seed,
            provenance=scenario_data.provenance,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if scenario.scenario_id in _scenarios:
        raise HTTPException(
            status_code=409,
            detail=f"Scenario '{scenario.scenario_id}' already exists.",
        )

    try:
        with session_scope() as db:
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
        # Legacy compatibility: a durable row from a prior process already
        # satisfies this scenario ID. Do not duplicate it.
        pass

    # Publish to the compatibility cache only after the durable write.
    _scenarios[scenario.scenario_id] = scenario
    runner.register_scenario(scenario)

    return ScenarioCreateResponse(
        scenario_id=scenario.scenario_id,
        version=scenario.version,
        title=scenario.title,
    )


@router.get("/{scenario_id}", response_model=ScenarioDetailResponse)
async def get_scenario(scenario_id: str) -> ScenarioDetailResponse:
    """Get a specific scenario by ID."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")
    s = _scenarios[scenario_id]
    events = s.events or []
    return ScenarioDetailResponse(
        scenario_id=s.scenario_id,
        version=s.version,
        title=s.title,
        description=s.description,
        horizon_seconds=float(s.horizon_seconds),
        events=[
            ScenarioEventResponse(
                event_id=e.event_id,
                simulation_time=float(e.simulation_time),
                event_type=e.event_type,
                target_asset_id=e.target_asset_id,
                target_port_id=e.target_port_id,
                parameters=dict(e.parameters),
                provenance=e.provenance,
            )
            for e in events
        ],
    )


@router.post(
    "/{scenario_id}/events",
    response_model=ScenarioEventCreateResponse,
)
async def add_scenario_event(
    scenario_id: str,
    event_data: ScenarioEventCreateRequest,
) -> ScenarioEventCreateResponse:
    """Add an event to a scenario."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")

    try:
        event = _parse_event_request(event_data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    with session_scope() as db:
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

    # Keep the compatibility cache aligned only after the durable update.
    _scenarios[scenario_id].events.append(event)

    return ScenarioEventCreateResponse(event_id=event.event_id)


@router.post("/{scenario_id}/run", response_model=ScenarioRunResponse)
async def run_scenario(scenario_id: str) -> ScenarioRunResponse:
    """Run a scenario in isolated mode."""
    if scenario_id not in _scenarios:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = _scenarios[scenario_id]
    runner.register_scenario(scenario)
    try:
        result = runner.run_isolated(scenario_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return ScenarioRunResponse(
        scenario_id=result.scenario_id,
        run_mode=result.run_mode,
        simulation_end_time=float(result.simulation_end_time),
        port_availabilities=dict(result.port_availabilities),
        service_deficits=dict(result.service_deficits),
        cumulative_deficit=float(result.cumulative_deficit),
        events_processed=int(result.events_processed),
        run_hash=result.run_hash,
        run_id=result.run_id,
    )
