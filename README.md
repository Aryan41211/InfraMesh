# InfraMesh — Simulation-First Infrastructure Testbed

**Purpose:** a research-oriented, simulation-first platform for studying cross-sector dependencies and cascading service disruptions across urban critical infrastructure.

**Status:** locally runnable research testbed. Engineering phases P0–P9 documented; Phase 10 release readiness assessed. **Not** a validated city model, live operational digital twin, or operational infrastructure dataset. No release, tag, or deployment is authorized or performed.

## Quick start (Windows)

```powershell
.\start.ps1
```

- Backend: http://127.0.0.1:8000 (health at `/health`, docs at `/docs`)
- Frontend: http://127.0.0.1:5173

Install dependencies with `pip install -r requirements.txt` and `npm ci` inside `frontend/` if not already present.

## Start here

1. Read [`docs/governance/AGENTS.md`](docs/governance/AGENTS.md) — binding OpenCode project instructions.
2. Read [`docs/governance/project_status.md`](docs/governance/project_status.md) — current truth and scope.
3. Read [`docs/governance/execution_status.md`](docs/governance/execution_status.md) — phase status and test evidence.
4. Read [`docs/governance/decisions.md`](docs/governance/decisions.md) — architecture decision records.
5. Follow [`docs/governance/GIT_WORKFLOW.md`](docs/governance/GIT_WORKFLOW.md) — the permanent, mandatory Git workflow (main only, one commit per coherent change, push to origin/main).

## What InfraMesh is — and is not

InfraMesh combines openly available geographic context with separately sourced benchmark or synthetic utility networks to study cross-sector service dependencies under controlled, reproducible scenarios.

It is **not**:
- A live operational digital twin (no SCADA/OT integration, no control actions)
- A calibrated city model (IEEE 30-bus and WNTR Net3 are uncalibrated feasibility fixtures)
- Real Pune infrastructure (OSM geography, benchmark networks, and synthetic assets are separate provenance layers)

## Known limitations (do not overclaim)

- No benchmark case selected and license-approved for MVP use
- No real Pune utility infrastructure dataset included
- No domain model calibrated to city measurements; no physical-accuracy claim validated
- PostGIS deferred; SQLite/file prototype adopted per ADR-008
- Critical `maplibre-gl` advisory GHSA-jrc7-96c5-q579 unresolved (breaking major upgrade)
- No clean-release artefact bundle with matching git SHA, config hash, and standalone provenance
- Full non-slow backend suite: 7 failed, 1022 passed (not a clean pass)
- `npm audit` reports 3 vulnerabilities (2 moderate, 1 critical)

See [`docs/governance/project_status.md`](docs/governance/project_status.md) for the complete list.

## Repository structure

```
src/inframesh/     — domain model, adapters (power/water/transport), simulation,
                     dependencies, scenarios, recovery, metrics, persistence, API
frontend/          — React/TypeScript/Vite frontend with MapLibre mapping
tests/             — backend unit, integration, and solver tests
docs/              — architecture, governance, operations, research, roadmap
docs/governance/   — AGENTS.md, GIT_WORKFLOW.md, decisions, project status
```

## License

This is a research testbed. See individual component licenses in `docs/`.