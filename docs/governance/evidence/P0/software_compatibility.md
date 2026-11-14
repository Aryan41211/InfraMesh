# P0 Software Compatibility Matrix

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Test environment

| Item | Value |
|---|---|
| Operating system | Windows 11, build 10.0.26300-SP0 |
| Architecture | AMD64 (64-bit) |
| Python | CPython 3.12.10 |
| Pip | 25.0.1 (venv) |
| Virtual environment | `.venv_p0` (project-local, excluded from Git) |
| Installation method | `pip install -r evidence/P0/requirements-p0.txt` |

## 2. Compatibility matrix

| Concern | Candidate (per superplan) | Installed version | Install result | Import result | Notes |
|---|---|---|---|---|---|
| Backend | Python, FastAPI, Pydantic | Python 3.12.10; FastAPI 0.162.3; Pydantic 2.14.3 | OK | OK | httpx deprecation warning on TestClient (cosmetic) |
| Power | pandapower (+ SimBench) | pandapower 3.5.6 | OK | OK | numba optional (disabled warning only); steady-state/quasi-static |
| Water | EPANET 2.2 + WNTR | WNTR 1.5.0 | OK | OK | required `six` install (transitive gap); EPANET toolkit bundled |
| Road graph | OSM + NetworkX | NetworkX 3.7 | OK | OK | static graph/accessibility only |
| Spatial | GeoPandas, Shapely, pyproj | GeoPandas 1.2.0; Shapely 2.2.0; pyproj 3.8.0 | OK | OK | CRS/geometry validation required at boundaries |
| Spatial DB | PostgreSQL / PostGIS | PostgreSQL 18.3 & 13.23 running; psycopg2-binary 2.9.13 | Driver OK | OK | PostGIS extension NOT confirmed (auth required); BLOCKED → SQLite/file prototype (ADR-008) |
| Tests | pytest | pytest 9.2.0 | OK | OK | Added for P0 spike tests |
| UI | React/TS/Vite/MapLibre | Not installed (deferred) | — | — | Deferred per phase gate |

## 3. Version conflicts

None found among the MVP solver set. numpy 2.4.6, scipy 1.18.1, pandas 2.3.3 co-installed cleanly with pandapower 3.5.6 and WNTR 1.5.0. Python 3.12.10 is compatible with all candidates.

## 4. Installation risks

- WNTR required a manual `six==1.17.0` install (transitive dependency gap).
- PostGIS unverified due to database authentication; no native compilation failures observed on Windows.
- Pandapower numba optional; not required.

## 5. Exact package set

See `evidence/P0/requirements-p0.txt` (pinned) and `evidence/P0/reproducibility_lock.md` (full record with platform).

## 6. Status

VERIFIED for solver stack (pandapower, WNTR, NetworkX, FastAPI, GeoPandas/Shapely/pyproj); BLOCKED for PostGIS confirmation (fallback to SQLite/file prototype per ADR-008).
