# Software Bill of Materials (SBOM) — InfraMesh

**Status:** Snapshot  
**Date:** 2026-11-12  
**Purpose:** Document all software dependencies, licenses, and versions for  
transparency, security scanning, and reproducibility.

---

## 1. Backend (Python)

| Package | Version | License | Purpose |
|---|---|---|---|
| Python | 3.12.10 | PSFL | Runtime |
| FastAPI | 0.119.1 | MIT | Web API framework |
| Starlette | 0.119.1 | BSD | ASGI toolkit (FastAPI dep) |
| Pydantic | 2.x | MIT | Data validation (FastAPI dep) |
| Uvicorn | 0.x | BSD | ASGI server |
| pytest | 8.3.5 | MIT | Testing |
| hypothesis | 6.x | MPL-2.0 | Property-based testing |
| pandapower | 3.5.6 | BSD-3 | Power network solver (optional) |
| WNTR | 1.5.0 | BSD-3 | Water network solver (optional) |
| NetworkX | 3.4.2 | BSD | Graph algorithms |
| GeoPandas | 1.2.0 | BSD | Geospatial (optional) |
| Shapely | 2.2.0 | BSD | Geometric operations (optional) |
| pyproj | 3.8.0 | MIT | CRS transformations (optional) |

---

## 2. Frontend (Node.js)

| Package | Version | License | Purpose |
|---|---|---|---|
| Node.js | 22.17.1 | MIT | Runtime |
| React | 18.2.0 | MIT | UI framework |
| TypeScript | 5.3.0 | MIT | Type checking |
| Vite | 5.0.0 | MIT | Build tool |
| maplibre-gl | 3.6.0 | BSD | Map rendering |
| Axios | 1.6.0 | MIT | HTTP client |
| lucide-react | 0.294.0 | MIT | Icons |
| react-router-dom | 6.20.0 | MIT | Routing |

---

## 3. License Summary

| License | Count | Packages |
|---|---|---|
| MIT | Multiple | FastAPI, React, Node.js, Vite, Axios, pyproj, etc. |
| BSD-3 | Multiple | Starlette, Pydantic, pandapower, WNTR, NetworkX, maplibre-gl |
| MPL-2.0 | 1 | hypothesis |
| PSFL | 1 | Python |

No GPL, AGPL, or other strong copyleft licenses in the dependency tree.

---

## 4. Known Vulnerabilities

Run `npm audit` and `pip audit` before release. Address all critical/high
vulnerabilities. Document any accepted risks with justification.

---

## 5. How to Generate SBOM

```bash
# Python dependencies
pip freeze > requirements.txt
pip list --format=json > pip-list.json

# Node.js dependencies
cd frontend
npm list --json > npm-list.json
```
