# Project Status — Source of Truth

**Last pack audit:** 2026-11-24
**Implementation status:** P0–P4 implemented; P5–P9 are documented as `COMPLETE WITH DOCUMENTED LIMITATIONS`; P10 release readiness is evidenced in `governance/PHASE10_RELEASE_READINESS_2026_11_24.md`. Test totals are scope-specific and are recorded with exact commands in the phase completion records; this file does not assert a single current headline count. The P1 hardening sprint was a **workstream within P1**, not a separate phase.
**Active phase:** P10 — release and maintenance assessment. Dependency security is `NOT READY` because of the unresolved critical MapLibre advisory; external research validation remains unevidenced. No release, tag or deployment is authorized or performed.
**Current deliverable:** a locally runnable research testbed launched with `.\start.ps1` (FastAPI on :8000, Vite frontend on :5173), plus the reproducible local evidence in the phase completion records.

## Confirmed in this pack

- Project concept, MVP boundary and domain fidelity are specified.
- Key literature/datasets are identified with verification depth in `references/source_audit.md`.
- Major broken/outdated links and architecture ambiguities were corrected.
- Roadmap and phase-gate templates are defined; the roadmap contains exactly 11 phases (P0–P10).
- P0 feasibility report exists: `evidence/P0/P0_FEASIBILITY_REPORT.md` with five simulator compatibility experiments (pandapower, WNTR/EPANET, NetworkX, FastAPI, PostgreSQL) — four PASS, one deferred (PostGIS; SQLite/file prototype adopted per ADR-008).
- Core simulator stack verified on Python 3.12.10: pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7. The current lock (`requirements.txt`) and verified environment use FastAPI 0.119.1; the P0 evidence records FastAPI 0.162.3 from the P0 environment.
- P1 canonical domain model implemented in `domain/`: IDs, provenance, units, assets, service ports, topology, dependencies, DAG validation, serialization/content hash, synthetic fixtures, typed property schemas and unit hardening.
- P2 adapters implemented in `adapters/`: power (pandapower), water (WNTR/EPANET) and transport (NetworkX), each with synthetic and real-solver builds.
- P3–P6 implemented: deterministic macro-step coordinator and run manifest; service-port dependency DAG with response curves; repair-resource recovery policies; resilience, deficit and T90 metrics.
- P7 implemented: 17 custom REST endpoints and the React/TypeScript/Vite frontend with MapLibre mapping.
- P9 complete with limitations: provenance/security fixes, dependency advisory triage and frontend build baseline. P10 readiness evidence is recorded separately; release publication and deployment remain unauthorized.
- Numerical baselines audited: IEEE 30-bus (`pn.case_ieee30`) and WNTR Net3 reproduce with the documented configuration; see the numerical sign-off in `governance/execution_status.md`.

## Phase 3 — Solver-level verification and condition observability

Phase 3 hardened the operating-condition verification path so cross-domain
conditions are shown to be reflected in actual solver results, not merely
configured:

- `domain/port.py`: `ConditionApplicationResult` now carries `verification_level`
  (0–5), `configuration_state`, `solver_state`, `solver_executed`,
  `solver_error_code`, `effect_verified` and `effect_measure`; new lifecycle
  states `SOLVER_FAILED` and `RESULT_UNAVAILABLE` keep configuration
  verification distinct from solver verification.
- `adapters/water/solver_verification.py` (new): `verify_pump_status()` reads
  genuine WNTR time-indexed `results.link["status"]` output, maps WNTR
  timestamps to the coordinator clock, and distinguishes solver-failed,
  result-unavailable and solver-verified outcomes. `initial_status` is never
  treated as a solver result.
- `adapters/water/water_adapter.py`: step() performs genuine solver-result
  verification (level 4) plus physical-effect assessment (pump flow/head,
  level 5) so zero flow is not conflated with a disabled pump.
- `simulation/coordinator.py` + `simulation/run_manifest.py`: condition results
  are aggregated into the manifest with `condition_summary` and
  `manifest_schema_version` "1.1"; checkpoint/restore preserves condition
  results.
- `api/routes/conditions.py` (new): `GET /simulations/{run_id}/conditions`
  (filtered, paginated, with summary) and
  `GET /simulations/{run_id}/conditions/{condition_key}` (detail across
  timesteps); 404 for unknown run/key; no raw solver objects exposed.
- Frontend: `ConditionObservability` component with overview cards, filterable
  results table, verification indicators, condition detail panel and
  loading/empty/error states; `/conditions/:runId` route.
- Tests: unit tests for the verification model and consistency invariants;
  solver-backed tests for pump enabled/disabled/restored verification; API
  tests; coordinator checkpoint/restore test. The historical Phase 3 full
  suite result was 487 passed; it is not the current suite total.

## QA Phase 3 — End-to-end failure and recovery testing

QA Phase 3 tested how real failures propagate through the complete
co-simulation pipeline (coordinator → domain adapters → solver → results →
run manifest → API):

- `tests/integration/test_end_to_end_failure.py` (new): mid-run adapter
  failure (run aborts with FAILED status, completed steps preserved, no
  subsequent steps execute, failure reason preserved), partial-result and
  manifest integrity, multiple adapter failures, coupling failure
  propagation (dependent conditions not applied after upstream failure),
  checkpoint/restore under failure conditions (failed state not converted
  to success).
- `tests/unit/test_api_failures.py` (new): failed run retrieval via API
  (200 with failed status and manifest), condition observability for failed
  runs (solver_failed/result_unavailable entries), dependency endpoint error
  responses (404 for unknown adapter/port), GET 404 for non-existent
  runs/conditions.
- `frontend/src/components/geoUtils.ts` (new): pure
  `assetsToGeoJsonFeatures()` function extracted from MapView.renderAssets,
  converting assets with valid lat/lng into GeoJSON Point features.
- `frontend/src/components/MapView.tsx` (refactored): uses
  `assetsToGeoJsonFeatures()` instead of inline map/filter; no behavior
  change, improved separation of concerns and testability.
- Frontend tests: MapView, ScenarioBuilder, Dashboard, AssetList,
  SimulationView, MetricsView, Navbar, ConditionObservability, geoUtils.
  Full frontend suite: 67 passed.
- Historical QA Phase 3 results were 527 backend and 67 frontend tests passing
  (594 combined); the current frontend suite is 85 passing tests, and current
  backend results are recorded in the Phase 5–9 completion records.
- Ruff, TypeScript and frontend production build have passed at their recorded
  phase checkpoints; no broader claim is made here.

## Remaining conditions and limitations — do not overclaim

- No exact power/water benchmark case is selected and license-approved for MVP use; IEEE 30-bus and WNTR Net3 are uncalibrated feasibility fixtures only.
- No real Pune utility infrastructure dataset is included; OSM geography, benchmark utility networks and synthetic assets remain explicitly separate provenance layers.
- No domain model is calibrated to city measurements; no physical-accuracy claim is validated.
- No hypothesis has been empirically supported or rejected; P8 external review has not been conducted, so no novelty or paper-readiness claim is made.
- PostGIS is deferred; the prototype uses SQLite/file storage per ADR-008.
- No SCADA/OT integration, control action or exact critical-asset disclosure is in scope.
- No live deployment is claimed; the application is verified for local execution only, and remote CI results are not claimed unless observed.
- Critical `maplibre-gl` advisory GHSA-jrc7-96c5-q579 is unresolved; its fix is a breaking major upgrade. Dependency security is therefore `NOT READY`.
- No clean-release artefact bundle exists with a matching git SHA, config hash and standalone provenance for the reported experiments.

## P0 exit deliverables (complete)

The following `evidence/P0/` files exist and are tracked:

1. `source_register.csv` — source, exact version/date, URL, license, access date and use decision.
2. `software_compatibility.md` — tested OS, Python, Node, native libraries and simulator versions.
3. `dataset_governance/decisions.md` — exact candidate power/water cases, hashes, licenses and attribution.
4. `mvp_domain_spec.md` — asset classes, units, service definitions, assumptions and excluded physics.
5. `co-simulation_spike.md` — demonstrated coordinator-to-adapter exchange with deterministic time semantics.
6. `security_review.md` — data classification, attack surface and controls.
7. `p0_gate_report.md` — evidence, risks, decision and reviewer acknowledgement.
8. `P0_FEASIBILITY_REPORT.md` — experiment results, including the corrected Net3 hydraulic baseline.

P0 exit decision: **GO WITH CONDITIONS** (recorded in `evidence/P0/p0_gate_report.md`). The conditions — benchmark selection and licensing — remain open and do not block the implemented testbed, but they block claims of benchmark-validated results.
