# Performance Audit — Frontend (Prompt 3, Section 12)

**Repository:** C:\projects\InfraMesh
**Branch:** `fix/responsive-map-issues` (1 commit ahead of `main`)
**Frontend dir:** C:\projects\InfraMesh/frontend
**Date:** Fri Nov 20 2026

## Summary

Measured production bundle via `npx vite build`. The app ships a **single monolithic JS chunk of 2.4 MB (749 kB gzip)** plus a **102 kB CSS file (15 kB gzip)**. Bundle size is the dominant concern; no route-based code splitting is configured. Runtime concerns are modest: one confirmed listener leak in MapView (already fixed on this branch), several memoization opportunities in large lists/tables, and a TanStack Query config that is reasonable but not per-query tuned.

---

## 1. Bundle Size (measured)

Command: `cd frontend && npx vite build`

| Asset | Size (minified) | Gzip | Map |
|---|---|---|---|
| `assets/index-DqaEeCUF.js` | **2,418.01 kB** (~2.4 MB) | 749.32 kB | 10.6 MB |
| `assets/index-Cn758KgK.css` | **101.95 kB** | 15.29 kB | — |
| `index.html` | 0.59 kB | 0.37 kB | — |

**Finding:** A single JS chunk of 2.4 MB far exceeds Vite's 500 kB `chunkSizeWarningLimit`. Rollup emitted the "Some chunks are larger than 500 kB" warning recommending dynamic `import()` code-splitting or `manualChunks`.

**Root cause:** All routes + all chart/map libs (echarts, maplibre-gl, zod 4.x) are bundled into one entry. `vite.config.ts` has no `build.rollupOptions.output.manualChunks` and no route-level lazy loading in `App.tsx`.

**Recommendation:** Split vendor libs (`echarts`, `maplibre-gl`, `zod`, `react-router-dom`, `@tanstack/react-query`) into a shared vendor chunk via `manualChunks`, and lazy-load heavy route components (MapView, MetricsView, SimulationView, AssetList) with `React.lazy`. This reduces the initial parse/compile payload without adding new packages.

---

## 2. Initial Rendering — Large Synchronous Work Blocking Paint

No obvious large synchronous computation blocks first paint at the app root. `App.tsx` renders `Layout` → `Outlet`, and route components fetch data via TanStack Query. However:

- `frontend/src/components/Dashboard.tsx:53-60` runs three `.filter()` passes over `assets`/`simulations` on every render. Cheap for small lists, but not memoized.
- `frontend/src/components/Layout.tsx` closes the sidebar on every route change (cheap DOM state, not paint-blocking).

**No immediate fix required** — initial render is dominated by bundle parse, not component work.

---

## 3. Route Transitions — Unnecessary Re-renders

Routes share the `Layout` shell. On route change, `Layout` re-renders and remounts the `Outlet` content; there is no route-level memoization. `Navbar.tsx` (lines 52-69) recomputes `checkIsActive` per nav item on every render, using `window.location.pathname` as a fallback instead of the router's `isActive` — this can cause extra re-renders not tied to navigation state.

**Recommendation:** Wrap heavy route components in `React.memo` and rely on `react-router`'s `useLocation`/`useParams` rather than `window.location.pathname`. No new packages needed.

---

## 4. Duplicate API Calls — Redundant Fetches

Checked `frontend/src/services/query.ts` and all components:

- `useAssets()` is called independently by `AssetList`, `Dashboard`, and `MapView`. TanStack Query deduplicates by key (`['assets', undefined]`), so concurrent mounts share one in-flight request. **Not a duplicate-fetch problem** thanks to the query cache.
- `useSimulations()` called by `Dashboard`, `SimulationView`, `ConditionObservability`, `MetricsView` — same dedup benefit.
- `MapView.tsx:35` fetches assets via raw `listAssets()` in a `useEffect` **instead of `useAssets()`**, bypassing the cache entirely. This is a redundant fetch of data already available through the query client. **Should use `useAssets()`.**
- `Dashboard.tsx` dispatches `window.dispatchEvent(new Event('tanstack-query-refetch'))` (lines 79, 118) — a non-idiomatic, global-event-driven refetch that can trigger refetches on unrelated mounts.

**Recommendation:** Route `MapView` asset fetching through `useAssets()`; remove the window-event refetch hack in `Dashboard`.

---

## 5. Query Cache Behavior — TanStack Query Config

`frontend/src/main.tsx:7-15` and `frontend/src/services/query.ts:274-284` (createQueryClient):

```js
queries: {
  retry: 1,
  refetchOnWindowFocus: false,
  staleTime: 5 * 60 * 1000,
},
```

Assessment:
- `staleTime: 5 min` — appropriate for mostly-static reference data (assets, domains, scenarios).
- `retry: 1` — reasonable (one retry, no infinite retry storms).
- `refetchOnWindowFocus: false` — good, avoids refetch storms.
- No `cacheTime`/`gcTime` set (defaults to 5 min) — fine.
- **Missing:** per-query `staleTime` overrides. `useDomains()` sets its own `staleTime: 10 min` (good), but `useAssets`, `useSimulations`, `useConditions` all use the 5-min default. `useConditions` (simulation-specific results that never change for a finished run) could use a much longer or `Infinity` staleTime.

**Recommendation:** Keep defaults; consider `staleTime: Infinity` for `useConditions` and `useSimulationDetail` since finished-run results are immutable. No new packages.

---

## 6. Large Data Tables — Virtualization Needed?

Components: `AssetList.tsx`, `ConditionObservability.tsx`, `SimulationView.tsx`.

- `AssetList.tsx:222-236` renders `<tr>` per asset directly. No virtualization. Fine for tens–low hundreds of assets; becomes a concern at ~1000+ rows (each row renders `DomainBadge` + `StatusBadge` components).
- `ConditionObservability.tsx:445-495` renders one row per condition with per-row variant/icon computation. Conditions for a run can number in the hundreds/thousands; sorting (`sorted`) and filtering happen on every render without memoization (lines 153-171). **Virtualization is worth considering here.**
- `SimulationView.tsx:175-215` — small runs table; no virtualization needed.

There is a generic `DataTable` UI component (`ui/DataTable.tsx`) but none of the tables use it. It also has a bug: `key={item as any}` (line 41) and references `emptyIcon` as JSX.IntrinsicElements (tsc error at line 34).

**Recommendation:** Add windowed/virtualized rows only if row counts exceed ~500; otherwise the current table approach is acceptable. Memoize `filtered`/`sorted` in `ConditionObservability` with `useMemo`.

---

## 7. ECharts Rendering — Performance Concerns

Components: `MetricsView.tsx`, `SimulationView.tsx`.

- `MetricsView.tsx:167-214` builds `serviceTrajectoryOption` via `useMemo` (good). `resilienceChartOption`/`deficitChartOption` (lines 216-217) use `useMemo` but call `buildResilienceChartOption`/`buildDeficitChartOption` — these rebuild full option objects on every `computedMetrics` change (small data, acceptable).
- ECharts option objects are recreated inline in `runMetricsOption(runDetail)` in `SimulationView.tsx:305-351` on every render of the run-detail card. Not memoized, but the chart data is tiny (2 bars).
- `echarts-for-react` wraps echarts; full libs for line/bar/tooltip/title/legend are imported explicitly (good tree-shaping at import level, though all land in one bundle).

**Concern:** ECharts instances are not explicitly disposed on unmount; `echarts-for-react` handles disposal internally, but rapid route switching between MetricsView/SimulationView could briefly hold multiple canvas instances. No evidence of a leak in tests.

**Recommendation:** Monitor; no code change required unless chart re-renders become janky. Consider `useMemo` for `runMetricsOption`.

---

## 8. MapLibre Rendering — MapView Concerns

`frontend/src/components/MapView.tsx`:

- **CONFIRMED BUG (fixed on this branch):** Each time the render-assets effect re-ran (assets/selectedDomain change), `map.on('click', 'assets-layer', ...)` was added without `map.off`, stacking click listeners and leaking. Fixed by extracting a memoized `handleAssetClick` and calling `map.off(...)` both before re-adding and in the effect cleanup.
- Map initialization (`initMap`, lines 57-115) is memoized with `useCallback([])` and the map instance is removed on cleanup — good.
- `map.flyTo` on asset click (line 195-198) is a synchronous animation trigger; acceptable.
- GeoJSON source/layer are removed and re-added on every assets/selectedDomain change (lines 127-132, 156-183). For small asset counts this is fine; for large datasets, use `source.setData()` instead of remove/re-add to avoid style recalcs.
- `mappableCount`/`nonMappableCount` (lines 204-212) recompute the filter on every render — not memoized (minor).

**Fix already applied** on this branch (commit e9ae311). Verified: MapView tests pass (6/6), no new tsc errors.

---

## 9. Unnecessary Component Re-renders

- **Inline object/array props:** `Dashboard.tsx:62-66` builds `domainStats` array inline every render; `DomainServiceCard` receives a fresh array each time. `ScenarioBuilder.tsx:36-46` passes `defaultValues` objects to `useForm` on every render (react-hook-form ignores re-created defaults after init, so harmless).
- **`useMemo` missing:** `AssetList.filteredAssets` is memoized (line 55, good). `ConditionObservability.filtered`/`sorted` (lines 153-171) are NOT memoized — recomputed on every keystroke/filter change. `MapView.mappableCount` (line 204) not memoized.
- **Inline function props:** `PageHeader.onRefresh` handlers in `Dashboard` (lines 77-80, 116-119) create new inline arrow functions each render and dispatch a global event — minor.
- `MapView` domain-filter legend items (lines 432-443) create inline `onClick` closures per item — acceptable for 5 items.

**Recommendation:** Memoize `ConditionObservability.filtered`/`sorted` with `useMemo` keyed on `conditions`, `search`, `filterLevel`, `filterLifecycle`. Keep everything else as-is.

---

## 10. Memory Usage — Obvious Leaks

- **CONFIRMED:** MapView click-listener stack (fixed on this branch). See Section 8.
- `MapView` uses a manual `useEffect` + `cancelled` flag for `listAssets()` (lines 30-54) rather than `useAssets()` — no abort controller, but axios request cleanup via `cancelled` flag is adequate.
- No `setState` after unmount patterns detected; no global event listeners left attached (except the `window.dispatchEvent` in Dashboard which only dispatches, never listens).
- ECharts/maplibre WebGL contexts are disposed via their internal cleanup on unmount.

**No remaining leaks** after the MapView fix.

---

## Fixes Made

One isolated, single-file fix applied to `frontend/src/components/MapView.tsx`:

- Extracted a memoized `handleAssetClick` callback and added `map.off('click', 'assets-layer', handleAssetClick)` before re-adding the layer and in the effect cleanup, eliminating the stacked click-listener leak on every assets/selectedDomain change.

This branch (`fix/responsive-map-issues`) already contains that fix plus map color/resize work (1 commit ahead of `main`). Working tree matches HEAD; no uncommitted changes from this audit. `tsc --noEmit` shows only pre-existing errors (unused imports, `FilterBar`/`DataTable`/`ScenarioBuilder` type issues) — none introduced by the fix. `vitest run`: 60 passed, 2 failed (pre-existing, unrelated to MapView); MapView tests pass 6/6.

---

## Recommendations (priority order)

1. **Bundle splitting** — configure `manualChunks` in `vite.config.ts` to extract vendor libs (echarts, maplibre-gl, zod, react-router, tanstack-query) into a shared chunk; lazy-load heavy routes. Largest single win (2.4 MB → smaller initial chunk).
2. **MapView** — use `useAssets()` instead of raw `listAssets()` to avoid bypassing the query cache (redundant fetch).
3. **ConditionObservability** — memoize `filtered`/`sorted` with `useMemo`; consider row virtualization if condition counts exceed ~500.
4. **TanStack Query** — set `staleTime: Infinity` for immutable finished-run queries (`useConditions`, `useSimulationDetail`).
5. **Dashboard** — remove the `window.dispatchEvent('tanstack-query-refetch')` hack.
6. **`DataTable`/`FilterBar`** — fix pre-existing type errors (`key={item as any}`, `emptyIcon` as intrinsic, undefined `filteredCount`/`totalCount`/`itemLabel`, missing `Clear` export) if these components are reactivated; currently unused by page components.

**No new state libraries or optimization packages introduced.**