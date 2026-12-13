# P11-R3 Artifact Architecture Audit

**Date:** 2026-12-13  
**Branch:** `main`  
**HEAD / origin/main:** `ed28ce5` (synchronized)  
**Status:** Preflight verified — P11-R1 (canonical run record) and P11-R2 (execution unification) are complete; 308 tests pass; artifact registry does not yet exist.

This document audits the current artifact lifecycle in InfraMesh to inform the design of the P11-R3 immutable artifact registry.

---

## 1. Existing Artifact-Producing Execution Pathways

### 1.1 CLI — power->water cascade (`experiments/power_water/cli.py`)

| Field | Value |
|---|---|
| Entry point | `python -m inframesh.experiments.power_water.cli` |
| Function | `_write_artefacts()` (line 268) |
| Output directory | `outputs/power_water/` (default, caller-overridable, gitignored) |
| Artifacts produced | `experiment_report.json`, `isolated_water_service_curve.json`, `coupled_water_service_curve.json`, `provenance.json` (via `write_provenance`), `requirements.lock` or `requirements.txt` (via `write_dependency_lock_snapshot`) |
| Run association | None on disk — only in-memory `ExperimentResult`; run ID not embedded in filenames |
| Integrity | `compute_artifact_hashes(args.output)` called after write; hashes stored in `ExperimentRun.artifact_hashes` DB column |
| Overwrite protection | None — `os.makedirs(output_dir, exist_ok=True)`; fixed filenames silently overwrite prior runs |
| Persistence | Files on disk survive restart; metadata in `experiment_runs` table survives restart |
| Retrieval by run ID | Not possible from disk — run ID not in filename or directory name |
| Current limitation | Fixed output directory and filenames allow silent overwrite of historical evidence |

### 1.2 CLI — uncertainty quantification (`cli.py` `_run_uncertainty_cli`)

| Field | Value |
|---|---|
| Entry point | `python -m inframesh.experiments.power_water.cli uncertainty` |
| Function | inline artifact writing (lines ~472-570) |
| Output directory | `outputs/power_water/` (default) |
| Artifacts produced | `uncertainty_report.json`, `provenance.json`, `requirements.lock` or `requirements.txt` |
| Run association | None on disk |
| Integrity | `compute_artifact_hashes(args.output)` called after write |
| Overwrite protection | None |
| Persistence | Files on disk; metadata in DB |
| Retrieval by run ID | Not possible |
| Current limitation | Same as CLI cascade — fixed directory, silent overwrite |

### 1.3 Policy comparison (`experiments/power_water/policy_comparison.py` `write_comparison_artefacts`)

| Field | Value |
|---|---|
| Entry point | `policy_comparison.write_comparison_artefacts()` |
| Output directory | Caller-specified |
| Artifacts produced | `policy_comparison_report.json`, `provenance.json` |
| Run association | Report contains `config_hash` and per-policy metrics; run IDs not yet stored in report (P11-R2 added run_id to report) |
| Integrity | `compute_artifact_hashes(output_dir)` called after write |
| Overwrite protection | None — `os.makedirs(output_dir, exist_ok=True)`; fixed filenames |
| Persistence | Files on disk; metadata in DB |
| Retrieval by run ID | Not possible from disk |
| Current limitation | Fixed filenames allow silent overwrite |

### 1.4 Controlled benchmark scenarios (`experiments/power_water/scenarios.py` `write_scenario_artefacts`)

| Field | Value |
|---|---|
| Entry point | `scenarios.write_scenario_artefacts()` |
| Output directory | Caller-specified |
| Artifacts produced | `scenario_report.json`, `provenance.json` |
| Run association | Report contains `identity.to_dict()`; run ID not stored |
| Integrity | Not computed (no `compute_artifact_hashes` call) |
| Overwrite protection | None |
| Persistence | Files on disk; no artifact metadata in DB |
| Retrieval by run ID | Not possible |
| Current limitation | No integrity hashing, no DB artifact references |

### 1.5 Generic runner (`experiments/power_water/generic_runner.py`)

| Field | Value |
|---|---|
| Entry point | `run_experiment()` |
| Output directory | None — delegates to CLI for artifact writing |
| Artifacts produced | None directly — returns `ExperimentResult` with `manifest_hash` |
| Run association | N/A |
| Integrity | N/A |
| Overwrite protection | N/A |
| Persistence | N/A |
| Retrieval by run ID | N/A |
| Current limitation | Artifact writing delegated to caller (CLI); no standalone artifact registry integration |

### 1.6 Multi-pump scenarios (`experiments/power_water/multi_pump.py`)

| Field | Value |
|---|---|
| Entry point | `run_scenario()` |
| Output directory | None — returns `ScenarioResult` |
| Artifacts produced | None directly |
| Run association | N/A |
| Integrity | N/A |
| Current limitation | No artifact writing |

### 1.7 Interaction analysis (`experiments/power_water/interaction.py`)

| Field | Value |
|---|---|
| Entry point | `run_interaction_analysis()` / `_cell()` |
| Output directory | None |
| Artifacts produced | None directly — returns `InteractionCell` objects |
| Run association | N/A |
| Current limitation | No artifact writing |

### 1.8 Robustness trials (`experiments/power_water/robustness.py` `run_trial`)

| Field | Value |
|---|---|
| Entry point | `run_trial()` |
| Output directory | None |
| Artifacts produced | None directly — returns `TrialOutcome` objects |
| Run association | N/A |
| Current limitation | No artifact writing |

### 1.9 ScenarioRunner (`scenarios/runner.py`)

| Field | Value |
|---|---|
| Entry point | `run_isolated()`, `run_coupled()`, `compare()` |
| Output directory | None |
| Artifacts produced | None directly — returns `ScenarioRun` / `ComparisonResult` |
| Run association | N/A |
| Current limitation | No artifact writing |

### 1.10 Recovery API (`api/routes/recovery.py`)

| Field | Value |
|---|---|
| Entry point | `POST /api/v1/recovery/schedule`, `POST /api/v1/recovery/compare` |
| Output directory | None |
| Artifacts produced | None — returns results in HTTP response body |
| Run association | Run IDs now included in responses (P11-R2) |
| Current limitation | No artifacts written to disk |

### 1.11 API simulations (`api/routes/simulations.py`)

| Field | Value |
|---|---|
| Entry point | `POST /api/v1/simulations/run`, `POST /api/v1/simulations/dependencies` |
| Output directory | None |
| Artifacts produced | None — returns manifest in HTTP response; stores manifest hash in DB |
| Run association | Run ID in response |
| Current limitation | No artifacts written to disk |

---

## 2. Existing Artifact Infrastructure

### 2.1 Database columns (`persistence/models.py` `ExperimentRun`)

| Column | Type | Nullable | Purpose |
|---|---|---|---|
| `artifact_hashes` | JSON | False | filename -> SHA-256 mapping (populated by CLI/policy comparison) |
| `service_curve_refs` | JSON | False | list of service curve artifact path references |
| `manifest_hash` | String | True | hash of simulation run manifest |
| `provenance` | JSON | False | full provenance bundle |
| `rerun_command` | String | True | command to reproduce the run |

### 2.2 Hashing utilities (`experiments/identity.py`)

| Function | Purpose |
|---|---|
| `stable_hash(value)` | Deterministic SHA-256 of JSON-serialisable value (sorted keys, compact separators) |
| `compute_file_hash(path)` | SHA-256 of a single file (65536-byte chunks) |
| `compute_artifact_hashes(output_dir, include=None)` | filename -> SHA-256 for regular files directly in directory (excludes nested dirs) |

### 2.3 Provenance writing (`experiments/reproducibility.py`)

| Function | Purpose |
|---|---|
| `write_provenance(output_dir, provenance)` | Writes `provenance.json` to output directory |
| `write_dependency_lock_snapshot(output_dir)` | Copies `requirements.lock` or `requirements.txt` to output directory |

### 2.4 Storage conventions

| Convention | Detail |
|---|---|
| Default output dir | `outputs/power_water/` (gitignored) |
| File naming | Fixed names: `experiment_report.json`, `policy_comparison_report.json`, `scenario_report.json`, `provenance.json`, `isolated_water_service_curve.json`, `coupled_water_service_curve.json`, `uncertainty_report.json` |
| Directory scoping | None — all CLI runs default to same directory |
| Immutable flag | None |
| Content-addressed storage | None |
| Atomic write | None — direct `json.dump()` to final path |

---

## 3. Verified Gaps (from P11-A Experimental Integrity Audit)

The P11-A `P11_A_EXPERIMENTAL_INTEGRITY_AUDIT.md` confirms the following gaps (§2 row 24, §3 items 2, 4, 35):

| # | Gap | Evidence | Severity |
|---|---|---|---|
| G1 | **No artifact manifest table** — no table with artifact name, path/URI, SHA-256, size, producer run ID, immutable flag | §2 row 24, §3 item 2 | High |
| G2 | **No run-scoped output directories** — CLI defaults to `outputs/power_water/` for all runs | §3 item 35 | High |
| G3 | **No overwrite protection** — fixed filenames silently overwrite prior evidence | §2 risk R6, §3 item 35 | High |
| G4 | **Artifact hashes not universally computed** — scenarios.py doesn't call `compute_artifact_hashes` | §2 row 24 | Medium |
| G5 | **No atomic write** — direct `json.dump()` to final path; interrupted writes leave partial files | §3 risk R5 | Medium |
| G6 | **No artifact retrieval API** — no endpoint to list/download artifacts by run ID | §3 item 38 (partial) | Medium |
| G7 | **No integrity verification endpoint** — no way to check stored artifact against registered hash | New requirement for P11-R3 | High |
| G8 | **No reconciliation process** — no way to detect files without registry records or records without files | New requirement for P11-R3 | High |

---

## 4. Pathway Coverage Summary

| Pathway | Produces artifacts | Run association on disk | Integrity hashing | Overwrite protection | DB artifact references |
|---|---|---|---|---|---|
| CLI cascade | Yes | No | Yes (post-hoc) | No | Yes (artifact_hashes column) |
| CLI uncertainty | Yes | No | Yes (post-hoc) | No | Yes (artifact_hashes column) |
| Policy comparison | Yes | No | Yes (post-hoc) | No | Yes (artifact_hashes column) |
| Benchmark scenarios | Yes | No | No | No | No |
| Generic runner | No (delegated) | N/A | N/A | N/A | N/A |
| Multi-pump | No | N/A | N/A | N/A | N/A |
| Interaction | No | N/A | N/A | N/A | N/A |
| Robustness | No | N/A | N/A | N/A | N/A |
| ScenarioRunner | No | N/A | N/A | N/A | N/A |
| Recovery API | No | N/A | N/A | N/A | N/A |
| API simulations | No | N/A | N/A | N/A | No |

---

## 5. Design Constraints for P11-R3

1. **No new infrastructure** — no S3, cloud storage, Redis, Kafka, Kubernetes, or distributed architecture. Local file-based storage only (consistent with ADR-008 SQLite/file prototype).
2. **Preserve existing artifacts** — do not delete or modify any user-generated artifacts in `outputs/` or `logs/`.
3. **Backward compatible** — existing `ExperimentRun.artifact_hashes` column must remain usable; new artifact table is additive.
4. **Windows-compatible** — no case-only moves/deletes; use standard `pathlib` and `shutil` operations.
5. **No destructive cleanup** — reconciliation is non-destructive; explicit authorization required for deletion.
6. **No automatic overwrite** — changed artifacts get new identity; historical artifacts preserved.

---

## 6. Preflight Stop-Condition Check

| Condition | Status |
|---|---|
| Branch is `main` | PASS |
| `HEAD == origin/main` | PASS (ed28ce5) |
| Tracked working-tree status known | PASS (`repository.py` modified — pre-existing P11-R2 campaign_id change, to be preserved) |
| Untracked artifacts identified | PASS (3 test files + evidence artifacts listed above) |
| P11-R1 acceptance criteria met | PASS (ExperimentRunRecord, persistence, lifecycle, restart tests all verified) |
| P11-R2 acceptance criteria met | PASS (all 6 execution pathways use canonical record; 308 tests pass) |
| Database migration state | PASS (experiment_runs table exists with artifact_hashes, service_curve_refs, manifest_hash columns) |
| Canonical ExperimentRunRecord model | PASS (verified in `experiments/run_record.py`) |
| Successful-run persistence tests | PASS (`test_experiment_run_restart.py`, `test_experiment_run_repository.py`) |
| Failed-run persistence tests | PASS (same files cover failed runs) |
| Application restart-persistence evidence | PASS (verified via subprocess probes) |

**Preflight result: PASSED. No stop conditions triggered. Proceeding to Phase 2.**

---

## 7. Recommended P11-R3 Scope

Based on this audit, P11-R3 should implement:

1. **Artifact registry table** (`artifact_manifest`) with: artifact_id, run_id, campaign_id, artifact_type, logical_name, storage_path, media_type, size_bytes, sha256_hash, hash_algorithm, created_at_utc, integrity_status, provenance fields
2. **Alembic migration** (additive, no existing table modifications)
3. **Artifact registry repository** (CRUD operations)
4. **Artifact registration service** (atomic write → hash → register → verify)
5. **Integrity verification service** (recompute hash, compare with registered, report status)
6. **Run-scoped storage** (`outputs/<campaign_id>/<run_id>/<logical_name>`)
7. **Overwrite protection** (reject registration when logical name already exists for a run)
8. **API endpoints** (list artifacts by run, get artifact metadata, verify integrity, download artifact)
9. **Integration with existing pathways** (CLI, policy comparison, benchmark scenarios register their actual artifacts)
10. **Non-destructive reconciliation** (detect files without records, records without files)
11. **Tests** for all of the above
12. **Documentation** (`P11_R3_ARTIFACT_INTEGRITY_CONTRACT.md`, `P11_R3_ARTIFACT_REGISTRY_IMPLEMENTATION.md`)

---

**Next step:** Phase 2 — Define the Artifact Integrity Contract (`docs/research/phase11/P11_R3_ARTIFACT_INTEGRITY_CONTRACT.md`).
