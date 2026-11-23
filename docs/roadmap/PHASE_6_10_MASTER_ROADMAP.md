# InfraMesh — Phase 6–10 Master Roadmap (Repository-Audited)

**Date (planning):** 2026-04-15 (local)  
**Branch context:** `main` (this document is produced from a repository audit at the time of writing)  
**Scope:** Phase 6 through Phase 10 only. This is a planning document; it does **not** authorize or describe implementation commits beyond documentation workflow.  
**Source of truth for current status:** `docs/governance/project_status.md`, `docs/governance/execution_status.md`, `docs/governance/RECOVERY_5C3_NOTES.md`, `docs/governance/CHECKPOINT_INVENTORY_5C2.md`, `docs/governance/PERSISTENCE_NOTES_5C1.md`, and the audited `git` history on `main`.

## A. Executive summary

### Actual project status (verified)
- The repository is a monorepo with backend (`src/inframesh/`), frontend (`frontend/`), Alembic migrations (`alembic/`), tests (`tests/`), and extensive governance/research docs under `docs/`.
- Governance documents describe P0–P10 as implemented/locally verified in places, with explicit caveats: no calibrated real-city digital twin claims, synthetic/benchmark provenance must remain clear, no SCADA/OT integration, local verification framing, and open licensing/benchmark conditions in parts of P0/P8 narratives.
- Recent `main` history (relevant): `272f440` docs 5C-3 recovery notes, `2240c56` recovery metrics semantics (5C-3), `e02811c` coordinator checkpoint versioning/validation (5C-2 partial), `c176686` 5C-2 inventory, `2169ea8` 5C-1 persistence notes, plus earlier API schema/contract work.

### Phase 5 completion gate (honest)
Phase 5 is **not fully verified complete** as a single gate. Evidence exists for:
- Typed/shared API schema work in parts (see git history and `src/inframesh/api/schemas/`).
- Coordinator checkpoint schema versioning and validation (`SimulationCoordinator.CHECKPOINT_SCHEMA_VERSION`, validation in `restore_from_checkpoint`) and inventory documentation.
- Recovery metric semantics aligned to 5C-3 (`inframesh.recovery.metrics`) with focused tests passing at the time of audit notes.

Outstanding risks/gaps (must be treated explicitly):
- Database session/dependency-injection patterns and transaction integrity: present in codebase (`persistence/`, API deps) but require a targeted audit per route/service (not fully re-verified in this planning pass).
- Simulation-run request/response compatibility: routes exist; full contract matrix should be documented and tested where tightened.
- Checkpoint/restoration scope: recovery scheduling state (`recovery.scheduler.Scheduler`, `RepairTask`, `RepairResource` `to_dict/from_dict`) is checkpointable in code, but no unified versioning across all checkpoint producers is claimed; no repo-evidenced disk/DB process-restart end-to-end test beyond in-process patterns was established in the audited 5C work; parallel tree risk (`src/infraMesh/` copies) can cause drift.
- Recovery-policy comparison reproducibility: experiment helpers described as rebuilding independent copies; deterministic/order-independence tests and documented methodology should be enforced before strong claims.

### Are Phases 6–10 ready to begin?
**No, not unconditionally.** Phase 6 requires consistent metric semantics and provenance discipline; Phase 7 requires stable API contracts and honest UI semantics (repair vs verified restoration); Phases 8–10 depend on 6/7/9 foundations. A Phase 5 completion gate checklist is defined in Section C of this document and in `PHASE_6_10_EXECUTION_PLAN.md` (once created).

### Main architectural risks
- Dual/parallel package trees (`src/inframesh/` vs `src/infraMesh/`) risk divergence.
- Preservation of authoritative integer-microsecond simulation time and deterministic ordering is mandatory; any new code must not regress this.
- Research integrity: no calibrated city twin, no unsupported “superior” claims without reruns and documented baselines, no synthetic benchmarks presented as real-world validation.
- Frontend must remain API-backed, use only supplied coordinates, and distinguish physical repair/completion from verified service restoration.

### Recommended implementation order (summary)
1. Phase 5 completion gate (P5-G1–P5-G3).
2. Phase 6 (metrics and benchmarks, contract-first).
3. Phase 7 (frontend), after P5 contracts + P6 metric/UI contract stability.
4. Phase 8 (research validation), after P6/P7 freeze points documented.
5. Phase 9 (hardening/security/perf), default after core churn settles (limited parallelism only with disjoint files).
6. Phase 10 (release/readiness/docs consolidation).

## B. Verified current architecture (summary)

### Backend (`src/inframesh/`)
- **Domain:** `domain/` (IDs, units, assets, ports, topology, dependencies, geospatial helpers as referenced in governance).
- **Adapters:** `adapters/power/`, `adapters/water/`, `adapters/transport/` (synthetic and solver-backed paths described in governance/execution status).
- **Dependencies:** `dependencies/` evaluator/response logic used by coordinator and recovery eligibility paths.
- **Simulation:** `simulation/` including `coordinator.py`, `clock.py`, `event_queue.py`, `run_manifest.py`, persistence integration points.
- **Recovery:** `recovery/` (`policy.py`, `scheduler.py`, `repair_task.py`, `repair_resource.py`, `eligibility.py`, `metrics.py`). Experiments under `experiments/power_water/` include recovery comparison helpers.
- **API:** `api/` with `routes/` and `schemas/` (assets, scenarios, simulations, recovery, conditions, geospatial, dependencies, topology, metrics, reports as present in tree—verify at implementation time).
- **Persistence:** `persistence/` plus `alembic/` migrations.

### Frontend (`frontend/`)
React + TypeScript + Vite + MapLibre/ECharts patterns per repo docs and components (e.g. `MapView`, `Dashboard`, `ScenarioBuilder`, `SimulationView`, `MetricsView`, `ConditionObservability`, `AssetList`, `Navbar`).

### Experiments
`experiments/` includes `power_water/`, `research_validation/`, `robustness/`, `validation/` (per execution status).

### CI / ops / docs
`.github/workflows/` present (`python-ci.yml`, `frontend_ci.yml`). `docs/` structured (architecture, governance, maps, ml, operations, prompts, references, research, roadmap, security, testing). `start.ps1` preserved as Windows startup entrypoint.

### Verified vs assumed
Verified here: key recovery/simulation files and governance docs read, git history/status summarized, focused test outcomes cited from prior audit notes. Assumed until rechecked during implementation: full route inventory completeness, every migration/model alignment, all frontend state patterns, full CI job details beyond filenames.

## C. Phase 5 completion gate (blocking conditions)

| Item | Status (audit) | Gate requirement before heavy P6–P10 work |
|------|----------------|--------------------------------------------|
| DB session + DI + transaction integrity | Partially implemented / needs verification | Document canonical pattern; verify critical write paths; add/point to tests for rollback on representative flows (temp DB). |
| Typed API request/response contracts | Implemented in parts | Audit `api/routes/*` for loose `Any` where tightenable; ensure `simulations`/`recovery` explicit models or documented exceptions; update `docs/architecture/api_contracts.md` as appropriate. |
| Simulation-run body/query compatibility | Needs verification | Enumerate supported shapes; document; add compatibility tests if behavior preserved. |
| Checkpoint serialization/restoration (coordinator + recovery scope) | Partially implemented | Decide and document minimum viable persisted recovery checkpoint surface for P6–P7 needs OR explicitly defer with limits; address `src/infraMesh/` drift risk; consider unified versioning policy. |
| Recovery metric semantics | Improved (5C-3) | Sweep `src/inframesh` (and resolve duplicates) for stale metric field names/usages; keep tests aligned. |
| Recovery-policy comparison reproducibility | Partially implemented | Add/verify determinism/order-independence tests for comparison helpers; document methodology; forbid superiority claims without reruns. |

**Blocking rule:** do not start P6 changes that redefine metrics without metric consistency satisfied; do not start P7 recovery/resume UX implying unsupported persistence without documenting limits; do not start P8 policy-comparison experiments without reproducibility gates met.

## D. Phase 6 — Metrics & benchmark validation (definition)

### Purpose
Mathematically correct, reproducible, consistently defined metrics and benchmark/experiment plumbing aligned with existing code, preserving separation of physical repair vs verified service restoration and unresolved/censored time.

### Objectives
- Inventory metric-producing paths (`inframesh.metrics.*`, `inframesh.recovery.metrics`, experiment summaries, manifest fields).
- Produce a metrics/experiment contract (documented) for API/UI/experiments.
- Ensure benchmark runs reproducible (config + seed + input/version identifiers), results traceable.
- Tests for edge cases (no restoration, horizon censoring, multi-asset, missing data behavior).

### Workstreams (P6-A–P6-D)
- **P6-A:** metric inventory and mathematical correction; unit/naming reconciliation.
- **P6-B:** cross-domain/cascading measurements defined against existing service-port/dependency semantics; avoid double-counting vs recovery downtime where concepts differ.
- **P6-C:** experiment config serialization and provenance fields (git SHA/config hash/dataset IDs as applicable); align with existing `experiments/` patterns.
- **P6-D:** sensitivity/performance evaluation scoped to existing hooks (`metrics/monte_carlo.py`, `experiments/robustness/*`) with defined methodology.

### Key paths (verify before editing)
- `src/inframesh/recovery/metrics.py` (and resolve `src/infraMesh/` duplicates)
- `src/inframesh/metrics/*` (inspect actual modules)
- `src/inframesh/simulation/run_manifest.py` only if schema changes required (document versioning)
- `src/inframesh/experiments/power_water/*`, `src/inframesh/experiments/research_validation/*`
- Tests: `tests/unit/test_recovery_metrics.py`, existing `tests/unit/test_metrics*` as applicable, integration tests under `tests/integration/`

### Acceptance criteria (illustrative)
- Written metric contract lists definition, inputs, units, aggregation, missing/horizon/censoring behavior, edge cases.
- No stale recovery metric field names remain inappropriately in `src/inframesh` (with recorded verification).
- Focused pytest for modified modules passes; new tests cover all-unverified horizon, mixed cases, invalid inputs rejected.
- Experiment outputs include config id/hash, seed(s), git SHA or documented “unknown” in dev context, timestamp per documented schema.
- No claims of calibrated real-city validation introduced.

## E. Phase 7 — Frontend & digital twin experience (definition)

### Purpose
Reliable, coherent UI for inspection, scenarios, runs, failures/recovery context, and verified metrics without overstating capabilities.

### Objectives
- Audit frontend against APIs/models; API-backed values only.
- Map uses only supplied coordinates; edges only from model data.
- Distinguish repair/completion from verified service restoration in UI.
- Incremental accessibility/responsive/loading/error improvements (no rewrite unless justified).

### Workstreams
Shell/navigation, dashboard, map (`MapView`, `geoUtils`), assets, scenarios, simulation views, recovery views (if present), metrics charts, conditions/observability, experiments/results only if backed by API.

### Key paths (verify)
- `frontend/src/App.tsx`, `components/Navbar.tsx`, `pages/Dashboard.tsx`, `components/MapView.tsx`, `components/geoUtils.ts`, `components/AssetList.tsx`, `components/ScenarioBuilder.tsx`, `pages/SimulationView.tsx`, `pages/MetricsView.tsx`, `components/ConditionObservability.tsx`
- `frontend/src/services/api.ts`, `frontend/src/types/*`
- Vitest files under `frontend/src/**/*.test.tsx`

### Acceptance criteria (illustrative)
- No hardcoded fake production stats in changed paths.
- Map renders only valid-coordinate features from API; provenance/legend behavior preserved or improved per existing docs.
- Clear UI labeling: “repair completed” vs “service restored (verified)” where recovery shown.
- `tsc --noEmit`, frontend tests, and build pass for touched scope as applicable.

## F. Phase 8 — Research validation & experimental evaluation (definition)

### Purpose
Define scientifically demonstrable outcomes via controlled, reproducible experiments using existing experiment code; separate verification from external validation.

### Objectives
- Research question registry (RQ, hypothesis/exploratory label, variables, controls, metrics tied to P6, repeats/stats or descriptive-only, limitations).
- Reuse existing runners; no parallel framework.
- Report negative/null results; no unqualified superiority claims.

### Workstreams
P8-1 methodology docs (`docs/research/*`), P8-2 provenance/config discipline in `src/inframesh/experiments/**`, P8-3 analysis, P8-4 reproducible reporting under agreed gitignored/output locations.

### Acceptance criteria (illustrative)
- Each RQ documented with required fields above.
- At least one documented end-to-end experiment produces artifacts with manifest (seed/config hash/git SHA as specified).
- No unsupported novelty/superiority statements.

## G. Phase 9 — System hardening, security & performance (definition)

### Purpose
Reliability, security posture clarity, performance discipline without premature infrastructure.

### Objectives
- Evidence-based security review and fixes; dependency audits; runtime safety (subprocess/timeouts/cleanup); logging review; performance measured before optimizing; CI improvements only if justified.
- No Kubernetes/Kafka/Redis/microservices/Docker mandates/auth systems added without documented approved decision.

### Workstreams
Security docs/tests, deps (`pyproject.toml`, `requirements.txt`, `frontend/package.json`), config/secrets, API/DB reliability, solver/subprocess safety, concurrency limits (documented), observability, profiling, CI workflows, backup/recovery docs alignment.

### Acceptance criteria (illustrative)
- Confirmed issues tracked with evidence/severity/fix/tests.
- No claimed unresolved critical/high without evidence listed as blockers for P10.
- CI green on targeted jobs with documented changes.

## H. Phase 10 — Production readiness, documentation & release (definition)

### Purpose
Reproducible install/run/docs and explicit readiness classification; no false “production ready”.

### Objectives
- Verify `start.ps1`-based Windows flow and documented alternatives; migrations/startup/health; consolidate docs; release notes/readiness table.
- Preserve `start.ps1`. No publish/deploy without authorization.

### Readiness classification
Each area: **VERIFIED READY** / **READY WITH LIMITATIONS** / **NOT READY** / **NOT APPLICABLE** with evidence.

### Acceptance criteria (illustrative)
- Documented local run path works or blockers listed.
- Readiness table completed.
- Licensing/attribution and limitations explicit.

## I. References (documents in repo)
- `docs/roadmap/master_roadmap.md` (historical phase gates)
- `docs/governance/project_status.md`, `docs/governance/execution_status.md`
- `docs/governance/RECOVERY_5C3_NOTES.md`, `docs/governance/CHECKPOINT_INVENTORY_5C2.md`, `docs/governance/PERSISTENCE_NOTES_5C1.md`
- `docs/architecture/*`, `docs/research/*`, `docs/testing/*`, `docs/security/*`
