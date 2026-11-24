# Software Bill of Materials (SBOM) — InfraMesh

**Status:** Evidence snapshot for the current `main` checkout  
**Date:** 2026-11-24  
**Purpose:** Record declared direct dependencies, installed versions and observed license metadata for transparency and release triage. `requirements.txt` and `frontend/package-lock.json` remain the authoritative dependency pins; this document is not a complete transitive dependency inventory.

Sources: `requirements.txt`, `frontend/package.json`, `frontend/package-lock.json`, installed package metadata from Python 3.12.10 and Node v22.17.1, `npm audit`, and `python -m pip_audit`.

---

## 1. Backend runtime and test packages

Versions below match the current pins in `requirements.txt` and the installed environment where checked. License text is taken from installed package metadata; where the metadata had no `License-Expression` but declared an OSI classifier, the classifier is shown in parentheses.

| Package | Declared pin / installed | License metadata | Purpose |
|---|---|---|---|
| Python | 3.12.10 | PSF | Runtime |
| FastAPI | 0.119.1 | MIT (classifier) | Web API framework |
| Starlette | 0.48.0 | BSD-3-Clause | ASGI toolkit |
| Pydantic | 2.13.2 | MIT | Data validation |
| Uvicorn | 0.39.0 | BSD-3-Clause | ASGI server |
| python-multipart | 0.0.20 | Apache-2.0 | Multipart parsing dependency |
| SQLAlchemy | 2.0.36 | MIT | ORM |
| Alembic | 1.18.4 | MIT | Schema migrations |
| pandapower | 3.5.6 | BSD (classifier) | Power solver, optional at runtime |
| WNTR | 1.5.0 | Revised BSD | Water solver, optional at runtime |
| NetworkX | 3.7 | BSD-3-Clause | Graph algorithms |
| NumPy | 2.4.6 | BSD-3-Clause / 0BSD / MIT / Zlib / CC0-1.0 | Numerical computing |
| pandas | 2.3.3 | BSD 3-Clause | Tabular data |
| SciPy | 1.17.1 | BSD (classifier) | Scientific computing |
| six | 1.17.0 | MIT | WNTR I/O dependency |
| pytest | 8.3.5 | MIT | Test runner |
| pytest-asyncio | 0.26.0 | Apache-2.0 | Async test support |
| pytest-timeout | 2.4.0 | MIT | Test timeout support |
| httpx | 0.28.1 | BSD-3-Clause | HTTP client and Starlette TestClient dependency |
| hypothesis | 6.155.7 | MPL-2.0 | Property-based testing |

GeoPandas, Shapely and pyproj appeared in the older SBOM but are not declared in the current `requirements.txt`; they are therefore not listed as current direct dependencies.

---

## 2. Frontend direct dependencies

Versions were read from installed `node_modules` metadata after `npm ci`/equivalent installation; `package-lock.json` is authoritative for the full transitive tree.

| Package | Declared range / installed | License | Purpose |
|---|---|---|---|
| Node.js | 22.17.1 | MIT | Runtime |
| TypeScript | ^5.3.0 / 5.9.3 | Apache-2.0 | Type checking |
| Vite | ^5.0.0 / 5.4.21 | MIT | Build tool |
| React | ^18.2.0 / 18.3.1 | MIT | UI framework |
| React DOM | ^18.2.0 / 18.3.1 | MIT | DOM renderer |
| React Router DOM | ^6.20.0 / 6.30.6 | MIT | Routing |
| Axios | ^1.6.0 / 1.21.1 | MIT | HTTP client |
| ECharts | ^6.1.0 / 6.1.0 | Apache-2.0 | Charts |
| echarts-for-react | ^3.0.6 / 3.0.6 | MIT | React chart wrapper |
| MapLibre GL | ^3.6.0 / 3.6.2 | BSD-3-Clause | Map rendering |
| lucide-react | ^0.294.0 / 0.294.0 | ISC | Icons |
| @hookform/resolvers | ^7.0.6 / 7.0.6 | MIT | Form validation adapter |
| @tanstack/react-query | ^5.107.1 / 5.107.1 | MIT | Server-state management |
| react-hook-form | ^7.92.0 / 7.92.0 | MIT | Forms |
| Zod | ^4.6.7 / 4.6.7 | MIT | Schema validation |

### Development and test packages

| Package | Declared range / installed | License |
|---|---|---|
| @playwright/test | ^1.65.1 / 1.65.1 | Apache-2.0 |
| Playwright | ^1.65.1 / 1.65.1 | Apache-2.0 |
| @testing-library/dom | ^10.4.2 / 10.4.2 | MIT |
| @testing-library/jest-dom | ^7.0.1 / 7.0.1 | MIT |
| @testing-library/react | ^16.3.3 / 16.3.3 | MIT |
| @testing-library/user-event | ^14.6.10 / 14.6.10 | MIT |
| @types/react | ^18.2.0 / 18.3.31 | MIT |
| @types/react-dom | ^18.2.0 / 18.3.7 | MIT |
| @typescript-eslint/eslint-plugin | ^8.72.2 / 8.72.2 | MIT |
| @typescript-eslint/parser | ^8.72.2 / 8.72.2 | MIT |
| typescript-eslint | ^8.72.2 / 8.72.2 | MIT |
| @vitejs/plugin-react | ^4.2.0 / 4.7.0 | MIT |
| autoprefixer | ^10.6.2 / 10.6.2 | MIT |
| ESLint | ^9.39.5 / 9.39.5 | MIT |
| eslint-plugin-jsx-a11y | ^6.10.2 / 6.10.2 | MIT |
| eslint-plugin-react | ^7.37.5 / 7.37.5 | MIT |
| eslint-plugin-react-hooks | ^7.1.1 / 7.1.1 | MIT |
| jsdom | ^29.1.1 / 29.1.1 | MIT |
| PostCSS | ^8.5.33 / 8.5.33 | MIT |
| Tailwind CSS | ^3.4.19 / 3.4.19 | MIT |
| Vitest | ^2.1.8 / 2.1.8 | MIT |

---

## 3. License summary and limitations

- Direct dependencies in the tables above declare MIT, BSD variants, Apache-2.0, ISC, MPL-2.0 and permissive scientific licenses.
- No GPL or AGPL declaration was observed in the checked direct dependencies. A complete transitive license audit has **not** been performed, so this is not a guarantee about the whole dependency tree.
- Package licenses do not cover bundled data. Dataset provenance and license decisions remain separate and are documented in the research/provenance records.
- Source distributions, package `LICENSE` files and third-party notices have not been assembled into a redistributable notice bundle.

---

## 4. Observed vulnerability evidence

- `npm audit --omit=dev --audit-level=high`: exit 1, **3 vulnerabilities (2 moderate, 1 critical)**. Critical: `maplibre-gl <=6.4.0` GHSA-jrc7-96c5-q579; moderate: React Router GHSA-wrjc-x8rr-h8h6 and GHSA-337j-9hxr-rhxg. Fixes require breaking major upgrades and were not applied in Phase 9.
- `python -m pip_audit -r requirements.txt --format json`: exit 1, **13 known vulnerabilities in 3 packages** (Starlette, python-multipart, pytest). The tool did not supply severity labels in the parsed summary; no severity was invented.
- `python -m pip check`: exit 1 in the global interpreter due unrelated installed tools. This is not evidence that the pinned InfraMesh requirements conflict with each other; a scoped fresh-install check is required.

See `docs/security/PHASE9_SECURITY_REVIEW_2026_11_24.md` for finding IDs, evidence, reachability mitigations and release consequences.

---

## 5. Regenerating the inventory

```bash
# Python: pinned direct dependencies and installed environment
python -m pip freeze
python -m pip list --format=json

# Frontend: install from the lock file, then list the full resolved tree
cd frontend
npm ci
npm list --json --all
```

Do not overwrite `requirements.txt` with an unrelated global `pip freeze`; use a clean environment that contains only this project's dependencies.
