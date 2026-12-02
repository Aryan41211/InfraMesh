# Phase 11 — Reproducibility and Provenance Report

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft  
**Classification:** Local research-engineering report, not external validation  

This report documents the reproducibility and provenance infrastructure for
Phase 11 experiments: experiment identity, provenance metadata, artefact
preservation, content hashing, and numerical reproducibility guarantees.

Source of truth:
- `src/inframesh/experiments/identity.py` — ExperimentIdentity
- `src/inframesh/experiments/reproducibility.py` — build_provenance

---

## 1. Experiment Identity

Every benchmark experiment run records a machine-readable
`ExperimentIdentity` containing all fields required for controlled
comparability (Phase 11 section 3):

| Field | Description |
|-------|-------------|
| benchmark_id | Stable benchmark setup identifier (e.g. "ieee-30-bus:wntr-net3") |
| scenario_id | Stable disruption scenario identifier |
| policy_id | Recovery policy identifier (or None for non-policy runs) |
| config_hash | SHA-256 of experiment configuration |
| code_revision | Git SHA of code used |
| random_seed | Random seed for the run |
| simulation_horizon_seconds | Horizon in seconds |
| metric_version | Metric definition version ("1.0") |
| started_at_utc | ISO-8601 UTC start timestamp |
| completed_at_utc | ISO-8601 UTC completion timestamp (None while running) |
| execution_status | "running" / "completed" / "failed" |
| artifact_hashes | Mapping of artefact filename → SHA-256 content hash |

### 1.1 Status Semantics

- `running`: Run in progress; `completed_at_utc` is None
- `completed`: Run finished successfully; `error` is None
- `failed`: Run terminated with error; `error` contains the message

Terminal statuses: `completed` and `failed`. A run is "complete" when it
reached either terminal status.

### 1.2 Identity in Provenance

The identity is embedded in provenance under `experiment_identity` and its
scalar fields are promoted to top-level provenance keys for convenient
querying (`benchmark_id`, `scenario_id`, `policy_id`, etc.).

Omitting identity preserves the historical provenance shape for backward
compatibility.

---

## 2. Provenance Metadata

`build_provenance()` (in `reproducibility.py`) produces a standalone
`provenance.json` artefact containing:

| Section | Fields |
|---------|--------|
| schema_version | Integer schema version (1) |
| generated_at_utc | ISO-8601 UTC generation timestamp |
| git_sha | Current checkout commit SHA (or None) |
| working_tree_dirty | Boolean / None (tracked file modifications) |
| config_hash | SHA-256 of config + inputs |
| rerun.command | Effective CLI command to reproduce the run |
| rerun.entry_point | Python module entry point |
| runtime.python | Python version |
| runtime.platform | OS platform |
| runtime.environment | Relevant environment variables |
| runtime.packages | Package versions (numpy, scipy, pandas, pandapower, wntr, sqlalchemy) |
| source_dataset_hashes | Source dataset content hashes |
| experiment_identity | Embedded ExperimentIdentity (when provided) |

### 2.1 Rerun Command

The rerun command uses effective parsed arguments (not default values),
so bounded or custom runs advertise their actual command. Fixed in Phase 8
and preserved in Phase 11.

### 2.2 Code Revision

`code_revision` / `git_sha` comes from `git rev-parse HEAD`. The dirty
flag distinguishes a clean checkout from local modifications. Historical
artefacts with `working_tree_dirty = null` are not rewritten; they retain
their original values.

---

## 3. Artefact Preservation

### 3.1 Output Directory

Each run writes to its own output directory (default `outputs/power_water/`,
gitignored). Historical artefacts are never silently overwritten.

### 3.2 Artefact Types

| Artefact | Description |
|----------|-------------|
| experiment_report.json / scenario_report.json | Run configuration, metrics, identity |
| provenance.json | Full provenance metadata |
| *_water_service_curve.json | Service availability curve points |
| uncertainty_report.json | Monte Carlo UQ results |
| policy_comparison_report.json | Multi-policy comparison results |
| requirements.txt | Dependency lock snapshot |

### 3.3 Content Hashing

`compute_file_hash()` and `compute_artifact_hashes()` (in `identity.py`)
compute SHA-256 content hashes of files and directories. Only top-level
regular files in the output directory are hashed; nested directories
(solver caches) are excluded. An optional `include` whitelist restricts
hashing to listed filenames.

### 3.4 No Silent Overwrites

Each run uses a unique output directory. Historical artefacts from
previous runs remain intact. This preserves evidence for audit and
reproducibility.

---

## 4. Numerical Reproducibility

### 4.1 Guarantee

All Phase 11 scenario runs are deterministic given identical configuration
and seed:
- Fresh network construction per run (no solver-state reuse)
- Fixed macro-step coordinator (one authoritative clock)
- Deterministic recovery scheduler (no wall-clock dependence)
- Explicit random seed

### 4.2 Tolerance

Bit-exact reproducibility is **not** guaranteed at float64 epsilon
(~1e-16) due to WNTR solver floating-point accumulation in service-history
values. Derived metrics (mean service, resilience, T90, cumulative
deficit) are reproducible within a documented **1e-4 absolute/relative
tolerance**, which encompasses all observed variation.

Manifest hash (`manifest_hash()`) may differ at float64 epsilon between
runs even when derived metrics match at 4 decimal places. This is
documented numerical variation, not genuine nondeterminism.

### 4.3 Phase 8 Boundary

The Phase 8 reproducibility check verified two fresh CLI invocations with
identical scientific metric sections and manifest hashes (bounded 4 h
configuration, explicit timeout). Phase 11 preserves this boundary.

---

## 5. What Is Not Guaranteed

- Bit-exact manifest hash across runs (float64 epsilon variation)
- Solver convergence on all networks (KY4 48 h is solver-infeasible)
- Identical results across different solver versions
- External validation or physical accuracy

---

## 6. Usage

```python
from inframesh.experiments.identity import (
    build_identity, compute_artifact_hashes, compute_file_hash,
    merge_identity_into_provenance,
)
from inframesh.experiments.reproducibility import build_provenance, write_provenance

# Build identity
identity = build_identity(
    benchmark_id="ieee-30-bus:wntr-net3",
    scenario_id="no_disruption_control",
    policy_id=None,
    config_hash="<sha256>",
    random_seed=42,
    simulation_horizon_seconds=172800,
)

# Embed in provenance
provenance = build_provenance(
    config=config, inputs=inputs, identity=identity
)
write_provenance(output_dir, provenance)

# Hash artefacts
hashes = compute_artifact_hashes(output_dir)
```
