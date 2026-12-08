"""Canonical, persistent record for one experiment run (P11-R1).

The record is the single evidence contract for a run. It reuses the existing
:class:`inframesh.experiments.identity.ExperimentIdentity` primitive for
identity fields and adds the execution, reproducibility, result and lifecycle
metadata needed to persist a run across process restarts.

Lifecycle
---------
Only genuinely supported states are modelled::

    created ──> running ──> completed
        └────────┘
             └────────> failed

``cancelled`` is intentionally **not** implemented: no coordinator or API
path currently cancels a run, so advertising it would be a false capability.
Transitions are validated by :func:`validate_transition`.

Missing vs unknown vs not applicable
------------------------------------
Optional fields are never silently conflated. :attr:`ExperimentRunRecord.field_states`
labels each optional field as ``present``, ``missing`` (expected but not
captured), ``unknown`` (cannot be determined) or ``not_applicable`` (does not
apply by design). Required identity fields are validated and therefore always
present.

This module is deliberately free of database imports so the record can be
built and tested without a persistence backend.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Mapping, Optional

from .identity import (
    ExperimentIdentity,
    METRIC_VERSION,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_FAILED,
    STATUS_RUNNING,
    TERMINAL_STATUSES,
)

# Version of the canonical record schema. Bumped when persisted field
# semantics change in a way that requires a migration/reader update.
RECORD_SCHEMA_VERSION = 1

# Explicit optional-field states.
FIELD_PRESENT = "present"
FIELD_MISSING = "missing"
FIELD_UNKNOWN = "unknown"
FIELD_NOT_APPLICABLE = "not_applicable"

FIELD_STATES = frozenset(
    {
        FIELD_PRESENT,
        FIELD_MISSING,
        FIELD_UNKNOWN,
        FIELD_NOT_APPLICABLE,
    }
)

# Allowed lifecycle transitions. There are no transitions out of a terminal
# state; a retry creates a new record that points back through
# ``retry_of_run_id`` instead of mutating a finished one.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_CREATED: frozenset({STATUS_RUNNING, STATUS_FAILED}),
    STATUS_RUNNING: frozenset({STATUS_COMPLETED, STATUS_FAILED}),
    STATUS_COMPLETED: frozenset(),
    STATUS_FAILED: frozenset(),
}


def validate_transition(current: str, target: str) -> None:
    """Validate a lifecycle transition.

    Args:
        current: current execution status.
        target: requested execution status.

    Raises:
        ValueError: if either status is unknown or the transition is not
            allowed.
    """
    if current not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown current execution status {current!r}")
    if target not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown target execution status {target!r}")
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(
            f"Invalid execution-status transition {current!r} -> {target!r}"
        )


def _is_empty(value: Any) -> bool:
    """Return True for ``None`` and empty containers/strings."""
    if value is None:
        return True
    if isinstance(value, (str, bytes, list, tuple, dict, set, frozenset)):
        return len(value) == 0
    return False


@dataclass(frozen=True)
class ExperimentRunRecord:
    """Canonical evidence for one experiment run.

    The identity (benchmark, scenario, policy, controls, code revision,
    timestamps, status and artifact hashes) is carried by ``identity`` so
    there is exactly one identity definition in the codebase. Every other
    field is additional run evidence.

    Attributes:
        identity: the run's :class:`ExperimentIdentity`.
        run_id: stable, globally unique run identifier.
        record_schema_version: version of this canonical record schema.
        campaign_id: optional campaign/grouping identifier.
        macro_step_seconds: macro-step duration used by the coordinator.
        dependency_config_hash: hash of the coupling/dependency configuration,
            or ``None`` when no dependency configuration applies.
        benchmark_version: version of the benchmark/catalog entry.
        scenario_hash: content hash of the scenario definition.
        resource_constraints_hash: hash of resource constraints, if any.
        input_dataset_hashes: input filename -> SHA-256, when datasets exist.
        solver_versions: solver name -> version string.
        package_versions: package name -> version string.
        working_tree_dirty: whether tracked files were modified, or ``None``
            when the Git probe was unavailable.
        metric_results: metric name -> result value (bounded scalar data).
        service_curve_refs: references to service-curve artefacts on disk.
        manifest_hash: hash of the simulation run manifest.
        failure_category: machine-readable failure class for failed runs.
        error_message: human-readable failure message for failed runs.
        rerun_command: exact command that reproduces the run.
        entry_point: import path of the code entry point.
        provenance_schema_version: version of the embedded provenance dict.
        model_schema_version: domain model schema version.
        provenance: full provenance bundle from
            :func:`inframesh.experiments.reproducibility.build_provenance`.
        retry_of_run_id: run_id this run retries, making retries explicit.
        attempt: 1 for an original run, incremented for each retry.
    """

    identity: ExperimentIdentity
    run_id: str
    record_schema_version: int = RECORD_SCHEMA_VERSION
    campaign_id: Optional[str] = None
    macro_step_seconds: Optional[int] = None
    dependency_config_hash: Optional[str] = None
    benchmark_version: Optional[str] = None
    scenario_hash: Optional[str] = None
    resource_constraints_hash: Optional[str] = None
    input_dataset_hashes: dict[str, str] = field(default_factory=dict)
    solver_versions: dict[str, str] = field(default_factory=dict)
    package_versions: dict[str, str] = field(default_factory=dict)
    working_tree_dirty: Optional[bool] = None
    metric_results: dict[str, Any] = field(default_factory=dict)
    service_curve_refs: list[str] = field(default_factory=list)
    manifest_hash: Optional[str] = None
    failure_category: Optional[str] = None
    error_message: Optional[str] = None
    rerun_command: Optional[str] = None
    entry_point: Optional[str] = None
    provenance_schema_version: int = 1
    model_schema_version: str = "1.0"
    provenance: dict[str, Any] = field(default_factory=dict)
    retry_of_run_id: Optional[str] = None
    attempt: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.identity, ExperimentIdentity):
            raise ValueError("identity must be an ExperimentIdentity")
        if not self.run_id:
            raise ValueError("run_id must be non-empty")
        for name in (
            "benchmark_id",
            "scenario_id",
            "config_hash",
            "metric_version",
            "started_at_utc",
        ):
            if not getattr(self.identity, name):
                raise ValueError(f"{name} is required for a canonical run record")
        if self.record_schema_version < 1:
            raise ValueError("record_schema_version must be >= 1")
        if self.provenance_schema_version < 1:
            raise ValueError("provenance_schema_version must be >= 1")
        if self.attempt < 1:
            raise ValueError("attempt must be >= 1")
        if self.retry_of_run_id is not None and self.attempt < 2:
            raise ValueError("a retried run must have attempt >= 2")
        if self.macro_step_seconds is not None and self.macro_step_seconds <= 0:
            raise ValueError("macro_step_seconds must be > 0 when provided")

        status = self.identity.execution_status
        if status in TERMINAL_STATUSES:
            if not self.identity.completed_at_utc:
                raise ValueError(
                    "completed_at_utc is required for terminal execution status"
                )
        else:
            if self.identity.completed_at_utc:
                raise ValueError(
                    "completed_at_utc must be None before execution is terminal"
                )

        if status == STATUS_COMPLETED:
            if self.failure_category or self.error_message:
                raise ValueError(
                    "a completed run must not carry failure_category/error_message"
                )
        elif status == STATUS_FAILED:
            if not (self.failure_category or self.error_message):
                raise ValueError(
                    "a failed run must carry failure_category or error_message"
                )
        elif self.failure_category or self.error_message:
            raise ValueError(
                "failure_category/error_message are only valid for failed runs"
            )

    # -- identity delegation -------------------------------------------------

    @property
    def benchmark_id(self) -> str:
        return self.identity.benchmark_id

    @property
    def scenario_id(self) -> str:
        return self.identity.scenario_id

    @property
    def policy_id(self) -> Optional[str]:
        return self.identity.policy_id

    @property
    def config_hash(self) -> str:
        return self.identity.config_hash

    @property
    def code_revision(self) -> Optional[str]:
        return self.identity.code_revision

    @property
    def random_seed(self) -> Optional[int]:
        return self.identity.random_seed

    @property
    def horizon_seconds(self) -> int:
        return self.identity.simulation_horizon_seconds

    @property
    def metric_version(self) -> str:
        return self.identity.metric_version

    @property
    def started_at_utc(self) -> str:
        return self.identity.started_at_utc

    @property
    def completed_at_utc(self) -> Optional[str]:
        return self.identity.completed_at_utc

    @property
    def execution_status(self) -> str:
        return self.identity.execution_status

    @property
    def artifact_hashes(self) -> dict[str, str]:
        return self.identity.artifact_hashes

    # -- derived views -------------------------------------------------------

    @property
    def field_states(self) -> dict[str, str]:
        """Explicit state of every optional field (see module docstring)."""
        status = self.execution_status
        states: dict[str, str] = {
            "campaign_id": (
                FIELD_NOT_APPLICABLE if self.campaign_id is None else FIELD_PRESENT
            ),
            "policy_id": (
                FIELD_NOT_APPLICABLE if self.policy_id is None else FIELD_PRESENT
            ),
            "code_revision": (
                FIELD_UNKNOWN if self.code_revision is None else FIELD_PRESENT
            ),
            "working_tree_dirty": (
                FIELD_UNKNOWN
                if self.working_tree_dirty is None
                else FIELD_PRESENT
            ),
            "benchmark_version": (
                FIELD_UNKNOWN
                if self.benchmark_version is None
                else FIELD_PRESENT
            ),
            "scenario_hash": (
                FIELD_MISSING if self.scenario_hash is None else FIELD_PRESENT
            ),
            "resource_constraints_hash": (
                FIELD_NOT_APPLICABLE
                if self.resource_constraints_hash is None
                else FIELD_PRESENT
            ),
            "dependency_config_hash": (
                FIELD_NOT_APPLICABLE
                if self.dependency_config_hash is None
                else FIELD_PRESENT
            ),
            "random_seed": (
                FIELD_UNKNOWN if self.random_seed is None else FIELD_PRESENT
            ),
            "completed_at_utc": (
                FIELD_MISSING if self.completed_at_utc is None else FIELD_PRESENT
            ),
            "input_dataset_hashes": (
                FIELD_NOT_APPLICABLE
                if _is_empty(self.input_dataset_hashes)
                else FIELD_PRESENT
            ),
            "solver_versions": (
                FIELD_NOT_APPLICABLE
                if _is_empty(self.solver_versions)
                else FIELD_PRESENT
            ),
            "package_versions": (
                FIELD_MISSING
                if _is_empty(self.package_versions)
                else FIELD_PRESENT
            ),
            "metric_results": (
                FIELD_MISSING if _is_empty(self.metric_results) else FIELD_PRESENT
            ),
            "artifact_hashes": (
                FIELD_MISSING if _is_empty(self.artifact_hashes) else FIELD_PRESENT
            ),
            "service_curve_refs": (
                FIELD_NOT_APPLICABLE
                if _is_empty(self.service_curve_refs)
                else FIELD_PRESENT
            ),
            "manifest_hash": (
                FIELD_MISSING if self.manifest_hash is None else FIELD_PRESENT
            ),
            "rerun_command": (
                FIELD_MISSING if self.rerun_command is None else FIELD_PRESENT
            ),
            "entry_point": (
                FIELD_MISSING if self.entry_point is None else FIELD_PRESENT
            ),
            "provenance": (
                FIELD_MISSING if _is_empty(self.provenance) else FIELD_PRESENT
            ),
            "failure_category": self._failure_state("failure_category"),
            "error_message": self._failure_state("error_message"),
        }
        if status not in TERMINAL_STATUSES:
            states["completed_at_utc"] = FIELD_MISSING
        return states

    def _failure_state(self, name: str) -> str:
        value = getattr(self, name)
        if self.execution_status == STATUS_FAILED:
            return FIELD_MISSING if value is None else FIELD_PRESENT
        return FIELD_NOT_APPLICABLE if value is None else FIELD_PRESENT

    # -- lifecycle -----------------------------------------------------------

    def with_status(
        self,
        status: str,
        *,
        completed_at_utc: Optional[str] = None,
        failure_category: Optional[str] = None,
        error_message: Optional[str] = None,
        metric_results: Optional[dict[str, Any]] = None,
        artifact_hashes: Optional[dict[str, str]] = None,
        manifest_hash: Optional[str] = None,
        service_curve_refs: Optional[list[str]] = None,
    ) -> "ExperimentRunRecord":
        """Return a new record advanced to ``status``.

        Identity-defining fields are copied unchanged; only lifecycle,
        completion, failure and result fields can change. This is how
        immutable identity is preserved across status updates.

        Raises:
            ValueError: if the transition is invalid or the resulting record
                fails validation.
        """
        validate_transition(self.execution_status, status)
        new_identity = replace(
            self.identity,
            execution_status=status,
            completed_at_utc=completed_at_utc,
            artifact_hashes=(
                self.artifact_hashes
                if artifact_hashes is None
                else dict(artifact_hashes)
            ),
        )
        return replace(
            self,
            identity=new_identity,
            failure_category=failure_category,
            error_message=error_message,
            metric_results=(
                self.metric_results
                if metric_results is None
                else dict(metric_results)
            ),
            manifest_hash=(
                self.manifest_hash if manifest_hash is None else manifest_hash
            ),
            service_curve_refs=(
                self.service_curve_refs
                if service_curve_refs is None
                else list(service_curve_refs)
            ),
        )

    # -- serialisation -------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable canonical representation."""
        return {
            "record_schema_version": self.record_schema_version,
            "run_id": self.run_id,
            "identity": self.identity.to_dict(),
            "campaign_id": self.campaign_id,
            "macro_step_seconds": self.macro_step_seconds,
            "dependency_config_hash": self.dependency_config_hash,
            "benchmark_version": self.benchmark_version,
            "scenario_hash": self.scenario_hash,
            "resource_constraints_hash": self.resource_constraints_hash,
            "input_dataset_hashes": dict(self.input_dataset_hashes),
            "solver_versions": dict(self.solver_versions),
            "package_versions": dict(self.package_versions),
            "working_tree_dirty": self.working_tree_dirty,
            "metric_results": dict(self.metric_results),
            "service_curve_refs": list(self.service_curve_refs),
            "manifest_hash": self.manifest_hash,
            "failure_category": self.failure_category,
            "error_message": self.error_message,
            "rerun_command": self.rerun_command,
            "entry_point": self.entry_point,
            "provenance_schema_version": self.provenance_schema_version,
            "model_schema_version": self.model_schema_version,
            "provenance": dict(self.provenance),
            "field_states": self.field_states,
            "retry_of_run_id": self.retry_of_run_id,
            "attempt": self.attempt,
        }

    def to_persistence_dict(self) -> dict[str, Any]:
        """Return flat column values for the ``experiment_runs`` table."""
        return {
            "record_schema_version": self.record_schema_version,
            "run_id": self.run_id,
            "campaign_id": self.campaign_id,
            "benchmark_id": self.benchmark_id,
            "benchmark_version": self.benchmark_version,
            "scenario_id": self.scenario_id,
            "scenario_hash": self.scenario_hash,
            "policy_id": self.policy_id,
            "metric_version": self.metric_version,
            "config_hash": self.config_hash,
            "code_revision": self.code_revision,
            "working_tree_dirty": self.working_tree_dirty,
            "random_seed": self.random_seed,
            "horizon_seconds": self.horizon_seconds,
            "macro_step_seconds": self.macro_step_seconds,
            "dependency_config_hash": self.dependency_config_hash,
            "resource_constraints_hash": self.resource_constraints_hash,
            "input_dataset_hashes": dict(self.input_dataset_hashes),
            "solver_versions": dict(self.solver_versions),
            "package_versions": dict(self.package_versions),
            "execution_status": self.execution_status,
            "started_at_utc": self.started_at_utc,
            "completed_at_utc": self.completed_at_utc,
            "failure_category": self.failure_category,
            "error_message": self.error_message,
            "metric_results": dict(self.metric_results),
            "service_curve_refs": list(self.service_curve_refs),
            "artifact_hashes": dict(self.artifact_hashes),
            "manifest_hash": self.manifest_hash,
            "rerun_command": self.rerun_command,
            "entry_point": self.entry_point,
            "provenance_schema_version": self.provenance_schema_version,
            "model_schema_version": self.model_schema_version,
            "provenance": dict(self.provenance),
            "field_states": self.field_states,
            "retry_of_run_id": self.retry_of_run_id,
            "attempt": self.attempt,
        }

    @classmethod
    def from_persistence_row(cls, row: Any) -> "ExperimentRunRecord":
        """Rebuild a record from an ORM row or mapping with column names."""

        def get(name: str, default: Any = None) -> Any:
            if isinstance(row, Mapping):
                return row.get(name, default)
            return getattr(row, name, default)

        identity = ExperimentIdentity(
            benchmark_id=get("benchmark_id"),
            scenario_id=get("scenario_id"),
            policy_id=get("policy_id"),
            config_hash=get("config_hash"),
            code_revision=get("code_revision"),
            random_seed=get("random_seed"),
            simulation_horizon_seconds=get("horizon_seconds"),
            metric_version=get("metric_version", METRIC_VERSION),
            started_at_utc=get("started_at_utc"),
            completed_at_utc=get("completed_at_utc"),
            execution_status=get("execution_status"),
            artifact_hashes=dict(get("artifact_hashes") or {}),
        )
        return cls(
            identity=identity,
            run_id=get("run_id"),
            record_schema_version=get("record_schema_version", RECORD_SCHEMA_VERSION),
            campaign_id=get("campaign_id"),
            macro_step_seconds=get("macro_step_seconds"),
            dependency_config_hash=get("dependency_config_hash"),
            benchmark_version=get("benchmark_version"),
            scenario_hash=get("scenario_hash"),
            resource_constraints_hash=get("resource_constraints_hash"),
            input_dataset_hashes=dict(get("input_dataset_hashes") or {}),
            solver_versions=dict(get("solver_versions") or {}),
            package_versions=dict(get("package_versions") or {}),
            working_tree_dirty=get("working_tree_dirty"),
            metric_results=dict(get("metric_results") or {}),
            service_curve_refs=list(get("service_curve_refs") or []),
            manifest_hash=get("manifest_hash"),
            failure_category=get("failure_category"),
            error_message=get("error_message"),
            rerun_command=get("rerun_command"),
            entry_point=get("entry_point"),
            provenance_schema_version=get("provenance_schema_version", 1),
            model_schema_version=get("model_schema_version", "1.0"),
            provenance=dict(get("provenance") or {}),
            retry_of_run_id=get("retry_of_run_id"),
            attempt=get("attempt", 1),
        )


def build_retry_record(
    original: ExperimentRunRecord,
    *,
    run_id: str,
    started_at_utc: str,
) -> ExperimentRunRecord:
    """Build a new ``created`` record that explicitly retries a terminal run.

    Identity-defining controls (benchmark, scenario, policy, seed, horizon,
    config hash) are carried over unchanged. Completion, failure and result
    fields are cleared. ``retry_of_run_id`` and ``attempt`` make the retry
    relationship explicit instead of mutating the finished record.

    Raises:
        ValueError: if ``original`` is not terminal.
    """
    if not original.identity.is_complete:
        raise ValueError("only terminal runs can be retried")
    identity = replace(
        original.identity,
        execution_status=STATUS_CREATED,
        completed_at_utc=None,
        artifact_hashes={},
        started_at_utc=started_at_utc,
    )
    return replace(
        original,
        identity=identity,
        run_id=run_id,
        metric_results={},
        service_curve_refs=[],
        manifest_hash=None,
        failure_category=None,
        error_message=None,
        provenance={},
        retry_of_run_id=original.run_id,
        attempt=original.attempt + 1,
        record_schema_version=RECORD_SCHEMA_VERSION,
    )
