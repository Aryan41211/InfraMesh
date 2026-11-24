# Phase 10 release readiness assessment (2026-11-24)

Branch: `main`. This is the authoritative Phase 10 evidence record. It assesses the current local implementation against the Phase 10 acceptance criteria; it is not a release announcement.

## Honest classification

**Phase 10 engineering assessment: COMPLETE WITH DOCUMENTED LIMITATIONS.**
**Release decision: NOT READY FOR PUBLICATION OR DEPLOYMENT.**

The local run, install, migration and startup paths are evidenced. The system remains a simulation-first research testbed. Dependency security, external research validation and clean-release artefact evidence are unresolved, and no tag, GitHub release, branch or deployment was created.

## Readiness matrix

| Area | Classification | Evidence | Remaining condition |
|---|---|---|---|
| Local run path and launcher | **VERIFIED READY** | `start.ps1` binds loopback and waits on `/ready`; isolated uvicorn startup returned `/health` and `/ready` 200 in `docs/operations/PHASE10_STARTUP_SMOKE_2026_11_24.md`. | Windows/local host only; no other OS tested. |
| Fresh-environment installation | **READY WITH LIMITATIONS** | Clean Python venv installed `requirements.txt`, `pip check` exit 0, import smoke passed; temporary `npm ci` installed 546 packages. See `docs/operations/PHASE10_FRESH_INSTALL_2026_11_24.md`. | Other OS versions and clean full-suite execution in the venv were not checked. |
| Alembic migration from empty database | **VERIFIED READY** | Fresh SQLite DB migrated through `0001_initial`, `7879a0d18eb8`, `a377d48c8bb9`; existing ignored DB had `integrity ok` and head `a377d48c8bb9`. | SQLite only; PostgreSQL/PostGIS remain out of scope. |
| Health and readiness endpoints | **VERIFIED READY** | `/health` → `200 {"status":"healthy"}`, `/ready` → `200 {"status":"ready"}`, `/openapi.json` → 200 with 47,746 bytes. | `/ready` is schema/contract readiness, not physical validity or production SLO readiness. |
| Backend regression | **READY WITH LIMITATIONS** | Phase 5–9 records give exact scoped suite results. In the fresh venv, security + provenance suites were **25 passed, 1 warning in 8.63s**. The full non-slow suite was run to completion: **7 failed, 1022 passed, 1 deselected, 106 warnings in 17385.72s** before fixes. Regressions for API registry isolation, islanded PV-bus assessment and marker keyword timeouts were added and fixed; the IEEE 118 cascade case now passes in isolation. The three solver-heavy research modules are now marked `slow`; `--collect-only` for `-m "not slow"` reports **1022/1034 collected, 12 deselected**. | A clean full non-slow suite after the fixes, and a clean run from a release artefact bundle, remain outstanding. |
| Frontend regression | **VERIFIED READY** | `npx tsc --noEmit` exit 0; `npm test` → **85 passed in 11.26s**; Phase 9 `npx vite build` → **2219 modules, 13.51s**, exit 0. | React Router future-flag warnings, `act()` warnings, ECharts DOM warning and Rollup chunk-size warnings are recorded but non-failing. |
| Security and dependency advisories | **NOT READY** | `npm audit --omit=dev --audit-level=high` → 3 vulnerabilities (2 moderate, 1 critical), including GHSA-jrc7-96c5-q579. See `docs/security/PHASE9_SECURITY_REVIEW_2026_11_24.md`. | Critical MapLibre advisory requires a breaking major upgrade or an explicit accepted-risk decision. |
| Licensing and attribution | **READY WITH LIMITATIONS** | `docs/governance/sbom.md` records direct dependency versions and observed license metadata. Dataset provenance is separated in research records. | Complete transitive license audit and redistributable third-party notice bundle are not present. |
| Local scientific reproducibility | **READY WITH LIMITATIONS** | Phase 8 bounded and full baseline commands, outputs, hashes and provenance are in `docs/research/PHASE8_REPRODUCIBILITY_2026_11_24.md`. The historical `null` dirty flag and later fix are traced. | Historical artefacts are not a clean-release bundle; no independent rerun from release artefacts was performed. |
| External research validation | **NOT READY** | `docs/governance/PHASE8_COMPLETION_2026_11_24.md` lists unmet external validation, independent implementation comparison, Prompt 3 comparability rerun and peer-reviewed novelty/superiority evidence. | No evidence was added in Phases 9–10. |
| CI/release automation | **NOT READY** | `.github/workflows/ci.yml` is `workflow_dispatch` only; no push/PR gate, dependency audit, license scan or SBOM check. No remote run was triggered. | Remote green status and automated gates are unverified. |
| Release artefacts and publication | **NOT READY** | No tag, GitHub release, announcement, deployment or release artefact bundle exists. Process is documented in `docs/governance/release_management.md`. | Requires explicit authorization plus resolution of the blockers above. |
| Authentication, RBAC, SCADA/OT, containers, deployment | **NOT APPLICABLE** | The documented scope is local-only research use with no auth system or operational integration. | Requires a new phase gate before introduction. |

## Acceptance criteria mapping

| Phase 10 criterion | Status | Evidence |
|---|---|---|
| Verify `start.ps1`, documented alternatives, migrations, startup and health; consolidate docs | **Satisfied with limitations** | Installation guide aligned with `src/inframesh` and `/ready`; startup smoke and fresh-install records. |
| Preserve `start.ps1`; no publish/deploy without authorization | **Satisfied** | `start.ps1` untouched; no tag, release, branch or deployment performed. |
| Classify each area using the required labels with evidence | **Satisfied** | Readiness matrix above. |
| Documented local run path works or blockers listed | **Satisfied with limitations** | Isolated startup, fresh install and endpoint probes passed; blockers listed below. |
| Readiness table completed | **Satisfied** | Readiness matrix above. |
| Licensing/attribution and limitations explicit | **Satisfied with limitations** | Refreshed SBOM; complete transitive notice bundle still outstanding. |
| Fresh Windows install tested; other OS status noted | **Satisfied with limitations** | Clean venv and npm installation on Windows; other OS unverified. |
| Alembic path on empty DB and known baseline documented | **Satisfied** | Fresh DB log and existing DB check. |
| Health/readiness endpoints documented | **Satisfied** | Exact statuses and bodies recorded. |

## Exact evidence used

- `python -m pytest tests/unit/test_security.py tests/unit/test_experiment_provenance.py -q` in the fresh venv → **25 passed, 1 warning in 8.63s**.
- `python -m pytest tests/ -q -m "not slow"` → **7 failed, 1022 passed, 1 deselected, 106 warnings in 17385.72s** before the fixes listed below.
- `python -m pytest tests/ -q -m "not slow" --collect-only` after the fixes → **1022/1034 tests collected, 12 deselected**.
- `python -m pytest tests/test_api.py tests/test_persistence_restart.py -q` → **39 passed in 6.31s**; `python -m pytest tests/unit/test_power_flow_assessment.py -q` → **35 passed, 96 warnings in 24.28s**; `python -m pytest tests/unit/test_subprocess_isolation_marker.py -q` → **3 passed in 0.34s**.
- `python -m pytest tests/integration/test_generic_runner.py::test_ieee118_net3_cascade_similar_to_ieee30 -q` → **1 passed in 1134.43s (0:18:54)** after the power-flow fix.
- `npx tsc --noEmit` → exit 0; `npm test` → **12 test files, 85 tests passed in 11.26s**.
- `npx vite build` → **2219 modules transformed, built in 13.51s**, exit 0 (Phase 9 evidence).
- `npm audit --omit=dev --audit-level=high` in a fresh temporary install → exit 1, **3 vulnerabilities (2 moderate, 1 critical)**.
- `python -m pip install -r requirements.txt` in a fresh venv → exit 0; `python -m pip check` → exit 0, `No broken requirements found.`
- Fresh DB startup → `/health`, `/ready`, `/openapi.json` all 200; three Alembic upgrades applied.
- `git status --porcelain --untracked-files=no` was empty at the time of this assessment; only known untracked evidence artefacts remain unstaged.

## Release blockers

1. Unresolved critical `maplibre-gl` advisory GHSA-jrc7-96c5-q579 and moderate React Router advisories.
2. No external validation, independent implementation comparison, Prompt 3 comparability rerun or peer-reviewed novelty/superiority evidence.
3. No clean-release artefact bundle with matching git SHA, config hash and standalone provenance for the reported experiments.
4. Remote CI status is unverified; CI is manual-dispatch only and lacks dependency/license gates.
5. Complete transitive license audit and third-party notice bundle are not present.
6. No explicit accepted-risk decision or breaking dependency upgrade has been authorized.

## Corrections made during Phase 10

- Stale headline test totals were removed or marked historical in `docs/readme.md`, `docs/governance/project_status.md` and `docs/governance/release_management.md`.
- `docs/governance/reproducible_installation.md` was aligned with `requirements.txt`, `npm ci`, `PYTHONPATH=src`, `inframesh.api.main:app` and `/ready`.
- `docs/governance/sbom.md` was refreshed from current pinned/direct dependency evidence; unsupported blanket license and stale-version claims were removed.
- Release steps were made explicitly conditional on authorization.
- The full non-slow backend suite was executed and its failures were diagnosed without being recast as a clean pass. API restart tests now isolate the process-global adapter registry; islanded PV buses are treated as de-energized rather than malformed set-points; and the pytest harness now honors `timeout=` keyword arguments on `subprocess_isolated`. The reproducibility, OAT sensitivity and uncertainty modules are marked `slow`, matching their own descriptions and keeping them out of the default non-slow suite.

## Conclusion

Phase 10 evidence work is complete for a local research testbed. The project is **not** a validated city model, operational digital twin, published release or deployable production service. The next action, if release work is authorized, is to upgrade or formally accept the critical frontend dependency risk and then produce a clean-release artefact bundle with independently reproducible evidence.
