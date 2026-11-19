# Technology Decision Report — InfraMesh 2.0 Frontend Upgrade

**Date:** 2026-11-20  
**Repository:** https://github.com/Aryan41211/InfraMesh  
**Branch:** main

## 1. Current Technology Stack

The frontend currently uses:

| Technology | Version | Role |
|---|---|---|
| React | 18.2.0 | UI framework |
| TypeScript | 5.3.0 | Type safety |
| Tailwind CSS | 3.4.19 | Styling / design system |
| TanStack Query | 5.107.1 | Server state management |
| Apache ECharts | 6.1.0 | Engineering visualizations |
| MapLibre GL JS | 3.6.0 | Geographic mapping |
| React Hook Form | 7.92.0 | Form management |
| Zod | 4.6.7 | Schema validation |
| Playwright | 1.65.1 | E2E browser testing |
| Vitest | 2.1.8 | Unit testing |
| ESLint | 9.39.5 | Linting |

**Backend:** FastAPI with pandas/pandapower/WNTR, SQLite/SQLAlchemy persistence

---

## 2. Technology Decision Matrix

### 2.1 Retain (already in use, working well)

| Technology | Classification | Rationale |
|---|---|---|
| React 18.2.0 | Retain | Core UI framework, stable, well-understood by team |
| TypeScript 5.3.0 | Retain | Type safety essential for scientific data |
| Tailwind CSS 3.4.19 | Retain | Rapid design system iteration, utility-first |
| TanStack Query 5.107.1 | Retain | Single data-fetching architecture, caching, retry logic |
| Apache ECharts 6.1.0 | Retain | Engineering charts, time-series, bar charts |
| MapLibre GL JS | 3.6.0 | Retain | Required geographic foundation per project mandate |
| React Hook Form | 7.92.0 | Retain | Form validation integration with Zod |
| Zod | 4.6.7 | Retain | Schema validation for forms and API responses |
| Playwright | 1.65.1 | Retain | Real-browser E2E testing |
| Vitest | 2.1.8 | Retain | Unit testing framework |

### 2.2 Defer (not needed now)

| Technology | Classification | Rationale |
|---|---|---|
| deck.gl | Defer | Not justified for current data volumes. MapLibre point layers are sufficient. Re-evaluate if asset counts exceed ~10,000 points or network geometry rendering is required. |
| Accessibility testing library | Defer | Manual inspection + existing jsx-a11y ESLint plugin provides coverage. Add automated a11y testing only if compliance gaps are found. |

### 2.3 Not Adopted (no need)

| Technology | Classification | Rationale |
|---|---|---|
| Redux/Zustand | Not adopted | TanStack Query already handles server state; no complex client-only state needs |
| Next.js | Not adopted | Vite + React Router is sufficient for SPA; no SSR needs |
| Additional UI component library | Not adopted | Custom components give precise control over design language |

---

## 3. Backend API Compatibility

All frontend features must work within existing backend endpoints:

| Endpoint | Method | Frontend Use |
|---|---|---|
| `/assets/` | GET | List assets with optional domain filter |
| `/assets/{id}` | GET | Get single asset |
| `/assets/` | POST | Create new asset |
| `/assets/domains/` | GET | List available domains |
| `/scenarios/` | GET | List scenarios |
| `/scenarios/` | POST | Create scenario |
| `/scenarios/{id}/events` | POST | Add event to scenario |
| `/scenarios/{id}/run` | POST | Execute scenario |
| `/simulations/run` | POST | Run standalone simulation |
| `/simulations/` | GET | List simulation runs |
| `/simulations/{runId}` | GET | Get simulation detail |
| `/metrics/resilience` | POST | Compute resilience metric |
| `/metrics/deficit` | POST | Compute deficit metric |
| `/metrics/t90` | POST | Compute T90 recovery time |
| `/simulations/{runId}/conditions` | GET | Condition observability |

**Constraint:** No new backend endpoints will be created. All frontend features must work within this API surface.

---

## 4. Design System Tokens

| Category | Token | Value | Usage |
|---|---|---|---|
| Background | `--color-bg-body` | #f8fafc | Page background |
| Surface | `--color-bg-surface` | #ffffff | Cards, modals |
| Nav BG | `--color-nav-bg` | #0f172a | Sidebar |
| Primary | `--color-primary` | #1d4ed8 | Primary actions, links |
| Text Primary | `--color-text-primary` | #0f172a | Headings, body text |
| Text Secondary | `--color-text-secondary` | #475569 | Secondary text |
| Border | `--color-border` | #cbd5e1 | Dividers, inputs |

---

## 5. Implementation Roadmap

1. **Design System** — Refine tokens, create shared components
2. **Application Shell** — Redesign Layout, Navbar, breadcrumbs
3. **Dashboard** — Command center with KPIs, activity, quick actions
4. **Asset Intelligence** — Data table, filters, detail panel
5. **Geospatial Workspace** — MapLibre with layers, filters, detail panel
6. **Scenario Builder** — Form workflow, event timeline, validation
7. **Simulation Control** — Run configuration, history, detail
8. **Metrics & Resilience** — ECharts visualizations, analytical views
9. **Condition Observability** — Verification lifecycle, evidence display
10. **Accessibility & QA** — WCAG 2.2 AA, Playwright, screenshots