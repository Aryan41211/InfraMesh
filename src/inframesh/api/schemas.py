"""Shared Pydantic schemas for InfraMesh API (Prompt 5B foundation).

This module centralizes reusable API contract types. It is intentionally small:
only components that are genuinely reusable across endpoint groups belong here.

Design notes:
- Pydantic v2 (project pins pydantic>=2.13 in practice via environment).
- Do not force a single error response shape onto all endpoints yet; existing
  routes return a mix of string ``detail`` values and structured objects in
  some simulation paths. Error unification is handled per-endpoint migration.
- Prefer backward-compatible, additive changes when migrating routes later.
"""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from inframesh.domain.asset import AssetDomain, AssetStatus, AssetType
from inframesh.domain.provenance import Provenance
from inframesh.scenarios.scenario import EventType


def _reject_bool(v: Any) -> Any:
    if isinstance(v, bool):
        raise ValueError("boolean values are not allowed for numeric fields")
    return v


def _validate_finite_number(value: Any) -> float:
    """Reject NaN and infinity for finite numeric API fields."""
    value = _reject_bool(value)
    if isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
    if not isinstance(value, (int, float)):
        raise ValueError("value must be a number")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError("value must be a finite number (not NaN or infinity)")
    return f


FiniteFloat = Annotated[float, BeforeValidator(_reject_bool), AfterValidator(_validate_finite_number)]


class InfraMeshBaseModel(BaseModel):
    """Base model with JSON-friendly serialization defaults."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ErrorDetail(InfraMeshBaseModel):
    """Optional structured error detail.

    Kept flexible to avoid breaking existing clients that expect string
    ``detail`` in FastAPI ``HTTPException`` responses.
    """

    code: str | None = None
    message: str | None = None
    details: Any | None = None


class ErrorResponse(InfraMeshBaseModel):
    """Common error response envelope shape (for documentation/OpenAPI alignment).

    Runtime behavior is not changed by defining this model here; routes continue
    to raise ``HTTPException`` with their current ``detail`` formats until
    migrated.
    """

    detail: str | ErrorDetail | list[Any] | dict[str, Any]


# ---------------------------------------------------------------------------
# System endpoints
# ---------------------------------------------------------------------------


class HealthResponse(InfraMeshBaseModel):
    """Liveness response."""

    status: Literal["healthy"]


class ReadyResponse(InfraMeshBaseModel):
    """Readiness response."""

    status: Literal["ready"]


class RootResponse(InfraMeshBaseModel):
    """API metadata returned by the root endpoint."""

    name: str
    version: str
    docs: str
    health: str


# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------


class AssetCreateRequest(InfraMeshBaseModel):
    """Request body for creating an asset.

    ``properties`` accepts domain-specific keys validated by the domain layer.
    Numeric values inside ``properties`` must be finite when provided as JSON
    numbers (NaN/Infinity are not valid JSON). Pydantic may coerce ints to
    floats for float-typed domain fields; booleans are rejected for numeric
    domain fields by the domain validators.
    """

    asset_id: str = Field(..., min_length=1, description="Stable asset identifier (non-empty).")
    domain: AssetDomain
    asset_type: AssetType
    label: str = Field(..., min_length=1, description="Human-readable label (non-empty).")
    status: AssetStatus = AssetStatus.ACTIVE
    provenance: Provenance = Provenance.ASSUMED
    properties: dict[str, Any] = Field(default_factory=dict)


class AssetResponse(InfraMeshBaseModel):
    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus
    provenance: Provenance
    properties: dict[str, Any] | None = None


class AssetSummaryResponse(InfraMeshBaseModel):
    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus
    provenance: Provenance


class MapAssetResponse(InfraMeshBaseModel):
    """Map-ready asset view with optional WGS 84 point coordinates."""

    asset_id: str
    domain: AssetDomain
    asset_type: AssetType
    label: str
    status: AssetStatus
    provenance: Provenance
    latitude: float | None = None
    longitude: float | None = None
    crs: Literal["EPSG:4326"] | None = None


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------


class ScenarioEventCreateRequest(InfraMeshBaseModel):
    """Request body for adding an event to a scenario.

    ``simulation_time`` is simulation time in seconds (non-negative, finite).
    """

    event_id: str = Field(..., min_length=1)
    simulation_time: FiniteFloat = Field(..., ge=0.0, description="Simulation time in seconds (>= 0).")
    event_type: EventType
    target_asset_id: str = Field(..., min_length=1)
    target_port_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    provenance: Provenance = Provenance.ASSUMED


class ScenarioCreateRequest(InfraMeshBaseModel):
    """Request body for creating a scenario.

    ``horizon_seconds`` and ``macro_step_seconds`` are simulation durations in
    seconds. ``seed`` is an optional deterministic seed for stochastic behavior.
    """

    scenario_id: str = Field(..., min_length=1)
    version: str = Field(default="1.0", min_length=1)
    title: str = Field(..., min_length=1)
    description: str = ""
    events: list[ScenarioEventCreateRequest] = Field(default_factory=list)
    horizon_seconds: FiniteFloat = Field(default=3600.0, ge=0.0)
    macro_step_seconds: FiniteFloat = Field(default=300.0, gt=0.0)
    seed: int | None = None
    provenance: Provenance = Provenance.ASSUMED


class ScenarioSummaryResponse(InfraMeshBaseModel):
    scenario_id: str
    version: str
    title: str
    description: str
    event_count: int
    horizon_seconds: float


class ScenarioEventResponse(InfraMeshBaseModel):
    event_id: str
    simulation_time: float
    event_type: EventType
    target_asset_id: str
    target_port_id: str | None = None
    parameters: dict[str, Any]
    provenance: Provenance


class ScenarioDetailResponse(InfraMeshBaseModel):
    scenario_id: str
    version: str
    title: str
    description: str
    events: list[ScenarioEventResponse]
    horizon_seconds: float


class ScenarioCreateResponse(InfraMeshBaseModel):
    scenario_id: str
    version: str
    title: str


class ScenarioEventCreateResponse(InfraMeshBaseModel):
    event_id: str


class ScenarioRunResponse(InfraMeshBaseModel):
    scenario_id: str
    run_mode: str
    simulation_end_time: float
    port_availabilities: dict[str, float]
    service_deficits: dict[str, float]
    cumulative_deficit: float
    events_processed: int
    run_hash: str
    run_id: str | None = None


# ---------------------------------------------------------------------------
# Simulation endpoints
# ---------------------------------------------------------------------------


class AdapterRegistrationResponse(InfraMeshBaseModel):
    """Response returned after a synthetic adapter is built and registered."""

    name: str
    status: str
    asset_count: int = Field(ge=0)
    port_count: int = Field(ge=0)
    solver_name: str


class AdapterPortResponse(InfraMeshBaseModel):
    """JSON view of one adapter port."""

    port_id: str
    asset_id: str
    service_type: str
    direction: str
    availability: FiniteFloat


class AdapterSummaryResponse(InfraMeshBaseModel):
    """JSON view of one registered adapter."""

    name: str
    solver_name: str
    domain: str
    status: str
    port_count: int = Field(ge=0)
    ports: list[AdapterPortResponse]


class DependencyCreateRequest(InfraMeshBaseModel):
    """Request body for registering a cross-sector dependency.

    The explicit defaults preserve the legacy route contract while making
    every field type-visible in OpenAPI. Port identifiers remain nullable so
    that unknown-adapter errors keep their historical 404 precedence over
    missing-port errors; the route still requires them for a successful run.
    """

    supplier_adapter: str = Field(..., min_length=1)
    supplier_port_id: str | None = None
    consumer_adapter: str = Field(..., min_length=1)
    consumer_port_id: str | None = None
    service_type: str = Field(default="power", min_length=1)
    unit: str = Field(default="kW", min_length=1)
    response_function: str = Field(default="proportional", min_length=1)
    delay_seconds: FiniteFloat = Field(default=0.0, ge=0.0)
    fail_threshold: FiniteFloat | None = None
    restore_threshold: FiniteFloat | None = None
    backup_endurance_hours: FiniteFloat | None = Field(default=None, ge=0.0)
    horizon_seconds: int = Field(default=3600, ge=0)
    macro_step_seconds: int = Field(default=300, gt=0)
    seed: int | None = None


class DependencyRunResponse(InfraMeshBaseModel):
    """Simulation response produced by the dependency registration route."""

    run_id: str
    status: str
    simulation_end_time: float
    events_processed: int = Field(ge=0)
    manifest_hash: str
    dependency_evaluations: int = Field(ge=0)
    ports_reduced_availability: dict[str, Any]
    failed_ports: list[Any]


class SimulationRunResponse(InfraMeshBaseModel):
    """Response returned when a coordinated simulation is executed."""

    run_id: str
    status: str
    simulation_end_time: float
    events_processed: int = Field(ge=0)
    manifest_hash: str


class SimulationRunSummaryResponse(InfraMeshBaseModel):
    """One row in the simulation-run list."""

    run_id: str
    status: str
    manifest_hash: str


class SimulationRunDetailResponse(InfraMeshBaseModel):
    """Detailed simulation-run view backed by in-memory or durable state."""

    run_id: str
    status: str
    manifest: dict[str, Any]
    dependency_evaluations: int | None = Field(default=None, ge=0)
    port_availability: dict[str, float] | None = None


# ---------------------------------------------------------------------------
# Canonical experiment run evidence (P11-R1)
# ---------------------------------------------------------------------------


class ExperimentRunSummaryResponse(InfraMeshBaseModel):
    """One row in the canonical experiment-run list."""

    run_id: str
    campaign_id: str | None = None
    benchmark_id: str
    scenario_id: str
    execution_status: str
    started_at_utc: str
    completed_at_utc: str | None = None
    attempt: int = Field(ge=1)
    retry_of_run_id: str | None = None


class ExperimentRunListResponse(InfraMeshBaseModel):
    """A bounded page of canonical experiment runs plus the total count."""

    items: list[ExperimentRunSummaryResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ExperimentLifecycleEntryResponse(InfraMeshBaseModel):
    """One append-only lifecycle transition."""

    from_status: str | None = None
    to_status: str
    reason: str | None = None
    occurred_at_utc: str


class ExperimentLifecycleResponse(InfraMeshBaseModel):
    """Full lifecycle history for one canonical experiment run."""

    run_id: str
    transitions: list[ExperimentLifecycleEntryResponse]


class ExperimentRunResponse(InfraMeshBaseModel):
    """Typed, JSON-safe view of a canonical experiment run record.

    No ORM object is exposed: the route serialises
    :meth:`ExperimentRunRecord.to_dict` into this model.
    """

    record_schema_version: int = Field(ge=1)
    run_id: str
    identity: dict[str, Any]
    campaign_id: str | None = None
    macro_step_seconds: int | None = Field(default=None, ge=1)
    dependency_config_hash: str | None = None
    benchmark_version: str | None = None
    scenario_hash: str | None = None
    resource_constraints_hash: str | None = None
    input_dataset_hashes: dict[str, str]
    solver_versions: dict[str, str]
    package_versions: dict[str, str]
    working_tree_dirty: bool | None = None
    metric_results: dict[str, Any]
    service_curve_refs: list[str]
    manifest_hash: str | None = None
    failure_category: str | None = None
    error_message: str | None = None
    rerun_command: str | None = None
    entry_point: str | None = None
    provenance_schema_version: int = Field(ge=1)
    model_schema_version: str
    provenance: dict[str, Any]
    field_states: dict[str, str]
    retry_of_run_id: str | None = None
    attempt: int = Field(ge=1)


# ---------------------------------------------------------------------------
# Canonical experiment artifact evidence (P11-R3)
# ---------------------------------------------------------------------------


class ArtifactSummaryResponse(InfraMeshBaseModel):
    """One row in the artifact list."""

    artifact_id: str
    run_id: str
    campaign_id: str | None = None
    artifact_type: str
    logical_name: str
    storage_path: str
    media_type: str
    size_bytes: int | None = None
    sha256_hash: str
    hash_algorithm: str
    integrity_status: str
    source_pathway: str


class ArtifactListResponse(InfraMeshBaseModel):
    """A bounded page of canonical experiment artefacts plus the total count."""

    items: list[ArtifactSummaryResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ArtifactResponse(InfraMeshBaseModel):
    """Typed, JSON-safe view of a canonical experiment artefact record."""

    artifact_id: str
    run_id: str
    campaign_id: str | None = None
    artifact_type: str
    logical_name: str
    storage_path: str
    media_type: str
    size_bytes: int | None = None
    sha256_hash: str
    hash_algorithm: str
    created_at_utc: str
    integrity_status: str
    config_hash: str | None = None
    code_revision: str | None = None
    random_seed: int | None = None
    metric_version: str | None = None
    source_pathway: str


class ArtifactVerifyResponse(InfraMeshBaseModel):
    """Typed, JSON-safe view of artefact integrity verification."""

    artifact_id: str
    run_id: str
    logical_name: str
    storage_path: str
    registered_hash: str
    computed_hash: str
    registered_size: int | None = None
    computed_size: int
    integrity_status: str
    hash_match: bool
    size_match: bool
    file_exists: bool
    error: str | None = None


# ---------------------------------------------------------------------------
# Condition observability endpoints
# ---------------------------------------------------------------------------


class ConditionSummaryResponse(InfraMeshBaseModel):
    """Counts describing the verification state of condition applications."""

    total: int = Field(ge=0)
    received: int = Field(ge=0)
    applied: int = Field(ge=0)
    configuration_verified: int = Field(ge=0)
    solver_verified: int = Field(ge=0)
    effect_assessed: int = Field(ge=0)
    rejected: int = Field(ge=0)
    unresolved: int = Field(ge=0)
    verification_failed: int = Field(ge=0)
    solver_failed: int = Field(ge=0)
    result_unavailable: int = Field(ge=0)
    not_consumed: int = Field(ge=0)


class ConditionEntryResponse(InfraMeshBaseModel):
    """One JSON-safe condition-application observation."""

    condition_key: str | None = None
    source_asset_id: str | None = None
    target_asset_id: str | None = None
    condition_type: str | None = None
    expected_state: bool | None = None
    configuration_state: bool | None = None
    solver_state: bool | None = None
    actual_state: bool | None = None
    lifecycle_state: str | None = None
    verification_level: int | None = None
    failure_reason: str | None = None
    solver_executed: bool | None = None
    solver_error_code: str | None = None
    effect_verified: bool | None = None
    effect_measure: dict[str, Any] | None = None
    simulation_time: float | None = None
    timestep: int | None = None
    adapter: str | None = None


class ConditionListResponse(InfraMeshBaseModel):
    """Paginated condition list with a summary over all matching entries."""

    run_id: str
    summary: ConditionSummaryResponse
    conditions: list[ConditionEntryResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ConditionDetailResponse(InfraMeshBaseModel):
    """All condition entries for one condition key."""

    run_id: str
    condition_key: str
    summary: ConditionSummaryResponse
    entries: list[ConditionEntryResponse]


# ---------------------------------------------------------------------------
# Recovery endpoints
# ---------------------------------------------------------------------------


class RepairSkillRequest(InfraMeshBaseModel):
    """Skill required from, or offered by, a repair resource."""

    name: str = Field(..., min_length=1)
    proficiency: FiniteFloat = Field(default=1.0, ge=0.0, le=1.0)


class RepairResourceRequest(InfraMeshBaseModel):
    """Repair resource supplied to the scheduler."""

    resource_id: str = Field(..., min_length=1)
    skill: RepairSkillRequest
    quantity: int = Field(default=1, ge=1)
    depot_id: str | None = None
    available_from_hours: FiniteFloat = Field(default=0.0, ge=0.0)


class RepairTaskRequest(InfraMeshBaseModel):
    """Repair task supplied to the scheduler."""

    task_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    required_skill: str = Field(..., min_length=1)
    duration_hours: FiniteFloat = Field(..., ge=0.0)
    precedence_tasks: list[str] = Field(default_factory=list)
    asset_criticality: FiniteFloat = Field(default=0.5, ge=0.0, le=1.0)
    failure_time_hours: FiniteFloat = Field(default=0.0, ge=0.0)
    disruption_id: str | None = None
    earliest_start_time_hours: FiniteFloat | None = Field(default=None, ge=0.0)
    required_units: int = Field(default=1, ge=1)


class RecoveryScheduleRequest(InfraMeshBaseModel):
    """Request body for scheduling tasks with one recovery policy."""

    tasks: list[RepairTaskRequest] = Field(default_factory=list)
    resources: list[RepairResourceRequest] = Field(default_factory=list)
    policy: str = Field(default="fifo", min_length=1)
    depot_distances_km: dict[str, dict[str, FiniteFloat]] = Field(
        default_factory=dict
    )


class RecoveryCompareRequest(InfraMeshBaseModel):
    """Request body for comparing recovery policies under identical inputs."""

    tasks: list[RepairTaskRequest] = Field(default_factory=list)
    resources: list[RepairResourceRequest] = Field(default_factory=list)
    policies: list[str] = Field(
        default_factory=lambda: [
            "fifo",
            "shortest_duration",
            "criticality_first",
            "dependency_aware",
        ]
    )
    depot_distances_km: dict[str, dict[str, FiniteFloat]] = Field(
        default_factory=dict
    )


class RecoveryScheduleEntryResponse(InfraMeshBaseModel):
    """One scheduled repair assignment."""

    task_id: str
    resource_id: str
    start_time_hours: float
    completion_time_hours: float


class RecoveryScheduleResponse(InfraMeshBaseModel):
    """Result of scheduling repair tasks with one policy."""

    run_id: str | None = None
    policy_type: str
    makespan_hours: float
    total_downtime_hours: float
    resource_utilization: dict[str, float]
    all_tasks_completed: bool
    schedules: list[RecoveryScheduleEntryResponse]
    tasks_completed: int = Field(ge=0)
    tasks_pending: int = Field(ge=0)


class RecoveryPolicyResultResponse(InfraMeshBaseModel):
    """Summary of one policy in a fair policy comparison."""

    run_id: str | None = None
    makespan_hours: float
    total_downtime_hours: float
    resource_utilization: dict[str, float]
    all_tasks_completed: bool
    tasks_completed: int = Field(ge=0)
    tasks_pending: int = Field(ge=0)


class RecoveryCompareResponse(InfraMeshBaseModel):
    """Policy comparison result keyed by policy name."""

    policies: dict[str, RecoveryPolicyResultResponse]


# ---------------------------------------------------------------------------
# Metrics endpoints
# ---------------------------------------------------------------------------


class ServiceCurvePointRequest(InfraMeshBaseModel):
    """One observed or simulated availability sample."""

    time: FiniteFloat = Field(..., ge=0.0)
    availability: FiniteFloat = Field(..., ge=0.0, le=1.0)


class ServiceCurveRequest(InfraMeshBaseModel):
    """Common request shape for service-curve metric endpoints."""

    service_id: str = Field(default="unknown", min_length=1)
    baseline_availability: FiniteFloat = Field(default=1.0, gt=0.0)
    points: list[ServiceCurvePointRequest] = Field(default_factory=list)
    horizon_seconds: FiniteFloat | None = Field(default=None, ge=0.0)
    threshold_fraction: FiniteFloat = Field(default=0.9, gt=0.0, le=1.0)
    dwell_seconds: FiniteFloat = Field(default=0.0, ge=0.0)


class ResilienceResponse(InfraMeshBaseModel):
    """Resilience metric response."""

    service_id: str
    resilience_integral: float
    total_service_loss: float
    average_availability: float
    min_availability: float
    horizon_seconds: float
    resilience_score: float


class DeficitResponse(InfraMeshBaseModel):
    """Service-deficit metric response."""

    service_id: str
    max_deficit: float
    average_deficit: float
    cumulative_deficit: float
    horizon_seconds: float


class T90Response(InfraMeshBaseModel):
    """Time-to-90-percent-recovery metric response."""

    service_id: str
    t90_seconds: float | None
    recovered: bool
    threshold_fraction: float
    dwell_seconds: float
    baseline_availability: float
