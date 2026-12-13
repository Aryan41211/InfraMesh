# P11-R3 Artifact Integrity Contract

**Date:** 2026-12-13  
**Branch:** `main`  
**HEAD / origin/main:** `82974ac` (synchronized)  
**Depends on:** P11-R1 (canonical `ExperimentRunRecord`), P11-R2 (execution unification)  
**Status:** Design document — no implementation yet

This document defines the canonical artifact integrity contract for P11-R3.
It is based on actual repository conventions observed in
`src/inframesh/persistence/models.py`, `src/inframesh/experiments/identity.py`,
`src/inframesh/experiments/reproducibility.py`, and
`docs/research/phase11/P11_R3_ARTIFACT_ARCHITECTURE_AUDIT.md`.

This is a **design proposal**, not an implementation. No code changes are
made by this document.

---

## 1. Scope

The contract governs every artifact produced by an InfraMesh experiment
execution pathway:

- CLI cascade experiment (`experiment_report.json`, service curves,
  `provenance.json`, dependency lock)
- CLI uncertainty quantification (`uncertainty_report.json`,
  `provenance.json`, dependency lock)
- Recovery-policy comparison
  (`policy_comparison_report.json`, `provenance.json`)
- Controlled benchmark scenarios (`scenario_report.json`,
  `provenance.json`)
- Generic runner, multi-pump, interaction, robustness trials (no direct
  artifact writing today — delegates to caller)

Pathways that produce no artifacts (recovery API, API simulations,
ScenarioRunner) are in scope for the *interface* (they must not register
phantom artifacts) but produce zero artifact records.

---

## 2. Artifact Identity Model

An artifact is a single file produced by one experiment run. Each artifact
has a stable, globally unique identity that persists across process
restarts.

### 2.1 Required fields

| Field | Type | Constraint | Source convention |
|---|---|---|---|
| `artifact_id` | `String` | Primary key, non-empty, unique | UUID4, same convention as `ExperimentRun.id` |
| `run_id` | `String` | Foreign key → `experiment_runs.run_id`, non-nullable, indexed | Same stable run ID used across P11-R1/R2 |
| `campaign_id` | `String` | Foreign key → `experiment_runs.campaign_id`, nullable, indexed | Copied from the originating run's `campaign_id` |
| `artifact_type` | `String` | Non-empty, from controlled vocabulary | `report`, `service_curve`, `provenance`, `dependency_lock`, `manifest`, `other` |
| `logical_name` | `String` | Non-empty | The artifact's logical filename (e.g. `experiment_report.json`) |
| `storage_path` | `String` | Non-empty | Relative path under the run-scoped storage root |
| `media_type` | `String` | Non-empty | MIME type (e.g. `application/json`, `text/plain`) |
| `size_bytes` | `Integer` | Non-nullable, >= 0 | File size in bytes at registration time |
| `sha256_hash` | `String` | Non-nullable, 64 hex chars | SHA-256 content hash at registration time |
| `hash_algorithm` | `String` | Non-nullable, default `"sha256"` | Algorithm used for `sha256_hash` |
| `created_at_utc` | `DateTime` | Non-nullable | Registration timestamp (wall-clock UTC) |
| `integrity_status` | `String` | Non-nullable, from controlled vocabulary | `verified`, `missing`, `corrupted`, `incomplete`, `unsupported`, `unavailable` |
| `config_hash` | `String` | Foreign key → `experiment_runs.config_hash`, nullable | Copied from originating run |
| `code_revision` | `String` | Nullable | Copied from originating run |
| `random_seed` | `Integer` | Nullable | Copied from originating run |
| `metric_version` | `String` | Nullable, default `"1.0"` | From `identity.METRIC_VERSION` |
| `source_pathway` | `String` | Non-nullable | Execution pathway (e.g. `cli`, `api`, `scenario`, `benchmark`, `policy_comparison`, `generic_runner`, `robustness`) |

### 2.2 Optional fields

| Field | Type | Meaning when absent |
|---|---|---|
| `size_bytes` | `Integer` | `missing` — file size could not be determined at registration |
| `code_revision` | `String` | `unknown` — Git probe unavailable |
| `random_seed` | `Integer` | `not_applicable` — deterministic run, no stochastic component |
| `metric_version` | `String` | `not_applicable` — no metric definitions applied |

### 2.3 Controlled vocabularies

**`artifact_type`**: `report`, `service_curve`, `provenance`, `dependency_lock`, `manifest`, `other`

**`integrity_status`**: `verified`, `missing`, `corrupted`, `incomplete`, `unsupported`, `unavailable`

- `verified` — file exists and recomputed hash matches registered hash
- `missing` — registered storage path does not exist on disk
- `corrupted` — file exists but recomputed hash differs from registered hash
- `incomplete` — registration was interrupted (file exists but DB record lacks hash/size)
- `unsupported` — artifact type or format version not recognized by verifier
- `unavailable` — verification could not be performed (storage inaccessible, permission error)

### 2.4 Identity rules

1. **Stable unique identity.** Every registered artifact has exactly one
   `artifact_id`. Two artifacts with identical byte content may share the
   same `sha256_hash` but must have different `artifact_id` values if they
   are distinct logical artifacts (different run, name, or pathway).

2. **Run association mandatory.** An artifact record must reference an
   existing `experiment_runs.run_id`. Registration fails (no partial
   record) if the run does not exist.

3. **No silent overwrite.** Once an artifact is registered for a given
   `(run_id, logical_name)` pair, a subsequent registration with the same
   pair but different content must be rejected. A changed artifact receives
   a new `artifact_id` (new logical name or new run).

4. **No misleading successful records.** If artifact registration fails
   at any stage (filesystem write, hash computation, DB insert), no
   artifact record is left in a state that implies success.

5. **Integrity metadata is not scientific validity.** A `verified`
   integrity status means only that the stored bytes match the registered
   hash at verification time. It does not imply the simulation was
   scientifically valid, reproducible, or externally validated.

6. **Provenance fields are copied, not inferred.** `config_hash`,
   `code_revision`, `random_seed`, `metric_version` are copied from the
   originating `ExperimentRun` record. They are never computed or guessed
   by the artifact service.

---

## 3. Storage Layout

### 3.1 Run-scoped directory

Artifacts are stored under a run-scoped directory:

```
<storage_root>/<campaign_id or "default"/><run_id>/<logical_name>
```

Example:
```
outputs/experiments/campaign:policy:abc123/run:cli:restart:uuid123/experiment_report.json
outputs/experiments/campaign:policy:abc123/run:cli:restart:uuid123/provenance.json
outputs/experiments/default/run:scenario:uuid456/scenario_report.json
```

- `campaign_id` is used as the top-level segment when present; otherwise
  the literal segment `default`.
- `run_id` is the stable run ID from `ExperimentRun`.
- `logical_name` is the artifact's logical filename (sanitized — see
  Section 5.3).

### 3.2 Storage root

Configurable via `INFRAMESH_ARTIFACT_ROOT` environment variable, defaulting
to `outputs/experiments/` relative to the repository root. This directory
is gitignored (like the existing `outputs/power_water/`).

### 3.3 Physical vs logical names

`logical_name` is the human-readable artifact name (e.g.
`experiment_report.json`). `storage_path` is the relative path under the
storage root. These may differ if sanitization is required, but in the
default implementation they are identical after sanitization.

---

## 4. Registration Lifecycle

Artifact registration follows this ordered sequence. Each step is
independent; failure at any step leaves no misleading success state.

| Step | Action | Failure behavior |
|---|---|---|
| 1 | Validate `run_id` exists in `experiment_runs` | `ValueError` — no artifact record created |
| 2 | Validate `(run_id, logical_name)` uniqueness | `ValueError` — no artifact record created |
| 3 | Sanitize `logical_name` and compute `storage_path` | `ValueError` — no artifact record created |
| 4 | Write content to a temporary file in the same directory | `OSError` — temp file cleaned up, no DB record |
| 5 | Flush and close the temporary file | `OSError` — temp file cleaned up, no DB record |
| 6 | Compute SHA-256 hash and byte size | `OSError` — temp file cleaned up, no DB record |
| 7 | Atomically move temp file to `storage_path` | `OSError` — temp file cleaned up, no DB record |
| 8 | Insert artifact record into `artifact_manifest` table | `IntegrityError` — file left on disk (orphan), no DB record; detected by reconciliation |
| 9 | Set `integrity_status = "verified"` | N/A |

### 4.1 Filesystem/database transaction boundary

The filesystem and the relational database do **not** share a transaction.
If step 8 fails after step 7 succeeds, the file exists on disk without a
DB record. This is an **incomplete registration** state, detected and
reported by the reconciliation process (Section 8). It is never silently
deleted.

If step 7 fails after step 4-6, a temporary file may remain. Temporary
files use a `.tmp.<random>` suffix and are cleaned up on failure; any
remaining temp files are detected by reconciliation.

### 4.2 Atomic move

On Windows, `os.replace()` is atomic for same-directory moves. The temp
file is created in the same target directory as the final path to ensure
atomicity.

---

## 5. Storage Safety

### 5.1 Path traversal rejection

`logical_name` is rejected if it:
- Is empty or whitespace-only
- Contains `..` as a path component
- Is an absolute path
- Contains null bytes
- Contains characters invalid on Windows (`<`, `>`, `:`, `"`, `/`, `\`, `|`, `?`, `*`)

### 5.2 Storage root confinement

The resolved `storage_path` must be within the configured storage root.
`os.path.realpath()` is used to resolve symlinks before the containment
check.

### 5.3 No user-controlled filenames without sanitization

Artifact names produced by InfraMesh code (e.g.
`experiment_report.json`, `provenance.json`) are hardcoded and safe. Any
caller-supplied name is passed through the same sanitization.

---

## 5. Integrity Verification

### 5.1 Per-artifact verification

For a given `artifact_id`, verification performs:

1. Load the artifact record from `artifact_manifest`.
2. Resolve `storage_path` under the storage root.
3. Check file existence → `missing` if absent.
4. Check file is a regular file → `unsupported` if directory/special file.
5. Compute SHA-256 hash and byte size of the file.
6. Compare computed hash with registered `sha256_hash` → `corrupted` if
   mismatch.
7. Compare computed size with registered `size_bytes` → `corrupted` if
   mismatch.
8. Update `integrity_status` to `verified` on success, or the appropriate
   failure status.
9. Return a machine-readable result (never auto-repair).

**Never** overwrite the registered `sha256_hash` with a newly computed
hash during verification.

### 5.2 Run-level verification

For a given `run_id`, verification iterates all artifacts associated with
that run and returns:

| Field | Meaning |
|---|---|
| `run_id` | The run being verified |
| `total_artifacts` | Number of registered artifacts |
| `verified` | Count with `integrity_status = "verified"` |
| `missing` | Count with `integrity_status = "missing"` |
| `corrupted` | Count with `integrity_status = "corrupted"` |
| `incomplete` | Count with `integrity_status = "incomplete"` |
| `unsupported` | Count with `integrity_status = "unsupported"` |
| `unavailable` | Count with `integrity_status = "unavailable"` |
| `all_verified` | Boolean — `True` only if `total == verified` |

A run is **not** reported as fully artifact-verified if any required
artifact is missing or corrupted. Optional artifacts are distinguished
from required artifacts (see Section 7).

### 5.3 Verification does not mutate hashes

The registered `sha256_hash` and `size_bytes` are never updated by
verification. If a file has changed, the status is `corrupted`; the
correct artifact must be re-registered as a new artifact identity.

---

## 6. Reconciliation (non-destructive)

Reconciliation detects inconsistencies between the filesystem and the
`artifact_manifest` table without deleting or modifying anything.

### 6.1 Detection categories

| Category | Detection | Disposition |
|---|---|---|
| Orphaned files | Files in storage root with no DB record | Reported; not deleted |
| Orphaned records | DB records with no file on disk | Reported; `integrity_status` set to `missing` |
| Temp files | `.tmp.*` files in artifact directories | Reported; not deleted |
| Hash mismatches | File exists but hash differs from record | Reported; `integrity_status` set to `corrupted` |
| Size mismatches | File exists but size differs from record | Reported; `integrity_status` set to `corrupted` |

### 6.2 Reconciliation output

A machine-readable report listing each inconsistency with:
- `category` (one of the above)
- `artifact_id` (if applicable)
- `run_id` (if applicable)
- `storage_path`
- `recommended_action` (always manual — never automatic deletion)

### 6.3 No automatic deletion

Reconciliation never deletes files or DB records. Destructive remediation
requires explicit, separate authorization outside this contract.

---

## 7. Required vs Optional Artifacts

Each execution pathway may declare certain artifacts as **required** and
others as **optional**:

- **Required** artifacts must be present and verified for the run to be
  considered artifact-complete.
- **Optional** artifacts may be absent without affecting run-level
  verification status.

The required/optional classification is pathway-specific and documented
at the pathway level (Phase 4). It is not a property of the artifact
table itself — the `integrity_status` field applies uniformly.

---

## 8. Identity Rules Summary

| Rule | Statement |
|---|---|
| R1 | Every artifact has one `artifact_id`; identical bytes do not imply identical artifact |
| R2 | Every artifact references an existing `experiment_runs.run_id` |
| R3 | No registered artifact is silently overwritten |
| R4 | Failed registration leaves no misleading success record |
| R5 | `integrity_status = "verified"` means hash match only, not scientific validity |
| R6 | Provenance fields are copied from the run record, never inferred |
| R7 | Verification never mutates registered hash or size |
| R8 | Reconciliation is non-destructive; no automatic deletion |

---

## 9. What Is NOT Claimed

- Perfect reproducibility (depends on deterministic execution, dependencies,
  input data, configuration, environment)
- Tamper-proof storage (hashes detect accidental changes, not adversarial
  modification)
- Scientific validity (artifact integrity ≠ experiment validity)
- External validation (no claim of real-world accuracy)
- Production readiness (local SQLite/file prototype per ADR-008)

---

## 10. Next Steps

This contract informs the Phase 3 implementation:

1. SQLAlchemy `ArtifactManifest` model (additive, no existing table changes)
2. Alembic migration
3. Artifact repository (CRUD)
4. Artifact registration service (atomic write → hash → register → verify)
5. Integrity verification service (per-artifact and run-level)
6. API endpoints (list, metadata, verify, download)
7. Pathway integration (CLI, policy comparison, benchmark scenarios)
8. Tests (registry, integrity, filesystem safety, execution integration,
   restart persistence, regression)
9. Implementation documentation
   (`P11_R3_ARTIFACT_REGISTRY_IMPLEMENTATION.md`)
