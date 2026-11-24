# InfraMesh — Phase 6–10 Technical Specifications (Contracts & Requirements)

**Purpose:** Define concrete contracts for metrics, experiments, API/UI integration expectations, security, performance, and release verification to support Phase 6–10 implementation without rediscovery.

## 1. Metric definitions (Phase 6)

All simulation-time durations in recovery/metrics code follow **seconds of simulation time** unless a helper explicitly converts from hours (e.g. `repair_hours_to_seconds`). Authors must state units in code docstrings and in any user-facing label.

### 1.1 Recovery metrics (`inframesh.recovery.metrics`, 5C-3 semantics)
- **Failure timestamp** (per task/measurement): simulation time when the asset/service entered failed state context for that measurement.
- **Physical repair completion timestamp**: simulation time when repair work completed (physical job done).
- **Verified service restoration timestamp**: simulation time when service was verified restored; **only** when evidence exists (e.g. eligibility/dependency/coupling checks confirmed). Must not be inferred from physical completion alone.
- **Observation horizon**: analysis window end (simulation seconds). No restoration time is invented past evidence rules; unresolved/censored means not observed restored by horizon.

**`RecoveryMeasurement` (conceptual fields):**
- `task_id`, `failure_time_seconds >= 0`
- `physical_completion_seconds >= failure_time_seconds`
- `service_restored: bool`
- `service_restoration_seconds` required and >= physical completion when `service_restored` is True; must be None/omitted semantics per current dataclass rules when not restored (see implementation).

**`RecoveryMetrics` (current expected fields, verify in code):**
- `horizon_seconds`
- `physical_repair_seconds` (sum of physical repair durations per measurement, aggregated as implemented)
- `verified_service_restoration_seconds` (sum/aggregate only for verified restorations within horizon rules)
- `total_service_downtime_seconds` = verified downtime contribution + unresolved/censored downtime up to horizon (censored at horizon: `max(0, horizon - failure_time)` for unresolved tasks), with no double-counting.
- `unresolved_downtime_seconds`
- `verified_restorations`, `unresolved_restorations`, `censored_task_count`, `double_counted_tasks` (list; should remain empty if logic is correct; any non-empty requires investigation)

**Rules:**
- Do not count physical completion as service restoration.
- Do not invent timestamps.
- If a restoration timestamp is beyond horizon under current rules, treat as not observed within horizon per `RECOVERY_5C3_NOTES.md` (verify implementation).

### 1.2 Other metric modules (`inframesh.metrics.*`)
The verified inventory, formulas, units, aggregation levels, horizon behavior,
missing-data rules and edge cases are recorded in
`docs/architecture/METRICS_AND_EXPERIMENT_CONTRACT.md`. Any future change to a
metric producer must update that contract in the same change set.

## 2. Experiment contracts (Phase 8)

### 2.1 Provenance (minimum)
Experiment outputs MUST include the version-1 provenance schema defined in
`docs/architecture/METRICS_AND_EXPERIMENT_CONTRACT.md` and emitted by
`inframesh.experiments.reproducibility.build_provenance()`. In summary:
`schema_version`, `generated_at_utc`, `git_sha` (nullable),
`working_tree_dirty` (nullable), `config_hash`, `rerun`, `runtime` and
`source_dataset_hashes`. Seed and dataset identifiers are covered by the
hashed config/inputs bundle; the rerun command names the concrete CLI
invocation. A dirty or unavailable checkout is reported as-is, never as a
clean reproducible release.

### 2.2 Reproducibility rules
- Same config + same seeds + same code/data inputs => bitwise or numerically equivalent results within documented floating-point tolerance (state tolerance).
- Monte Carlo / stochastic runs must record master seed and trial count.

### 2.3 Reporting rules
- Separate: software verification, benchmark verification, reproducibility check, external validation.
- No claim of “superior to X” without named baselines, identical scenarios/resources, and rerun evidence.

## 3. Frontend functional contracts (Phase 7)

- All numeric/time displays for simulation/recovery/metrics must come from API responses (no hardcoded “demo” numbers in production paths).
- Map: only render points/features with valid coordinates from backend; do not infer edges from geography except where backend provides topology/edges.
- Recovery UI: when showing repair lifecycle and service state, label **“repair completed (physical)”** vs **“service restored (verified)”** distinctly when both concepts appear.
- Error/loading/empty states required for major data fetches (dashboard, map data, simulation list/detail, metrics views).
- Accessibility: align with `ACCESSIBILITY_AUDIT.md` and `RESPONSIVE_REVIEW.md` where applicable; keyboard navigation for primary flows.

## 4. API integration expectations

- Prefer Pydantic response models on FastAPI routes (or documented exceptions). Breaking changes to existing clients require migration notes in docs.
- Error responses should use consistent HTTP status codes and JSON error bodies as established in `api` patterns (inspect `api/routes/*` and tests).
- Pagination/filtering: document defaults and limits if added (do not silently change existing behavior).

## 5. Security requirements (Phase 9)

- No secrets in repository; `.env.example` must list required variables without real values.
- Validate and bound user/file inputs on API and experiment loaders (paths, sizes) where applicable.
- Solver/subprocess calls must have timeouts and controlled environments; failures logged without leaking sensitive internals to end users inappropriately.
- Dependency vulnerabilities: address critical/high per project policy documented in `docs/security/security.md` and governance; if not fixed immediately, record risk and mitigation.
- No authentication/authorization system added unless explicitly approved with threat model documented.

## 6. Performance requirements (Phase 9)

- Measure before optimize: record baseline command, dataset/config, hardware assumptions in docs for any performance claim.
- Avoid unbounded memory growth in long simulations; prefer streaming/pagination for large result sets where already patterned.
- CI performance: do not add long-running jobs to default required checks without approval; mark optional/extended suites clearly.

## 7. Release verification requirements (Phase 10)

- Fresh environment install path documented and tested on Windows via `start.ps1` at minimum; note other OS status.
- Alembic migrations: documented upgrade path on empty and from last known baseline (as per repo practice).
- Health/readiness endpoints (if present) documented with expected responses.
- “Release readiness” table completed per `PHASE_6_10_MASTER_ROADMAP.md` Section H with evidence links (commands, logs summaries, or doc references).

## 8. Non-goals (reminder)
- No Kubernetes/Docker mandates, no new message brokers, no SCADA/OT, no calibrated real-city claims unless data and validation approved.
