"""Run manifest: immutable, hash-addressed record of a simulation run.

The run manifest captures everything needed to reproduce a run:
scenario version/hash, dataset IDs/hashes, model/schema versions,
adapter/solver/coordinator versions, configuration hash, seed, and
artefact manifests. Run inputs are immutable; results are append-only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from inframesh.domain.serialization import model_hash


@dataclass(frozen=True)
class RunManifest:
    """Immutable record of a simulation run.

    All fields are content-describing; wall-clock timestamps are
    excluded from the manifest hash so that re-running the same
    configuration produces an identical hash.
    """

    run_id: str
    scenario_id: str
    scenario_version: str
    scenario_hash: str
    dataset_ids: list[str] = field(default_factory=list)
    dataset_hashes: list[str] = field(default_factory=list)
    model_schema_version: str = "1.0"
    adapter_versions: dict[str, str] = field(default_factory=dict)
    solver_versions: dict[str, str] = field(default_factory=dict)
    coordinator_version: str = "1.0"
    configuration_hash: Optional[str] = None
    seed: Optional[int] = None
    simulation_start_time: float = 0.0
    simulation_end_time: float = 0.0
    macro_step_seconds: int = 300
    artefact_manifest: dict[str, str] = field(default_factory=dict)
    status: str = "completed"
    error_class: Optional[str] = None
    # Dependency evaluation results recorded by the coordinator during
    # cross-sector dependency propagation (P4/P6).
    dependency_evaluations: int = 0
    failed_ports: list[str] = field(default_factory=list)
    ports_reduced_availability: dict[str, float] = field(default_factory=dict)
    # Electricity-to-water pump coupling results recorded by the
    # coordinator. Definitions capture the provenance of each coupling;
    # evaluations count the decisions taken during the run.
    coupling_evaluations: int = 0
    coupling_definitions: list[dict[str, Any]] = field(default_factory=list)
    # Domain service availability sampled after each macro step:
    # [{"simulation_time": seconds, "services": {adapter: availability}}].
    service_history: list[dict[str, Any]] = field(default_factory=list)
    # Coupling conditions passed to adapters but not consumed, recorded
    # per macro step to detect silent coupling failures.
    unconsumed_coupling_conditions: list[dict[str, Any]] = field(
        default_factory=list
    )
    # Condition application results from all adapters, recorded per
    # macro step. Documents whether each condition was validated,
    # applied to simulator state, and verified against observed state.
    condition_application_results: list[dict[str, Any]] = field(
        default_factory=list
    )
    # Summary of condition lifecycle and verification outcomes across the
    # run. Keys: generated, received, applied, configuration_verified,
    # solver_verified, effect_assessed, rejected, unresolved, failed,
    # result_unavailable, not_consumed.
    condition_summary: dict[str, Any] = field(default_factory=dict)
    # Explicit schema version so manifest readers can distinguish
    # pre- and post-solver-verification manifests and apply
    # backward-compatible defaults.
    manifest_schema_version: str = "1.1"

    def manifest_hash(self) -> str:
        """Return the SHA-256 hash of this manifest content.

        The hash includes all content-describing fields. Wall-clock
        timestamps are not stored, so re-running the same configuration
        produces an identical hash.
        """
        return model_hash(self)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the manifest to a dictionary."""
        return {
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
            "scenario_version": self.scenario_version,
            "scenario_hash": self.scenario_hash,
            "dataset_ids": self.dataset_ids,
            "dataset_hashes": self.dataset_hashes,
            "model_schema_version": self.model_schema_version,
            "adapter_versions": self.adapter_versions,
            "solver_versions": self.solver_versions,
            "coordinator_version": self.coordinator_version,
            "configuration_hash": self.configuration_hash,
            "seed": self.seed,
            "simulation_start_time": self.simulation_start_time,
            "simulation_end_time": self.simulation_end_time,
            "macro_step_seconds": self.macro_step_seconds,
            "artefact_manifest": self.artefact_manifest,
            "status": self.status,
            "error_class": self.error_class,
            "dependency_evaluations": self.dependency_evaluations,
            "failed_ports": self.failed_ports,
            "ports_reduced_availability": self.ports_reduced_availability,
            "coupling_evaluations": self.coupling_evaluations,
            "coupling_definitions": self.coupling_definitions,
            "service_history": self.service_history,
            "unconsumed_coupling_conditions": self.unconsumed_coupling_conditions,
            "condition_application_results": self.condition_application_results,
            "condition_summary": self.condition_summary,
            "manifest_schema_version": self.manifest_schema_version,
            "manifest_hash": self.manifest_hash(),
        }
