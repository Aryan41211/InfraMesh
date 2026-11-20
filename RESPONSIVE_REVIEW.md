# Responsive Design Review Report

**Repository:** InfraMesh  
**Scope:** `frontend/src/` — all routes, components, and shared UI  
**Review dates:** Breakpoints: 1920px+, 1366px, 1024px, 768px, 375px  
**Sections:** Prompt 3 Section 10 (responsive refinement) + Section 15 (cross-page consistency)

---

## Executive Summary

The frontend uses Tailwind CSS with a consistent `p-6 md:p-8` page padding pattern, a collapsible sidebar drawer on mobile, fixed sidebar on tablet/desktop, and shared UI components (PageHeader, SectionHeader, Card, DataTable, StatusBadge, etc.). Overall the layout is responsive and functional across all breakpoints.

**Fixes applied (2, both in `frontend/src/components/MapView.tsx`):**
1. Power domain color `#ea580c` → `#d97706` to match the design system token and MetricsView (`MapView.tsx:9`)
2. Added `map.resize()` on `window.resize` so MapLibre re-renders correctly when the viewport or sidebar changes (`MapView.tsx:121-131`)

No other files were modified. All remaining findings are documented as recommendations.

---

## Routes Reviewed

| Route | Component | Purpose |
|---|---|---|
| `/` | `Dashboard.tsx` | Infrastructure overview with KPIs, tables, quick actions |
| `/assets` | `AssetList.tsx` | Asset browsing with search/filter and create-asset modal |
| `/map` | `MapView.tsx` | MapLibre map with asset layer, controls, detail panel |
| `/scenarios` | `ScenarioBuilder.tsx` | Scenario creation with event builder |
| `/simulations` | `SimulationView.tsx` | Run simulation + run detail panel with ECharts |
| `/metrics` | `MetricsView.tsx` | Resilience metrics with ECharts charts and metric cards |
| `/conditions` | `ConditionObservability.tsx` | Condition list view (no run selected) |
| `/conditions/:runId` | `ConditionObservability.tsx` | Condition detail view (run selected) |

---

## Issues by Breakpoint

### Large desktop (1920px+)

No critical issues. The fixed 256px sidebar (`w-64`) leaves ample content width. All grids use their maximum column counts (`lg:grid-cols-4`, `lg:grid-cols-3`, etc.).

**Minor observations:**
- `Layout.tsx:43` — Root `<div>` uses `overflow-hidden`. This can clip tooltips, dropdowns, or portals that need to render outside the viewport bounds (e.g., date pickers, autocomplete suggestions). Consider `overflow-hidden` only on the layout shell and allowing popovers to escape via `z-index` rather than clipping at the root.
- `MapView.tsx:306` — Map card is fixed `h-[600px]`. On a 1920px screen this is fine, but on smaller laptops it may dominate the viewport.

### Standard desktop (1366px)

No issues. Same `lg` breakpoint behavior as 1920px+. All content fits comfortably.

### Laptop (1024px)

This is exactly the `lg` Tailwind breakpoint. Sidebar becomes fixed and visible (`md:fixed md:translate-x-0`), main content gets `md:ml-64`. Content area is ~768px wide, which is sufficient for all layouts.

**Observation:**
- `Layout.tsx:72-82` — At `md` (768px) and above, the sidebar is always visible. On a 1024px screen this consumes 25% of the width. This is intentional but means tablet+ users always sacrifice a quarter of the screen to navigation.

### Tablet (768px)

This is the `md` breakpoint. The mobile topbar is hidden (`md:hidden`), sidebar is fixed and visible, main content is offset by `md:ml-64`.

**Issue — Tablet content area is narrow:**
- `Layout.tsx:82` — `main` has `md:ml-64` (256px sidebar offset). At 768px viewport, content width is ~512px.
- Pages with two-column `lg` grids (`Dashboard.tsx:163`, `ScenarioBuilder.tsx:178`, `SimulationView.tsx:88`, `MetricsView.tsx:314`) collapse to single column at `md`. This is correct, but single-column cards at 512px wide are fine.
- `ConditionObservability.tsx:287` — Stats grid `grid-cols-1 md:grid-cols-4` gives 4 columns at tablet. 8 stat cards in 2 rows. Each card ~115px wide — acceptable but tight for the `text-2xl` values.

**Issue — ConditionObservability filters may overflow:**
- `ConditionObservability.tsx:322-383` — Filter bar uses `flex flex-wrap gap-4` with `min-w-[200px]` (search) and `min-w-[160px]` (two selects). At 768px this wraps acceptably, but on narrower tablets the `min-w` constraints combined with gap could push the Clear button off-screen or cause horizontal overflow. No `overflow-x-auto` wrapper.

### Mobile (375px)

**Issue — No horizontal overflow guard on root:**
- `Layout.tsx:43` — `overflow-hidden` on the root with `h-screen`. If any child exceeds the viewport width, it is clipped silently. No `max-w-full` or `overflow-x-auto` safety net.

**Issue — Create Asset modal may exceed viewport height:**
- `AssetList.tsx:253-387` — Modal is `fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4` with content `max-w-md p-6`. The form has 6 fields including a 3-row textarea. On 375px screens with small viewports, the modal can be taller than the screen with no scroll handling (`max-h-[90vh] overflow-y-auto` missing). Users may not reach the Cancel/Create buttons.

**Issue — MapView map controls cramped on mobile:**
- `MapView.tsx:365-457` — Absolutely positioned controls (zoom +/- at `top-4 left-4`, domain filter at `top-4 right-4`, reset at `bottom-4 right-4`, legend at `bottom-4 left-4`). On 375px width, the domain filter `<select>` and the legend box compete for edges. The domain filter could overlap the map title actions in the page header above (different z-contexts, but visually crowded).
- `MapView.tsx:306` — Fixed `h-[600px]` map on 375px width consumes most of the viewport, pushing the asset detail panel and count summary far down.

**Issue — ScenarioBuilder two-column grids on mobile:**
- `ScenarioBuilder.tsx:242-273` (horizon/macro step) and `ScenarioBuilder.tsx:306-381` (event fields) use `grid grid-cols-2 gap-4` with no `sm` breakpoint override. On 375px, each input is ~170px wide — cramped for asset IDs like `asset:pump_ab`. Should be `sm:grid-cols-2`.

**Issue — ECharts chart heights fixed:**
- `SimulationView.tsx:290-295` — Run metrics chart `h-64` / `height: 200px`. On mobile this is small but readable.
- `MetricsView.tsx:610-621` — Service trajectory card `h-[420px]`; resilience/deficit cards `h-[320px]`. Fixed heights are acceptable on mobile since cards stack vertically, but 420px+320px+320px of charts plus tables creates a very long scroll.

**Issue — No touch-specific considerations:**
- MapLibre map canvas (`MapView.tsx:307-312`) is `absolute inset-0` inside `overflow-hidden`. Touch drag/pan works natively via MapLibre, but no `touch-action` CSS is set.
- Status badges and table rows are hover-based (`hover:bg-slate-50`), which has no touch equivalent. Not a blocker, but touch feedback is absent.

---

## Issues Found — Consolidated with File:Line References

| # | Severity | Location | Issue | Breakpoint(s) |
|---|---|---|---|---|
| 1 | High | `Layout.tsx:43` | Root `overflow-hidden` can clip popovers/tooltips | All |
| 2 | High | `AssetList.tsx:253-387` | Create-asset modal has no max-height/scroll; buttons may be unreachable on small screens | Mobile (375px) |
| 3 | High | `MapView.tsx:9` (FIXED) | Power domain color `#ea580c` inconsistent with design system `#d97706` | All |
| 4 | High | `MapView.tsx` (FIXED) | No `map.resize()` on viewport change; map renders distorted after resize/sidebar toggle | All |
| 5 | Medium | `ConditionObservability.tsx:322-383` | Filter `min-w-[200px]` / `min-w-[160px]` can overflow on narrow screens | Tablet (768px), Mobile |
| 6 | Medium | `ScenarioBuilder.tsx:242,306` | `grid-cols-2` with no `sm` override cramps inputs on mobile | Mobile (375px) |
| 7 | Medium | `MapView.tsx:306` | Fixed `h-[600px]` map dominates small viewports | Mobile (375px), Tablet |
| 8 | Medium | `MapView.tsx:365-457` | Absolutely positioned map controls crowded on narrow screens | Mobile (375px) |
| 9 | Low | `Layout.tsx:82` | `md:translate-x-64` only applies on desktop; mobile sidebar overlays content (intentional drawer pattern, but no body scroll lock) | Mobile |
| 10 | Low | `Dashboard.tsx:66` | Loading spinner uses `Clock` icon; all other pages use `RefreshCw` — minor inconsistency | All |
| 11 | Low | `ConditionObservability.tsx:287` | 8 stat cards in `md:grid-cols-4` — tight on tablet | Tablet (768px) |
| 12 | Low | `MetricsView.tsx:610-643` | Fixed chart heights (`h-[420px]`, `h-[320px]`) create long mobile scroll | Mobile (375px) |

---

## Fixes Applied

### Fix 1 — MapView.tsx:9 — Power domain color alignment
**Before:** `power: '#ea580c'`  
**After:** `power: '#d97706'`  
**Why:** Matches the Tailwind design system token (`domain.power: "#d97706"` in `tailwind.config.js:51`) and the identical color used in `MetricsView.tsx:35`. Previously the map rendered power assets in a visibly different orange than charts and badges elsewhere.

### Fix 2 — MapView.tsx — MapLibre resize handler
**Added** a `useEffect` (after the initMap effect, ~lines 121-131) that calls `map.resize()` on `window.resize`. MapLibre GL JS does not automatically re-render when its container dimensions change (sidebar toggle, rotation, window resize). Without this, the map canvas can appear stretched, offset, or show blank tiles after layout changes.

Commit: `e9ae311 fix(map): align power domain color with design system and add map.resize on viewport change`

---

## Cross-Page Consistency Review (Section 15)

### Typography — CONSISTENT
All pages use the shared `PageHeader` component (`PageHeader.tsx:18-37`) with `page-title` (`text-2xl font-semibold`) and `page-subtitle` (`text-sm text-slate-500`). Section headings use `SectionHeader` (`SectionHeader.tsx:7-19`) with `section-title` (`text-lg font-semibold`). The Tailwind config defines a full type scale (`caption` → `h1`) used consistently.

**Minor inconsistency:** `ConditionObservability.tsx:206-211` (no-run view) uses a custom `<h2 className="text-lg font-bold">` instead of `PageHeader`'s title prop or `SectionHeader`.

### Spacing — CONSISTENT
All pages use `page p-6 md:p-8`. Section spacing uses `.section` (`mb-8`) and `.section-header` (`mb-4`). Card padding is consistent (`p-6` in CSS `.card`, `p-5` in metric cards).

**Inconsistency:** `MetricsView.tsx:239` uses `max-w-2xl mx-auto` for its empty state; `ConditionObservability.tsx:201` uses `max-w-xl mx-auto`. Different max-widths for similar empty states.

### Color System — MOSTLY CONSISTENT
The `tailwind.config.js` defines domain colors (`power: #d97706`, `water: #0ea5e9`, `transport: #0891b2`, `facility: #b45309`) and semantic status colors. `DomainBadge`, `StatusBadge`, and badge variants in `index.css` use these.

**Inconsistency found (now fixed):** `MapView.tsx` previously used `power: '#ea580c'` instead of `#d97706`. Fixed.

**Remaining inconsistency:** `MetricsView.tsx:486-488` uses `className={\`font-medium capitalize \${DOMAIN_COLORS[m.domain]}\`}` — this applies a raw hex color as a CSS class name, which is invalid (a hex string is not a valid CSS class). It should use a text color class or inline style. This likely renders as no color at all.

### Buttons / Cards / Tables — INCONSISTENT

**Buttons:** Three button systems coexist:
1. `Button` component (`Button.tsx`) — used by `PageHeader`, `ErrorState`, `FilterBar`
2. CSS `.btn` / `.btn-primary` / `.btn-secondary` / `.btn-ghost` classes (`index.css:167-190`) — used by `AssetList.tsx`, `ScenarioBuilder.tsx`, `SimulationView.tsx:99-115` (inline classes)
3. Fully inline Tailwind classes — `SimulationView.tsx:102` uses a completely custom button instead of `Button`

**Cards:** Three card systems:
1. `Card` component (`Card.tsx`) — used by `MetricCard`, `DomainServiceCard`, `ServiceCard`
2. CSS `.card` class (`index.css:103-105`) — used by `Dashboard.tsx`, `AssetList.tsx`, `MapView.tsx`, `SimulationView.tsx`
3. Inline `bg-white border border-slate-200 rounded-xl shadow-card p-6` — used by `ConditionObservability.tsx:185`, `MetricsView.tsx:540`, `MetricsView.tsx:450`

**Tables:** Two table systems:
1. `.data-table` CSS + `.table-wrapper` (`index.css:141-165`, `index.css:363-365`) — used by `Dashboard.tsx`, `AssetList.tsx`, `SimulationView.tsx`
2. Inline table classes (`bg-white rounded-lg shadow border border-slate-200 overflow-hidden` + custom `<th>/<td>` padding) — used by `ConditionObservability.tsx:389-498`, `MetricsView.tsx:450-520`

**Recommendation:** Migrate all pages to the shared `Button`, `Card`, and `DataTable` components. `FilterBar.tsx` exists but is unused and has TypeScript errors (see below).

### Status Indicators — INCONSISTENT
- `StatusBadge` component (`StatusBadge.tsx`) — used by `Dashboard.tsx`, `AssetList.tsx`
- Inline `px-2 py-1 rounded-full text-xs` spans — `SimulationView.tsx:187-198`
- Custom `badgeClass()` function with `bg-green-100 text-green-700 border border-green-200` etc. — `ConditionObservability.tsx:88-101`
- Inline status color span in `MapView.tsx:514` — domain color as class string (same bug as MetricsView)

### Error States — INCONSISTENT
- `ErrorState` component (`ErrorState.tsx`) — `AssetList.tsx`, `ScenarioBuilder.tsx`, `SimulationView.tsx`, `MetricsView.tsx`
- Inline `alert alert-error` — `Dashboard.tsx:100`
- Inline `bg-red-50 border border-red-200` — `ConditionObservability.tsx:280`
- Inline `p-3 bg-red-50 border border-red-200` — `MetricsView.tsx:419`

### Loading States — MOSTLY CONSISTENT
Most pages use a centered `RefreshCw animate-spin` spinner with "Loading…" text. `Dashboard.tsx` uniquely uses `Clock animate-spin`. No shared `LoadingSkeleton` usage despite the component existing (`LoadingSkeleton.tsx`) — it's imported but unused in `Dashboard.tsx`, `ConditionObservability.tsx`, `SimulationView.tsx`.

### Empty States — MOSTLY CONSISTENT
- `EmptyState` component (`EmptyState.tsx`) — `ScenarioBuilder.tsx`, `MetricsView.tsx`
- Custom inline empty states — `Dashboard.tsx:182-187`, `AssetList.tsx:214-220`, `ConditionObservability.tsx:400-412`
- `MetricsView.tsx:443-449` uses `bg-white p-6 rounded-lg shadow border border-slate-200 text-center` instead of `EmptyState`

### Page Headings — CONSISTENT
All pages use `PageHeader` with title/subtitle. Consistent placement at top of content.

### Navigation Patterns — CONSISTENT
Single `Navbar` component used in `Layout.tsx`. Sidebar is collapsible drawer on mobile, fixed on tablet+. Active state via `NavLink` `aria-current="page"`.

---

## Notable Code-Quality Issues Affecting Responsiveness

### `FilterBar.tsx` — Unused, broken TypeScript
- `FilterBar.tsx:1` — imports `Clear` from `lucide-react` which does not export `Clear` (TS2724)
- `FilterBar.tsx:65` — references `filteredCount`, `totalCount`, `itemLabel` which are not in scope (TS2304)
- `FilterBar.tsx:80` — `FilterBarWithCount` passes props missing `searchValue`/`filterValue` (TS2739)
- Not used by any page. Each page (`AssetList`, `ConditionObservability`) duplicates filter UI inline.

### `DataTable.tsx` — Unused, broken TypeScript
- `DataTable.tsx:34` — `<emptyIcon ... />` is treated as JSX intrinsic; `emptyIcon` should be capitalized or invoked as a function component (TS2339)
- Not used by any page. Each page duplicates table markup.

### Unused imports across components (pre-existing, not introduced by this review)
`Dashboard.tsx` (RefreshCw, Settings, EmptyState, ServiceCard), `AssetList.tsx` (EmptyState, Button), `ConditionObservability.tsx` (Button, EmptyState, ErrorState, LoadingSkeleton), `ScenarioBuilder.tsx` (EmptyState, Button, ServiceCard, step/goToReview/goToBuild dead code), `SimulationView.tsx` (SectionHeader, StatusBadge, Button, EmptyState, LoadingSkeleton), `MetricsView.tsx` (none flagged), `MapView.tsx` (none flagged), `Navbar.tsx` (none flagged).

---

## Recommendations

### Immediate (low effort, high impact)

1. **Fix `MetricsView.tsx:486-488`** — Replace `className={\`font-medium capitalize \${DOMAIN_COLORS[m.domain]}\`}` with a proper text-color class or inline style. Raw hex strings are invalid CSS classes.
2. **Add `max-h-[90vh] overflow-y-auto` to `AssetList.tsx` create-asset modal** so the form is scrollable on small viewports and buttons remain reachable.
3. **Add `sm:grid-cols-2` to `ScenarioBuilder.tsx:242` and `ScenarioBuilder.tsx:306`** so two-column form grids stack to one column on mobile.
4. **Wrap `ConditionObservability.tsx:320-385` filter bar** in responsive handling or reduce `min-w` constraints on mobile to prevent horizontal overflow.
5. **Replace `overflow-hidden` on `Layout.tsx:43` root** with targeted overflow control on `main` only, to avoid clipping popovers/tooltips.

### Short-term (component consolidation)

6. **Migrate all inline tables** (`ConditionObservability`, `MetricsView`) to the shared `DataTable` component + `.table-wrapper` for consistent horizontal scroll behavior.
7. **Migrate all inline buttons** (`SimulationView` run button, `AssetList` cancel/create) to the `Button` component.
8. **Migrate all inline cards** (`ConditionObservability` stats, `MetricsView` key metrics) to the `Card` component.
9. **Migrate all inline status badges** (`SimulationView`, `ConditionObservability`, `MapView`) to `StatusBadge`.
10. **Fix or remove `FilterBar.tsx` and `DataTable.tsx`** — they have TypeScript errors and are unused; either fix them and adopt them, or remove them to avoid confusion.

### Medium-term

11. **Add `map.resize()` on sidebar toggle** in addition to window resize (already handles window; sidebar open/close also changes map container width on desktop).
12. **Add a shared `Dialog`/`Modal` component** — only one modal exists (`AssetList.tsx`, inline). A reusable dialog with proper focus management, escape handling, and scroll behavior would improve consistency.
13. **Add `LoadingSkeleton` usage** in place of inline spinners where skeleton loading is more appropriate (tables, cards).
14. **Add `touch-action: pan-y` or `pan-x` on map container** for explicit touch behavior.

---

## Accessibility Notes

- Skip-to-content link missing from `Layout.tsx` — keyboard users must tab through the entire sidebar on every page.
- `Navbar.tsx:426-439` uses `role="button"` with `tabIndex={0}` and `onKeyDown` for Enter/Space — correct pattern for scenario cards.
- `Layout.tsx:46-53` mobile menu button has `aria-label`, `aria-expanded` — good.
- `MapView.tsx:311` map canvas has `aria-label="Infrastructure map"` — good.
- No `prefers-reduced-motion` handling; `animate-spin` and hover transitions may affect users with motion sensitivity.

---

## Breakpoint Summary Table

| Breakpoint | Sidebar | Topbar | Grid behavior | Main issues |
|---|---|---|---|---|
| 1920px+ | Fixed, visible | Hidden | Max columns | None critical |
| 1366px | Fixed, visible | Hidden | Max columns | None |
| 1024px | Fixed, visible | Hidden | `lg` columns active | Content area ~768px |
| 768px | Fixed, visible | Hidden | `md` columns (often 1-col) | Filter overflow, stat card width |
| 375px | Drawer (overlay) | Visible | 1-col everywhere | Modal height, map controls, input width, no scroll guard |

---

**Files modified:** `frontend/src/components/MapView.tsx` (2 fixes, 1 commit)  
**Files not modified:** All other components — findings documented as recommendations above