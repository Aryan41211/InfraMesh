# Release Management — InfraMesh

**Status:** Plan  
**Purpose:** Define versioned release process, reproducibility steps, and  
release criteria for InfraMesh.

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

Current version: **1.0.0-dev** (pre-release)

---

## 2. Release Process

### 2.1 Pre-release Checklist

- [ ] All tests pass (254+ tests)
- [ ] Frontend build succeeds (`npm run build`)
- [ ] Backend API starts and health check passes
- [ ] Security tests pass
- [ ] SBOM is current (`governance/sbom.md`)
- [ ] Pack manifest is current (`pack_manifest.json`)
- [ ] Reproducible installation verified (`governance/reproducible_installation.md`)
- [ ] At least one result is reproducible from release artifacts
- [ ] No secrets or prohibited datasets committed

### 2.2 Release Steps

1. Create release branch or tag on `main`
2. Update version in `pack_manifest.json`
3. Generate SBOM (`governance/sbom.md`)
4. Run full test suite
5. Build frontend (`npm run build` in frontend/)
6. Tag the release: `git tag v1.0.0`
7. Push tag: `git push origin v1.0.0`
8. Create GitHub release with changelog
9. Announce release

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

### v1.0.0-dev (current)

- P0: Feasibility evidence, simulator compatibility, dataset governance
- P1: Canonical infrastructure model (IDs, provenance, units, assets, ports, topology, dependencies, DAG validation, serialization, synthetic fixtures)
- P2: Independent domain adapters (power, water, transport) with synthetic fixture support
- P3: Co-simulation coordinator (single time authority, event ordering, run manifest)
- P4: Dependency evaluator (cascade propagation, response functions, hysteresis) + scenario runner (isolated vs coupled)
- P5: Recovery policies (FIFO, shortest-duration, criticality-first, dependency-aware greedy)
- P6: Metrics (service curves, resilience integrals, T90, deficit, sensitivity analysis)
- P7: FastAPI backend API + React/TypeScript/Vite frontend with MapLibre
- P8: Research validation documents (related-work, statistical analysis, negative results, external review plan)
- P9: Hardening documents (security tests, SBOM, backup/restore, quotas, artifact review, reproducible installation)

---

## 5. Backward Compatibility

- API changes are versioned (`/api/v1/`)
- Data model schema versions are tracked (`schema_version` field)
- Content hashes detect schema changes (`model_hash` includes `schema_version`)
- Adapters degrade gracefully when solvers are not installed
