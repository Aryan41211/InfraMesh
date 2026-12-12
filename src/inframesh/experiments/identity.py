"""Machine-readable experiment identity and provenance integrity.

Defines :class:`ExperimentIdentity`, a stable, machine-readable identity for
every benchmark experiment run. The identity contains every field required
for controlled comparability (Phase 11 section 3):

* benchmark ID, scenario ID, policy ID
* configuration hash, code revision, random seed, simulation horizon
* metric version
* start and completion timestamps
* execution status
* artifact hashes

Artifact hashes are content hashes (SHA-256) of the files produced by a
run, so that artefacts are preserved and traceable rather than silently
overwritten.

No hypothesis is assumed true; this is a bookkeeping and traceability
layer only.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Metric version for the resilience / deficit / T90 metric family used by
# Phase 11 experiments. Bumped whenever a metric definition changes.
METRIC_VERSION = "1.0"

# Execution lifecycle statuses. ``created`` covers the window between
# registering a run and starting execution; ``completed`` and ``failed`` are
# terminal.
STATUS_CREATED = "created"
STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"

TERMINAL_STATUSES = frozenset({STATUS_COMPLETED, STATUS_FAILED})


def stable_hash(value: Any) -> str:
    """Return a deterministic SHA-256 hex digest of a JSON-serialisable value.

    This is the single authoritative implementation of deterministic configuration
    hashing used across all experiment execution pathways (CLI, API, scenario,
    benchmark, and recovery-policy comparison). Serialization uses sorted keys and
    compact separators so that semantically identical configurations always produce
    the same hash.
    """
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def compute_file_hash(path: str | Path) -> str:
    """Return the SHA-256 content hash of a single file.

    Raises:
        FileNotFoundError: if the file does not exist.
        OSError: if the file cannot be read.
    """
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_artifact_hashes(
    output_dir: str | Path,
    include: list[str] | None = None,
) -> dict[str, str]:
    """Return a mapping of artefact filename -> SHA-256 content hash.

    Only regular files directly inside ``output_dir`` are hashed; nested
    directories are excluded so that transient solver caches are not
    accidentally fingerprinted. When ``include`` is provided, only the
    listed filenames are hashed (missing files are skipped, not failed).

    Args:
        output_dir: directory containing run artefacts.
        include: optional whitelist of artefact filenames to hash.

    Returns:
        Mapping of artefact relative filename to its SHA-256 hex digest.
    """
    directory = Path(output_dir)
    hashes: dict[str, str] = {}
    if not directory.is_dir():
        return hashes

    for entry in sorted(directory.iterdir()):
        if not entry.is_file():
            continue
        name = entry.name
        if include is not None and name not in include:
            continue
        hashes[name] = compute_file_hash(entry)
    return hashes


@dataclass(frozen=True)
class ExperimentIdentity:
    """Stable, machine-readable identity for one benchmark experiment run.

    Attributes:
        benchmark_id: stable identifier of the benchmark network setup
            (e.g. ``"ieee30-net3"``).
        scenario_id: stable identifier of the disruption scenario
            (e.g. ``"power_water_cascade_coupled"``).
        policy_id: recovery policy identifier for policy-comparison runs,
            or ``None`` for non-policy runs (e.g. ``"dependency_aware"``).
        config_hash: SHA-256 of the experiment configuration.
        code_revision: Git SHA of the code used to run the experiment.
        random_seed: random seed used for the run, or ``None`` when the run
            is non-deterministic or the seed is genuinely unknown.
        simulation_horizon_seconds: simulation horizon in seconds.
        metric_version: version of the metric definitions applied.
        started_at_utc: ISO-8601 UTC timestamp when the run started.
        completed_at_utc: ISO-8601 UTC timestamp when the run completed,
            or ``None`` while the run is still in progress.
        execution_status: one of ``"created"``, ``"running"``,
            ``"completed"``, ``"failed"``.
        artifact_hashes: mapping of artefact filename to SHA-256 content
            hash, computed after the run completes.
    """

    benchmark_id: str
    scenario_id: str
    policy_id: str | None
    config_hash: str
    code_revision: str | None
    random_seed: int | None
    simulation_horizon_seconds: int
    metric_version: str
    started_at_utc: str
    completed_at_utc: str | None
    execution_status: str
    artifact_hashes: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.execution_status not in (
            STATUS_CREATED,
            STATUS_RUNNING,
            STATUS_COMPLETED,
            STATUS_FAILED,
        ):
            raise ValueError(
                f"execution_status must be one of "
                f"{STATUS_CREATED!r}, {STATUS_RUNNING!r}, "
                f"{STATUS_COMPLETED!r}, {STATUS_FAILED!r}, "
                f"got {self.execution_status!r}"
            )
        if self.simulation_horizon_seconds <= 0:
            raise ValueError(
                "simulation_horizon_seconds must be > 0"
            )
        object.__setattr__(
            self,
            "metric_version",
            self.metric_version or METRIC_VERSION,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the identity."""
        return asdict(self)

    @property
    def is_complete(self) -> bool:
        """True when the run reached a terminal status."""
        return self.execution_status in TERMINAL_STATUSES

    @property
    def is_successful(self) -> bool:
        """True when the run completed successfully."""
        return self.execution_status == STATUS_COMPLETED


def build_identity(
    *,
    benchmark_id: str,
    scenario_id: str,
    policy_id: str | None = None,
    config_hash: str,
    code_revision: str | None = None,
    random_seed: int | None,
    simulation_horizon_seconds: int,
    metric_version: str = METRIC_VERSION,
    started_at_utc: str | None = None,
    completed_at_utc: str | None = None,
    execution_status: str = STATUS_RUNNING,
    artifact_hashes: dict[str, str] | None = None,
) -> ExperimentIdentity:
    """Construct an :class:`ExperimentIdentity` with sensible defaults.

    Args:
        benchmark_id: stable benchmark setup identifier.
        scenario_id: stable disruption scenario identifier.
        policy_id: recovery policy identifier, or ``None``.
        config_hash: SHA-256 of the experiment configuration.
        code_revision: Git SHA; defaults to the current checkout.
        random_seed: random seed for the run.
        simulation_horizon_seconds: simulation horizon in seconds.
        metric_version: metric definition version.
        started_at_utc: run start timestamp; defaults to now (UTC).
        completed_at_utc: run completion timestamp, or ``None``.
        execution_status: run status; defaults to ``"running"``.
        artifact_hashes: artefact filename -> SHA-256 mapping.

    Returns:
        An :class:`ExperimentIdentity` ready to be embedded in provenance.
    """
    if code_revision is None:
        from inframesh.experiments.reproducibility import current_git_sha

        code_revision = current_git_sha()
    if started_at_utc is None:
        started_at_utc = datetime.now(timezone.utc).isoformat()

    return ExperimentIdentity(
        benchmark_id=benchmark_id,
        scenario_id=scenario_id,
        policy_id=policy_id,
        config_hash=config_hash,
        code_revision=code_revision,
        random_seed=random_seed,
        simulation_horizon_seconds=simulation_horizon_seconds,
        metric_version=metric_version,
        started_at_utc=started_at_utc,
        completed_at_utc=completed_at_utc,
        execution_status=execution_status,
        artifact_hashes=artifact_hashes or {},
    )


def merge_identity_into_provenance(
    provenance: dict[str, Any],
    identity: ExperimentIdentity,
) -> dict[str, Any]:
    """Return a provenance dict with the experiment identity embedded.

    The identity is stored under ``provenance["experiment_identity"]`` and
    its scalar fields are also promoted to top-level provenance keys for
    convenient querying (``benchmark_id``, ``scenario_id``, etc.).

    Args:
        provenance: existing provenance dict (e.g. from
            :func:`reproducibility.build_provenance`).
        identity: experiment identity to embed.

    Returns:
        A new provenance dict containing the identity.
    """
    merged = dict(provenance)
    identity_dict = identity.to_dict()
    merged["experiment_identity"] = identity_dict
    # Promote scalar identity fields for top-level queryability.
    for key in (
        "benchmark_id",
        "scenario_id",
        "policy_id",
        "config_hash",
        "code_revision",
        "random_seed",
        "simulation_horizon_seconds",
        "metric_version",
        "started_at_utc",
        "completed_at_utc",
        "execution_status",
        "artifact_hashes",
    ):
        merged[key] = identity_dict[key]
    return merged
