"""Simulation routes.

Endpoints for running co-simulation and retrieving run manifests.
Supports registering domain adapters and cross-sector dependencies
before executing a coordinated simulation run.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.transport import TransportAdapter
from inframesh.adapters.water import WaterAdapter
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId
from inframesh.domain.units import KILOWATT, KILOPASCAL, UNITLESS
from inframesh.persistence.database import SessionLocal
from inframesh.persistence.repository import (
    create_adapter,
    create_run,
    get_adapter,
    get_run,
    list_runs as repo_list_runs,
)
from inframesh.persistence.models import SimulationRun
from inframesh.simulation.coordinator import (
    SimulationCoordinator,
    CoordinatorConfig,
)

router = APIRouter()

# In-memory run store
_runs: dict[str, Any] = {}

# In-memory adapter registry: name -> built adapter
_adapters: dict[str, Any] = {}

# Adapter factory: name -> constructor
_ADAPTER_FACTORIES: dict[str, Any] = {
    "power": PowerAdapter,
    "water": WaterAdapter,
    "transport": TransportAdapter,
}


@router.post("/adapters/{name}", response_model=dict[str, Any])
async def register_adapter(name: str) -> dict[str, Any]:
    """Register a built synthetic adapter by type name.

    Instantiates the adapter, builds it from synthetic fixture data,
    and stores it for use in subsequent simulation runs.
    """
    if name not in _ADAPTER_FACTORIES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown adapter type '{name}'. Available: "
            f"{', '.join(sorted(_ADAPTER_FACTORIES))}",
        )
    if name in _adapters:
        raise HTTPException(
            status_code=409,
            detail=f"Adapter '{name}' is already registered.",
        )

    db = SessionLocal()
    try:
        existing = get_adapter(db, name)
    finally:
        db.close()
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Adapter '{name}' is already registered.",
        )

    adapter_cls = _ADAPTER_FACTORIES[name]
    adapter = adapter_cls()
    result = adapter.build()
    if result.status != "ready":
        raise HTTPException(
            status_code=500,
            detail=f"Adapter '{name}' build failed: {result.errors}",
        )

    _adapters[name] = adapter

    # Persist adapter metadata durably.
    db = SessionLocal()
    try:
        create_adapter(
            db,
            {
                "name": name,
                "solver_name": adapter.solver_name,
                "domain": adapter.domain.value,
                "status": adapter.status.value,
                "port_count": len(result.ports),
            },
        )
    finally:
        db.close()

    return {
        "name": name,
        "status": result.status,
        "asset_count": len(result.assets),
        "port_count": len(result.ports),
        "solver_name": adapter.solver_name,
    }


@router.get("/adapters", response_model=list[dict[str, Any]])
async def list_adapters() -> list[dict[str, Any]]:
    """List registered adapters and their port summaries."""
    out: list[dict[str, Any]] = []
    for name, adapter in _adapters.items():
        result = adapter.last_result()
        ports = result.ports if result is not None else []
        out.append(
            {
                "name": name,
                "solver_name": adapter.solver_name,
                "domain": adapter.domain.value,
                "status": adapter.status.value,
                "port_count": len(ports),
                "ports": [
                    {
                        "port_id": p.port_id.value,
                        "asset_id": p.asset_id.value,
                        "service_type": p.service_type,
                        "direction": p.direction.value,
                        "availability": p.availability,
                    }
                    for p in ports
                ],
            }
        )
    return out


@router.post("/dependencies", response_model=dict[str, Any])
async def add_dependency(payload: dict[str, Any]) -> dict[str, Any]:
    """Add a cross-sector dependency between two registered adapters.

    Expected JSON body::

        {
          "supplier_adapter": "power",
          "supplier_asset_id": "asset:...",
          "supplier_port_name": "supply_mw",
          "consumer_adapter": "water",
          "consumer_asset_id": "asset:...",
          "consumer_port_name": "water_flow",
          "service_type": "power",
          "unit": "kW",
          "response_function": "proportional",
          "fail_threshold": 0.3,
          "restore_threshold": 0.6,
          "delay_seconds": 0.0
        }
    """
    supplier_adapter_name = payload.get("supplier_adapter")
    consumer_adapter_name = payload.get("consumer_adapter")

    if supplier_adapter_name not in _adapters:
        raise HTTPException(
            status_code=404,
            detail=f"Supplier adapter '{supplier_adapter_name}' not registered.",
        )
    if consumer_adapter_name not in _adapters:
        raise HTTPException(
            status_code=404,
            detail=f"Consumer adapter '{consumer_adapter_name}' not registered.",
        )

    supplier_adapter = _adapters[supplier_adapter_name]
    consumer_adapter = _adapters[consumer_adapter_name]

    supplier_result = supplier_adapter.last_result()
    consumer_result = consumer_adapter.last_result()
    if supplier_result is None or consumer_result is None:
        raise HTTPException(
            status_code=500, detail="Adapter results not available."
        )

    supplier_ports = {p.port_id.value: p for p in supplier_result.ports}
    consumer_ports = {p.port_id.value: p for p in consumer_result.ports}

    supplier_port_id = payload.get("supplier_port_id")
    consumer_port_id = payload.get("consumer_port_id")

    if supplier_port_id not in supplier_ports:
        raise HTTPException(
            status_code=404,
            detail=f"Supplier port '{supplier_port_id}' not found on "
            f"adapter '{supplier_adapter_name}'.",
        )
    if consumer_port_id not in consumer_ports:
        raise HTTPException(
            status_code=404,
            detail=f"Consumer port '{consumer_port_id}' not found on "
            f"adapter '{consumer_adapter_name}'.",
        )

    supplier_port = supplier_ports[supplier_port_id]
    consumer_port = consumer_ports[consumer_port_id]

    service_type = payload.get("service_type", "power")
    unit_str = payload.get("unit", "kW")
    unit_map = {"kW": KILOWATT, "kPa": KILOPASCAL, "1": UNITLESS}
    unit = unit_map.get(unit_str, KILOWATT)

    dep = Dependency(
        dependency_id=DependencyId(
            f"dep:{supplier_adapter_name}:{consumer_adapter_name}"
        ),
        supplier_asset_id=AssetId(supplier_port.asset_id.value),
        consumer_asset_id=AssetId(consumer_port.asset_id.value),
        supplier_port_id=supplier_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type=service_type,
        unit=unit,
        response_function=DependencyResponse(
            payload.get("response_function", "proportional")
        ),
        delay_seconds=float(payload.get("delay_seconds", 0.0)),
        fail_threshold=(
            float(payload["fail_threshold"])
            if payload.get("fail_threshold") is not None
            else None
        ),
        restore_threshold=(
            float(payload["restore_threshold"])
            if payload.get("restore_threshold") is not None
            else None
        ),
        backup_endurance_hours=(
            float(payload["backup_endurance_hours"])
            if payload.get("backup_endurance_hours") is not None
            else None
        ),
    )

    # Validate port ownership, direction, service type and units.
    all_ports = {p.port_id: p for p in supplier_result.ports + consumer_result.ports}
    try:
        dep.validate(all_ports)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Create a coordinator with the registered adapters and dependencies.
    coordinator = SimulationCoordinator(
        CoordinatorConfig(
            horizon_seconds=int(payload.get("horizon_seconds", 3600)),
            macro_step_seconds=int(payload.get("macro_step_seconds", 300)),
            seed=(
                int(payload["seed"]) if payload.get("seed") is not None else None
            ),
            enable_dependencies=True,
        )
    )
    coordinator.register_adapter(supplier_adapter_name, supplier_adapter)
    coordinator.register_adapter(consumer_adapter_name, consumer_adapter)
    coordinator.add_dependency(dep)

    try:
        manifest = coordinator.run(scenario_hash="api-dependency-run")
    except RuntimeError as exc:
        manifest = coordinator.manifest()
        run_id = manifest.run_id
        db = SessionLocal()
        try:
            create_run(db, manifest.to_dict())
        finally:
            db.close()
        _runs[run_id] = {
            "manifest": manifest,
            "status": coordinator.status.value,
        }
        raise HTTPException(
            status_code=400,
            detail={"error": str(exc), "run_id": run_id},
        )

    run_id = manifest.run_id
    db = SessionLocal()
    try:
        create_run(db, manifest.to_dict())
    finally:
        db.close()
    _runs[run_id] = {
        "manifest": manifest,
        "status": coordinator.status.value,
        "dependency_evaluations": len(coordinator.dependency_evaluations),
        "port_availability": {
            str(pid): avail
            for pid, avail in coordinator.port_availability.items()
        },
    }

    return {
        "run_id": run_id,
        "status": coordinator.status.value,
        "simulation_end_time": manifest.simulation_end_time,
        "events_processed": coordinator.events_processed,
        "manifest_hash": manifest.manifest_hash(),
        "dependency_evaluations": len(coordinator.dependency_evaluations),
        "ports_reduced_availability": manifest.ports_reduced_availability,
        "failed_ports": manifest.failed_ports,
    }


@router.post("/run", response_model=dict[str, Any])
async def run_simulation(
    horizon_seconds: int = 3600,
    macro_step_seconds: int = 300,
    seed: int | None = None,
) -> dict[str, Any]:
    """Run a co-simulation with registered adapters.

    If adapters have been registered via POST /simulations/adapters/{name},
    they are included in the run. Otherwise the run executes with no
    adapters (baseline coordinator execution).
    """
    config = CoordinatorConfig(
        horizon_seconds=horizon_seconds,
        macro_step_seconds=macro_step_seconds,
        seed=seed,
    )
    coordinator = SimulationCoordinator(config)

    # Register any previously registered adapters.
    for name, adapter in _adapters.items():
        coordinator.register_adapter(name, adapter)

    try:
        manifest = coordinator.run(scenario_hash="api-run")
    except RuntimeError as exc:
        manifest = coordinator.manifest()
        run_id = manifest.run_id
        db = SessionLocal()
        try:
            create_run(db, manifest.to_dict())
        finally:
            db.close()
        _runs[run_id] = {
            "manifest": manifest,
            "status": coordinator.status.value,
        }
        raise HTTPException(
            status_code=400,
            detail={"error": str(exc), "run_id": run_id},
        )

    run_id = manifest.run_id
    db = SessionLocal()
    try:
        create_run(db, manifest.to_dict())
    finally:
        db.close()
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
    # Check in-memory store first (backward compatibility with tests and
    # in-process callers), then fall back to durable storage.
    if run_id in _runs:
        run = _runs[run_id]
        manifest = run["manifest"]
        response = {
            "run_id": run_id,
            "status": run["status"],
            "manifest": manifest.to_dict(),
        }
        if "dependency_evaluations" in run:
            response["dependency_evaluations"] = run["dependency_evaluations"]
        if "port_availability" in run:
            response["port_availability"] = run["port_availability"]
        return response

    db = SessionLocal()
    try:
        run = get_run(db, run_id)
    finally:
        db.close()
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    response = {
        "run_id": run.run_id,
        "status": run.status,
        "manifest": {
            column.name: getattr(run, column.name)
            for column in SimulationRun.__table__.columns
        },
    }
    return response


@router.get("/", response_model=list[dict[str, Any]])
async def list_simulations() -> list[dict[str, Any]]:
    """List all simulation runs."""
    db = SessionLocal()
    try:
        runs = repo_list_runs(db)
    finally:
        db.close()
    return [
        {
            "run_id": run.run_id,
            "status": run.status,
            "manifest_hash": run.manifest_hash,
        }
        for run in runs
    ]
