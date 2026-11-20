# Technology Decision Report — InfraMesh Frontend 2.0

**Date:** 2026-11-20  
**Repository:** https://github.com/Aryan41211/InfraMesh  
**Branch:** main  
**Phase:** Prompt 2 — Frontend Enhancement (Geospatial, Scenario, Simulation)

## 1. Current Technology Stack

The frontend currently uses:

| Technology | Version | Role |
|---|---|---|
| React | 18.2.0 | UI framework |
| TypeScript | 5.3.0 | Type-safe JavaScript |
| Vite | 5.0.0 | Build tool and dev server |
| React Router | 6.20.0 | Client-side routing |
| Tailwind CSS | 3.4.19 | Utility-first CSS framework |
| PostCSS | 8.5.33 | CSS processing |
| Autoprefixer | 10.6.2 | CSS vendor prefixing |
| TanStack Query | 5.107.1 | Server state management |
| React Hook Form | 7.92.0 | Form management |
| Zod | 4.6.7 | Schema validation |
| @hookform/resolvers | 7.0.6 | Zod resolver for React Hook Form |
| Lucide React | 0.294.0 | Icon library |
| MapLibre GL JS | 3.6.0 | Geospatial visualization |
| Apache ECharts | 6.1.0 | Engineering visualizations |
| Axios | 1.6.0 | HTTP client |
| Vitest | 2.1.8 | Unit testing |
| Playwright | 1.65.1 | E2E testing |

## 2. Technology Decision Matrix

### 2.1 Retain (already in use, working well)

| Technology | Classification | Rationale |
|---|---|---|
| React 18.2.0 | Retain | Core UI framework, stable, well-understood by team |
| TypeScript 5.3.0 | Retain | Type safety essential for scientific data |
| Tailwind CSS 3.4.19 | Retain | Rapid design system iteration, utility-first CSS |
| TanStack Query 5.107.1 | Retain | Single data-fetching architecture, caching, retry logic |
| Apache ECharts 6.1.0 | Retain | Engineering charts, time-series, bar charts |
| MapLibre GL JS | 3.6.0 | Retain | Required geographic foundation per project mandate |
| React Hook Form | 7.92.0 | Retain | Form validation integration with Zod |
| Zod | 4.6.7 | Retain | Schema validation for forms and API responses |
| @hookform/resolvers | 7.0.6 | Retain | Zod resolver for React Hook Form |
| Lucide React | 0.294.0 | Retain | Icon library |
| Axios | 1.6.0 | Retain | HTTP client |
| Vitest | 2.1.8 | Retain | Unit testing |
| Playwright | 1.65.1 | Retain | E2E browser testing |

### 2.2 Defer (not needed now)

| Technology | Classification | Rationale |
|---|---|---|
| deck.gl | Defer | Not justified for current data volumes. MapLibre point layers are sufficient for current asset counts. Re-evaluate if asset counts exceed ~10,000 points or network geometry rendering is required. |
| Accessibility testing library | Defer | Manual inspection + existing jsx-a11y ESLint plugin provides coverage. Add automated a11y testing only if compliance gaps are found. |

### 2.3 Not Adopted (no need)

| Technology | Classification | Rationale |
|---|---|---|
| Redux/Zustand | Not adopted | TanStack Query already handles server state; no complex client-only state needs |
| Next.js | Not adopted | Vite + React Router is sufficient for SPA; no SSR needs |
| Additional UI component library | Not adopted | Custom components give precise control over design language |
| D3.js | Not adopted | ECharts already covers charting needs; D3 would add unnecessary complexity |
| Three.js | Not adopted | No 3D visualization needs identified |

## 3. Backend API Compatibility

All frontend features must work within existing backend endpoints:

| Endpoint | Method | Frontend Use |
|---|---|---|
| `GET/POST /assets/` | GET/POST | List/create assets with domain filter |
| `GET /assets/domains/` | GET | List available domains |
| `GET/POST /scenarios/` | GET/POST | List/create scenarios |
| `GET/POST /scenarios/{id}/events` | POST | Add event to scenario |
| `POST /scenarios/{id}/run` | POST | Execute scenario |
| `POST /simulations/run` | POST | Run standalone simulation |
| `GET /simulations/` | GET | List simulation runs |
| `GET /simulations/{runId}` | GET | Get simulation detail |
| `POST /metrics/resilience`, `/metrics/deficit`, `/metrics/t90` | POST | Compute metrics |
| `GET /simulations/{runId}/conditions` | GET | Condition observability |

**Constraint:** No new backend endpoints will be created. All frontend features must work within this API surface.

## 4. Design System Tokens (from Phase 1)

| Category | Token | Value | Usage |
|---|---|---|---|
| Background | `#f8fafc` | slate-50 | Main application background |
| Surface | `#ffffff` | white | Cards, modals, tables |
| Elevated | `#f1f5f9` | slate-100 | Elevated surfaces |
| Nav BG | `#0f172a` | slate-900 | Sidebar background |
| Primary | `#1d4ed8` | blue-700 | Primary actions, links |
| Text Primary | `#0f172a` | slate-900 | Headings, body text |
| Text Secondary | `#475569` | slate-600 | Secondary text, labels |
| Border | `#cbd5e1` | slate-200 | Borders, dividers |

### Domain Colors

| Domain | Color | Usage |
|---|---|---|
| Power | `#d97706` | amber-600 |
| Water | `#0ea5e9` | sky-500 |
| Transport | `#0891b2` | cyan-600 |
| Facility | `#b45309` | amber-700 |

## 5. Implementation Roadmap

1. **Geospatial Intelligence Workspace (MapView)** — Enhance existing MapView with layer controls, legend, asset detail panel, clustering
2. **Scenario Builder** — Enhance existing ScenarioBuilder with visual event timeline, review before execution
3. **Simulation Control Center** — Enhance existing SimulationView with run configuration, run history, run details
4. **Tests** — Unit tests for each component, Playwright E2E tests
5. **Quality Gates** — TypeScript check, ESLint, production build

## 6. Key Constraints

- No new backend endpoints will be created
- All frontend features must work within existing API surface
- deck.gl is deferred — not needed for current data volumes
- Material UI / Material UI is not adopted — custom components keep design control
- All existing test infrastructure (Vitest, Playwright) is retained and extended
