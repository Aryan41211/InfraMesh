# InfraMesh — Phase 6–10 Test & Verification Matrix

**Purpose:** Consolidated testing strategy for Phases 6–10. Mark files as **existing** or **proposed (new)** explicitly. Do not assume proposed files exist.

## 1. Backend (Python / pytest)

| Area | Existing test files (examples — verify) | Proposed / missing | Commands | Expected verification | Dependencies | Required for phase completion? |
|------|----------------------------------------|--------------------|----------|----------------------|--------------|--------------------------------|
| Recovery metrics (5C-3) | `tests/unit/test_recovery_metrics.py` | Add cases: horizon == failure edge, restoration beyond horizon rule, all-unverified batch | `pytest tests/unit/test_recovery_metrics.py -q` | All pass; matches `RECOVERY_5C3_NOTES.md` and specs | P5-G1/G2 if tree fixed | P6 |
| Recovery policy / power-water | `tests/integration/test_power_water_recovery.py`, `tests/integration/test_power_water_recovery_integration.py` | Order-independence, repeated-run deterministic equality if absent | `pytest tests/integration/test_power_water_recovery.py tests/integration/test_power_water_recovery_integration.py -q` | Deterministic for fixed inputs | P5-G5 | P6/P8 evidence |
| Coordinator checkpoints | `tests/unit/test_coordinator_checkpoint_events.py`, `tests/unit/test_coordinator.py` (and related) | Broaden invalid payload tests only if scope expands | `pytest tests/unit/test_coordinator_checkpoint_events.py tests/unit/test_coordinator.py -q` | Version validation and restore rules enforced | P5-G2 | P5 gate / P6 safety |
| API general/failures | `tests/unit/test_api.py`, `tests/unit/test_api_failures.py` | Contract tests for tightened `simulations`/`recovery` routes | `pytest tests/unit/test_api.py tests/unit/test_api_failures.py -q` (plus targeted files) | 4xx on invalid payloads; responses match contracts | P5-G3 | P6/P7 |
| Metrics modules (general) | `tests/unit/test_metrics*.py` (enumerate actual names) | Expand edge cases per P6 contract | `pytest -q tests/unit/test_metrics*` (adjust glob to repo) | All pass | P6-A contract | P6 |
| Persistence / DB (if applicable) | `tests/test_database_bootstrap.py`, `tests/test_persistence_restart.py` (from earlier notes) | Transaction rollback tests for key services if missing | `pytest tests/test_database_bootstrap.py tests/test_persistence_restart.py -q` (and new DB tests) | Isolated temp DBs; no prod DB writes | P5-G3 | P5 gate / P9 |
| Experiments provenance | Varies under `tests/` related to experiments | Config validation + deterministic smoke tests (proposed) | Targeted `pytest` paths | Manifests/fields present; small reruns stable | P6-C | P8 |
| Security | `tests/test_security.py` (if present) | New tests for confirmed fixes only | `pytest tests/test_security.py -q` | Pass; no false security claims | P9-A | P9/P10 |

## 2. Frontend (Vitest / TypeScript)

| Area | Existing | Proposed / missing | Commands | Expected verification | Dependencies | Phase |
|------|----------|--------------------|----------|----------------------|--------------|-------|
| Components/pages | `frontend/src/**/*.test.tsx` (e.g. MapView, Dashboard, AssetList, SimulationView, MetricsView, Navbar, ScenarioBuilder, ConditionObservability, geoUtils) | Tests for repair-vs-restoration labels and for any new recovery UI semantics | `cd frontend && npm test` or `npx vitest run` | Pass; new assertions on semantics | P7 | P7 |
| Type safety | `tsc` in CI/scripts | Ensure `tsc --noEmit` in release checks | `cd frontend && npx tsc --noEmit` | No type errors | P5-G3/P6 contracts | P7/P10 |
| Build | Vite build in CI | Verify production build on release candidate | `cd frontend && npm run build` | Build succeeds | — | P10 |

## 3. Integration / end-to-end (selective)

| Area | Existing | Proposed / missing | Commands | Notes | Phase |
|------|----------|--------------------|----------|-------|-------|
| Full backend suite | Per `docs/governance/execution_status.md` (large suite) | Run selectively during dev; full run at release gate | `pytest` (repo root) — **may be slow** | Record results in P10 evidence; do not run blindly during planning | P10 |
| Full frontend suite | Vitest suite in `frontend/` | — | `cd frontend && npm test` | As above | P10 |
| Manual workflows | Documented in governance/docs | Scripted checklists for sim run, recovery compare, metrics view | Manual + screenshots/log snippets in docs if required | Windows `start.ps1` primary | P10 |

## 4. Numerical / scientific validation

- **Not “tests” in pytest alone:** benchmark comparisons require documented configs, seeds, and archived outputs under agreed paths (often gitignored). Define in P6-C/P8-A and record commands in `PHASE_6_10_TECHNICAL_SPECIFICATIONS.md` updates or experiment docs.
- Any claim of improved recovery policy performance must reference rerun artifacts, not historical anecdotes.

## 5. Commands quick reference (verify locally)

```bash
# Backend (from repo root)
pytest tests/unit/test_recovery_metrics.py -q
pytest tests/integration/test_power_water_recovery.py tests/integration/test_power_water_recovery_integration.py -q

# Frontend
cd frontend
npm test
npx tsc --noEmit
npm run build
```

## 6. Test authoring rules
- Use isolated temp DBs for persistence tests; never touch production databases.
- Do not add network-dependent tests without mocks or explicit opt-in markers.
- Keep tests deterministic: control seeds/time where applicable.
- Prefer focused tests per changed module; full suite runs are release-gate activities unless CI requires otherwise.
