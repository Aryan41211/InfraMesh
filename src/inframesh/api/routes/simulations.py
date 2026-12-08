"""Simulation routes.

Endpoints for running co-simulation and retrieving run manifests.
Supports registering domain adapters and cross-sector dependencies
before executing a coordinated simulation run.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import uuid
from typing import Any, Optional

from fastapi import APIRouter, HTTPException

from inframesh.adapters.power import PowerAdapter
from inframesh.adapters.transport import TransportAdapter
from inframesh.adapters.water import WaterAdapter
from inframesh.api.schemas import (
    AdapterRegistrationResponse,
    AdapterSummaryResponse,
    DependencyCreateRequest,
    DependencyRunResponse,
    SimulationRunDetailResponse,
    SimulationRunResponse,
    SimulationRunSummaryResponse,
)
from inframesh.domain.dependency import Dependency, DependencyResponse
from inframesh.domain.ids import AssetId, DependencyId
from inframesh.domain.units import KILOWATT, KILOPASCAL, UNITLESS
from inframesh.experiments.reproducibility import build_provenance
from inframesh.experiments.run_service import (
    build_run_record,
    complete_run,
    fail_run,
    register_run,
    start_run,
)
from sqlalchemy.exc import IntegrityError
from inframesh.persistence.database import session_scope
from inframesh.persistence.repository import (
    create_adapter,
    create_run,
    get_run,
    list_runs as repo_list_runs,
)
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


def _config_hash(config: CoordinatorConfig) -> str:
    """Stable content hash of the coordinator configuration inputs."""
    payload = {
        "horizon_seconds": config.horizon_seconds,
        "macro_step_seconds": config.macro_step_seconds,
        "seed": config.seed,
        "enable_dependencies": config.enable_dependencies,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _build_provenance(config: CoordinatorConfig, inputs: dict[str, Any]) -> dict[str, Any]:
    """Best-effort provenance for a simulation run.

    Git/package probing is wrapped so a missing Git binary or slow probe
    never blocks an API run; an empty provenance is still a valid record.
    """
    try:
        return build_provenance(
            config={
                "horizon_seconds": config.horizon_seconds,
                "macro_step_seconds": config.macro_step_seconds,
                "seed": config.seed,
                "enable_dependencies": config.enable_dependencies,
            },
            inputs=inputs,
            rerun_command=None,
            entry_point="inframesh.api.routes.simulations:run_simulation",
        )
    except Exception:
        return {}


def _register_and_start_run(
    *,
    run_id: str,
    benchmark_id: str,
    scenario_id: str,
    config_hash: str,
    random_seed: Optional[int],
    horizon_seconds: int,
    macro_step_seconds: int,
    scenario_hash: str,
    provenance: dict[str, Any],
) -> None:
    """Register a ``created`` run record and advance it to ``running``.

    This is the durable identity anchor for a simulation run. It happens
    before execution so the run is inspectable even if execution fails.
    """
    record = build_run_record(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        config_hash=config_hash,
        random_seed=random_seed,
        horizon_seconds=horizon_seconds,
        macro_step_seconds=macro_step_seconds,
        scenario_hash=scenario_hash,
        provenance=provenance,
    )
    register_run(record)
    start_run(run_id)


def _finalize_run(
    *,
    run_id: str,
    completed: bool,
    completed_at_utc: str,
    manifest_hash: str | None = None,
    failure_category: str | None = None,
    error_message: str | None = None,
) -> None:
    """Finalize a run record as completed or failed after execution."""
    if completed:
        complete_run(
            run_id,
            completed_at_utc=completed_at_utc,
            manifest_hash=manifest_hash,
        )
    else:
        fail_run(
            run_id,
            completed_at_utc=completed_at_utc,
            failure_category=failure_category or "RuntimeError",
            error_message=error_message or "execution failed",
            manifest_hash=manifest_hash,
        )


@router.post("/adapters/{name}", response_model=AdapterRegistrationResponse)
async def register_adapter(name: str) -> AdapterRegistrationResponse:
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

    adapter_cls = _ADAPTER_FACTORIES[name]
    adapter = adapter_cls()
    result = adapter.build()
    if result.status != "ready":
        raise HTTPException(
            status_code=500,
            detail=f"Adapter '{name}' build failed: {result.errors}",
        )

    _adapters[name] = adapter

    # Persist adapter metadata durably. A duplicate record from a prior
    # process is idempotent because the in-memory registry is the runtime
    # authority for adapter instances.
    try:
        with session_scope() as db:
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
    except IntegrityError:
        pass

    return AdapterRegistrationResponse(
        name=name,
        status=result.status,
        asset_count=len(result.assets),
        port_count=len(result.ports),
        solver_name=adapter.solver_name,
    )


@router.get("/adapters", response_model=list[AdapterSummaryResponse])
async def list_adapters() -> list[AdapterSummaryResponse]:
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


@router.post("/dependencies", response_model=DependencyRunResponse)
async def add_dependency(payload: DependencyCreateRequest) -> DependencyRunResponse:
    """Add a cross-sector dependency between two registered adapters.

    The typed request requires ``supplier_port_id`` and ``consumer_port_id``
    values from the adapter inventory and validates all numeric fields.
    """
    supplier_adapter_name = payload.supplier_adapter
    consumer_adapter_name = payload.consumer_adapter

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

    supplier_port_id = payload.supplier_port_id
    consumer_port_id = payload.consumer_port_id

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

    unit_map = {"kW": KILOWATT, "kPa": KILOPASCAL, "1": UNITLESS}
    unit = unit_map.get(payload.unit, KILOWATT)

    try:
        response_function = DependencyResponse(payload.response_function)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown response function '{payload.response_function}'.",
        ) from exc

    dep = Dependency(
        dependency_id=DependencyId(
            f"dep:{supplier_adapter_name}:{consumer_adapter_name}"
        ),
        supplier_asset_id=AssetId(supplier_port.asset_id.value),
        consumer_asset_id=AssetId(consumer_port.asset_id.value),
        supplier_port_id=supplier_port.port_id,
        consumer_port_id=consumer_port.port_id,
        service_type=payload.service_type,
        unit=unit,
        response_function=response_function,
        delay_seconds=payload.delay_seconds,
        fail_threshold=payload.fail_threshold,
        restore_threshold=payload.restore_threshold,
        backup_endurance_hours=payload.backup_endurance_hours,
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
            horizon_seconds=payload.horizon_seconds,
            macro_step_seconds=payload.macro_step_seconds,
            seed=payload.seed,
            enable_dependencies=True,
        )
    )
    coordinator.register_adapter(supplier_adapter_name, supplier_adapter)
    coordinator.register_adapter(consumer_adapter_name, consumer_adapter)
    coordinator.add_dependency(dep)

    # Durable canonical record: register before execution so the run is
    # inspectable even when execution fails. The stable run_id is shared
    # with the manifest via coordinator.run(run_id=...).
    run_id = f"run:{uuid.uuid4()}"
    config = coordinator.config
    config_hash = _config_hash(config)
    provenance = _build_provenance(config, {"scenario_hash": "api-dependency-run"})
    _register_and_start_run(
        run_id=run_id,
        benchmark_id="api:default",
        scenario_id="scenario:default",
        config_hash=config_hash,
        random_seed=config.seed,
        horizon_seconds=config.horizon_seconds,
        macro_step_seconds=config.macro_step_seconds,
        scenario_hash="api-dependency-run",
        provenance=provenance,
    )
    try:
        manifest = coordinator.run(scenario_hash="api-dependency-run", run_id=run_id)
    except RuntimeError as exc:
        manifest = coordinator.manifest()
        _finalize_run(
            run_id=run_id,
            completed=False,
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            manifest_hash=manifest.manifest_hash(),
            failure_category="RuntimeError",
            error_message=str(exc),
        )
        with session_scope() as db:
            create_run(db, manifest.to_dict())
        _runs[run_id] = {
            "manifest": manifest,
            "status": coordinator.status.value,
        }
        raise HTTPException(
            status_code=400,
            detail={"error": str(exc), "run_id": run_id},
        )

    _finalize_run(
        run_id=run_id,
        completed=True,
        completed_at_utc=datetime.now(timezone.utc).isoformat(),
        manifest_hash=manifest.manifest_hash(),
    )
    with session_scope() as db:
        create_run(db, manifest.to_dict())
    _runs[run_id] = {
        "manifest": manifest,
        "status": coordinator.status.value,
        "dependency_evaluations": len(coordinator.dependency_evaluations),
        "port_availability": {
            str(pid): avail
            for pid, avail in coordinator.port_availability.items()
        },
    }

    return DependencyRunResponse(
        run_id=run_id,
        status=coordinator.status.value,
        simulation_end_time=manifest.simulation_end_time,
        events_processed=coordinator.events_processed,
        manifest_hash=manifest.manifest_hash(),
        dependency_evaluations=len(coordinator.dependency_evaluations),
        ports_reduced_availability=manifest.ports_reduced_availability,
        failed_ports=manifest.failed_ports,
    )


@router.post("/run", response_model=SimulationRunResponse)
async def run_simulation(
    horizon_seconds: int = 3600,
    macro_step_seconds: int = 300,
    seed: int | None = None,
) -> SimulationRunResponse:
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

    # Durable canonical record: register before execution so the run is
    # inspectable even when execution fails. The stable run_id is shared
    # with the manifest via coordinator.run(run_id=...).
    run_id = f"run:{uuid.uuid4()}"
    config_hash = _config_hash(config)
    provenance = _build_provenance(config, {"scenario_hash": "api-run"})
    _register_and_start_run(
        run_id=run_id,
        benchmark_id="api:default",
        scenario_id="scenario:default",
        config_hash=config_hash,
        random_seed=config.seed,
        horizon_seconds=config.horizon_seconds,
        macro_step_seconds=config.macro_step_seconds,
        scenario_hash="api-run",
        provenance=provenance,
    )
    try:
        manifest = coordinator.run(scenario_hash="api-run", run_id=run_id)
    except RuntimeError as exc:
        manifest = coordinator.manifest()
        _finalize_run(
            run_id=run_id,
            completed=False,
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            manifest_hash=manifest.manifest_hash(),
            failure_category="RuntimeError",
            error_message=str(exc),
        )
        with session_scope() as db:
            create_run(db, manifest.to_dict())
        _runs[run_id] = {
            "manifest": manifest,
            "status": coordinator.status.value,
        }
        raise HTTPException(
            status_code=400,
            detail={"error": str(exc), "run_id": run_id},
        )

    _finalize_run(
        run_id=run_id,
        completed=True,
        completed_at_utc=datetime.now(timezone.utc).isoformat(),
        manifest_hash=manifest.manifest_hash(),
    )
    with session_scope() as db:
        create_run(db, manifest.to_dict())
    _runs[run_id] = {
        "manifest": manifest,
        "status": coordinator.status.value,
    }

    return SimulationRunResponse(
        run_id=run_id,
        status=coordinator.status.value,
        simulation_end_time=manifest.simulation_end_time,
        events_processed=coordinator.events_processed,
        manifest_hash=manifest.manifest_hash(),
    )


@router.get("/{run_id}", response_model=SimulationRunDetailResponse)
async def get_simulation(run_id: str) -> SimulationRunDetailResponse:
    """Get a simulation run by ID."""
    # Check in-memory store first (backward compatibility with tests and
    # in-process callers), then fall back to durable storage.
    if run_id in _runs:
        run = _runs[run_id]
        manifest = run["manifest"]
        return SimulationRunDetailResponse(
            run_id=run_id,
            status=run["status"],
            manifest=manifest.to_dict(),
            dependency_evaluations=run.get("dependency_evaluations"),
            port_availability=run.get("port_availability"),
        )

    with session_scope(commit=False) as db:
        run = get_run(db, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        manifest = {
            column.name: getattr(run, column.name)
            for column in run.__table__.columns
            if column.name not in {"id", "created_at_utc"}
        }
        response = SimulationRunDetailResponse(
            run_id=run.run_id,
            status=run.status,
            manifest=manifest,
            dependency_evaluations=run.dependency_evaluations,
        )
    return response


@router.get("/", response_model=list[SimulationRunSummaryResponse])
async def list_simulations() -> list[SimulationRunSummaryResponse]:
    """List all simulation runs."""
    with session_scope(commit=False) as db:
        # Build response models before rollback/close expires ORM attributes.
        return [
            SimulationRunSummaryResponse(
                run_id=run.run_id,
                status=run.status,
                manifest_hash=run.manifest_hash,
            )
            for run in repo_list_runs(db)
        ]
