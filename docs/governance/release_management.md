# Release Management — InfraMesh

**Status:** Plan; current release decision is recorded in `governance/PHASE10_RELEASE_READINESS_2026_11_24.md`
**Purpose:** Define versioned release process, reproducibility steps, and release criteria for InfraMesh. No release, tag, branch or deployment is authorized by this plan alone.

---

## 1. Versioning Scheme

InfraMesh uses [Semantic Versioning](https://semver.org/) (SemVer):

```
MAJOR.MINOR.PATCH
```

| Component | When to Bump |
|---|---|
| MAJOR | Breaking changes to API, data model, or canonical contracts |
| MINOR | New features, adapters, metrics, or non-breaking additions |
| PATCH | Bug fixes, documentation, security patches |

Repository version label: **1.0.0-dev** (pre-release, not tagged or published). `frontend/package.json` and the API metadata report `1.0.0`; align these values only in an authorized release-preparation change.

---

## 2. Release Process

### 2.1 Pre-release Checklist

- [ ] All tests pass with exact commands and totals recorded in phase evidence; do not use a fixed headline count
- [ ] Frontend build succeeds (`npm run build`)
- [ ] Backend API starts and `/health` and `/ready` return 200
- [ ] Security tests pass and unresolved critical advisories are upgraded or explicitly accepted
- [ ] SBOM is current (`governance/sbom.md`)
- [ ] Pack manifest is current (`pack_manifest.json`)
- [ ] Reproducible installation verified (`governance/reproducible_installation.md`)
- [ ] At least one result is reproducible from a clean-release artefact bundle
- [ ] No secrets or prohibited datasets committed

### 2.2 Release Steps

1. Obtain explicit authorization for the release, branch/tag and publication actions
2. Confirm the release-readiness record has no `NOT READY` blocker
3. Update version in `pack_manifest.json`
4. Refresh SBOM (`governance/sbom.md`)
5. Run full test suite and record exact commands and totals
6. Build frontend (`npm run build` in frontend/)
7. Only after authorization, create the agreed tag on `main`
8. Only after authorization, push the tag and publish the GitHub release notes
9. Announce only the published release

As of 2026-11-24, steps 1–6 are assessment work only; steps 7–9 have not been authorized or performed.

### 2.3 Release Artifacts

| Artifact | Location |
|---|---|
| Source code | Git repository (tagged) |
| Frontend build | `frontend/dist/` |
| SBOM | `governance/sbom.md` |
| Pack manifest | `pack_manifest.json` |
| Installation guide | `governance/reproducible_installation.md` |
| Release notes | GitHub release notes |

---

## 3. Release Criteria (P10 Gate)

A release is approved only when:

- [ ] Independent reviewer can recreate at least one reported result from release artifacts and cited sources
- [ ] All tests pass
- [ ] Frontend builds successfully
- [ ] Backend starts and health check passes
- [ ] Frontend connects to backend
- [ ] Core end-to-end workflows work
- [ ] Local launch script (`.\start.ps1`) is tested
- [ ] `HEAD == origin/main`
- [ ] No uncommitted unintended changes
- [ ] No secrets or prohibited datasets committed
- [ ] All commits pushed to `origin/main`

---

## 4. Changelog

### v1.0.0-dev (current, unpublished)

- P0: Feasibility evidence, simulator compatibility, dataset governance
- P1: Canonical infrastructure model (IDs, provenance, units, assets, ports, topology, dependencies, DAG validation, serialization, synthetic fixtures)
- P2: Independent domain adapters (power, water, transport) with synthetic fixture support
- P3: Co-simulation coordinator (single time authority, event ordering, run manifest)
- P4: Dependency evaluator (cascade propagation, response functions, hysteresis) + scenario runner (isolated vs coupled)
- P5: Recovery policies (FIFO, shortest-duration, criticality-first, dependency-aware greedy)
- P6: Metrics (service curves, resilience integrals, T90, deficit, sensitivity analysis)
- P7: FastAPI backend API + React/TypeScript/Vite frontend with MapLibre
- P8: Research validation documents (related-work, statistical analysis, negative results, external review plan)
- P9: Provenance correctness fix, security-header/HSTS regression coverage, dependency advisory triage and frontend build baseline; classified complete with documented limitations
- P10: Local install/migration/startup evidence, readiness table and release gate assessment; no tag, release or deployment performed

---

## 5. Backward Compatibility

- API changes are versioned (`/api/v1/`)
- Data model schema versions are tracked (`schema_version` field)
- Content hashes detect schema changes (`model_hash` includes `schema_version`)
- Adapters degrade gracefully when solvers are not installed
