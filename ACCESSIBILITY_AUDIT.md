# Accessibility Audit — InfraMesh Frontend

**Scope (read-only):** `frontend/src/components/{Dashboard,AssetList,MapView,ScenarioBuilder,SimulationView,MetricsView,ConditionObservability,Layout,Navbar}.tsx` plus shared `ui/` components they render.  
**Method:** Manual code review against the eight checklist areas. No automated scanner run; no claim of WCAG conformance is made. Severity reflects impact on keyboard / screen-reader users (critical = core task blocked; major = significant barrier; minor = polish).

---

## 1. Dashboard.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Major | Data tables ("Recent Assets", "Recent Simulations") | `<th>` cells have no `scope="col"`, so header-to-cell relationships are not programmatic. | Add `scope="col"` to every `<th>` (or switch to the shared `DataTable`/a table wrapper that sets scope). |
| Minor | Table empty-state rows | `<td colSpan={4/3}>` — acceptable only because it matches the visible column count; verify it stays in sync if columns change. | Keep column count and `colSpan` aligned; prefer `scope` on headers. |
| Minor | Loading spinner (`<Clock ... animate-spin />`) | Decorative icon with no `aria-hidden` and no accessible label for the "Loading dashboard…" state. | Add `aria-hidden="true"` to the icon and `aria-label`/`aria-live` status text for the loading region. |
| Minor | "Quick Action" links (`<Link ... className="btn ...">`) | Anchors styled as buttons; no explicit focus-visible ring (rely on browser default), inconsistent with the shared `Button` focus style. | Use the shared `Button` component (which has `focus-visible:ring`) or add `focus-visible:ring` classes. |
| Minor | Metric cards (`CardTitle` renders `<h3>`) | Heading structure jumps H1 (PageHeader) → H3 for "Total Assets"/"Scenarios"/etc., skipping H2. Metric labels are not really section headings. | Use a non-heading element (e.g. `<span>`/`<div>` with heading-like styles) for metric labels, or keep H2/H3 consistent. |

**Positives observed:** PageHeader uses `<h1>`; SectionHeader uses `<h2>`; alert icon uses `aria-hidden="true"`; error alert title/description are present.

---

## 2. AssetList.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Critical | Search input | `<input type="text" placeholder="...">` has no associated label, `aria-label`, or `aria-labelledby` — screen-reader users cannot know its purpose. | Add a visible `<label htmlFor="asset-search">` and `id="asset-search"` on the input, or `aria-label="Search assets"`. |
| Major | Domain filter `<select>` | `<label className="form-label">Domain</label>` has no `htmlFor`; the `<select>` has no `id`. Label is not programmatically bound. | Add matching `htmlFor`/`id` pair. |
| Major | Create-asset form inputs (Asset ID, Label, Domain, Status, Provenance, Properties) | Every `<label className="form-label">` lacks `htmlFor`; inputs have no `id`. Not programmatically associated. | Add `htmlFor`/`id` to each label/input pair. |
| Major | Create-asset field errors (`<p className="form-error">`) | Error text is present but has no `id`, and no input uses `aria-describedby` to reference it. Errors are not announced in context. | Give each error paragraph an `id` and set `aria-describedby` on the corresponding input. |
| Major | Data table | `<th>` cells lack `scope="col"`. | Add `scope="col"` to header cells. |
| Major | Create-asset modal | Modal opened via state (`open`) with `role="dialog"`/`aria-modal` but no focus trap, no Escape-to-close, and no return-focus on close. Keyboard users can tab out of the modal and the trigger loses focus. | Add focus containment, `Escape` handling, and restore focus to the trigger on close. |
| Minor | Modal close `<svg>` | Decorative inline SVG inside the close button (which already has `aria-label="Close dialog"`) lacks `aria-hidden`. | Add `aria-hidden="true"` to the SVG. |
| Minor | `manualError` banner | Error text rendered inline with no role/aria-live; may not be announced. | Use `role="alert"` or `aria-live="polite"` for the error banner. |

**Positives observed:** Modal uses `role="dialog" aria-modal="true" aria-labelledby="create-asset-title"`; close button has `aria-label`; list icons in empty states use `aria-hidden="true"`.

---

## 3. MapView.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Major | Zoom in / zoom out buttons | Icon-only `<button>` elements (`<PlusIcon />`, `<MinusIcon />`) with no accessible name (`aria-label` or inner text). | Add `aria-label="Zoom in"` / `aria-label="Zoom out"` (or visually-hidden text). |
| Major | Domain filter `<select>` | `<select>` in the map controls has no associated label. | Add a visible label bound via `htmlFor`/`id`, or `aria-label="Filter by domain"`. |
| Major | Layer legend domain toggles | `<div onClick>` items (and the "Hide all" checkbox group) are non-semantic clickable elements with no `role`, no `tabIndex`, and no keyboard handler — unreachable by Tab. | Convert to `<button role="switch">` (or `<button>` + `aria-pressed`) with keyboard support; bind the checkbox to a `<label htmlFor>`. |
| Major | "Hide all" checkbox | `<input type="checkbox">` next to a `<span>Hide all</span>` with no `htmlFor`/`id` association. | Add matching `htmlFor`/`id`. |
| Major | Map canvas | `<div id="maplibre-map" aria-label="Infrastructure map">` is the only map UI; the underlying MapLibre canvas is not keyboard-operable and no accessible alternative/table of asset locations is provided. | Provide a keyboard-accessible asset list/alternative and document the map as a non-essential visualization. |
| Major | Data-bearing color in legend | Domain color swatches convey meaning by color alone (no text/pattern distinction for the swatch itself). | The adjacent domain name text mitigates this; ensure swatches also have a visible border/contrast. |
| Minor | Error-alert inline SVGs (map unavailable / assets error) | Decorative SVG icons have no `aria-hidden`. | Add `aria-hidden="true"`. |
| Minor | `RefreshCwIcon`, `PlusIcon`, `MinusIcon` | Custom icon components used in buttons/loading states with no `aria-hidden`. | Add `aria-hidden="true"` where icons are purely decorative beside text labels. |
| Minor | Loading overlay (`<RefreshCwIcon animate-spin />`) | No `aria-hidden` and no loading status announcement. | Add `aria-hidden="true"` to icon and `aria-label`/`aria-live` to "Loading map…" text. |

**Positives observed:** Map div has `aria-label`; "Reset" buttons have visible text labels.

---

## 4. ScenarioBuilder.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Major | Create Scenario form inputs | All `<label className="form-label">` elements lack `htmlFor`; inputs have no `id`. | Add matching `htmlFor`/`id` pairs. |
| Major | Create Scenario field errors | `<p className="form-error">` has no `id`; no input uses `aria-describedby`. | Wire `aria-describedby` to error message IDs. |
| Major | Add Event form inputs / errors | Same label and error-association gaps as above (Event ID, Time, Type, Target Asset). | Add `htmlFor`/`id` labels and `aria-describedby` error references. |
| Minor | Delete event button (`✕`) | Button's only content is the "×" character, which screen readers may announce as "multiplication sign" rather than "Delete". | Add `aria-label="Delete event"` (and visually-hidden text if keeping the glyph). |
| Minor | "Events ({events.length})" label | `<label>` used as a heading for a non-form list; not associated with any input. | Change to a `<span>`/`<h3>` or `<p>`; do not misuse `<label>`. |

**Positives observed:** Scenario list items correctly use `role="button" tabIndex={0}` with Enter/Space handlers; `aria-hidden="true"` on decorative list/refresh icons; `aria-hidden` on Play icons in the Run button; proper H1→H2 structure.

---

## 5. SimulationView.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Major | Simulation run table rows | `<tr onClick ... cursor-pointer>` rows are clickable but have no `role`, no `tabIndex`, and no keyboard handler — unreachable by Tab. | Make rows keyboard operable (e.g. `<button>` inside a cell, or `role="button" tabIndex={0}` + Enter/Space). |
| Major | Data table | `<th>` cells lack `scope="col"`. | Add `scope="col"` to header cells. |
| Major | ECharts charts (`<ReactECharts>`) | Charts have no `role`, `aria-label`, or accessible alternative; visual metric data is unavailable to screen-reader users. | Add `aria-label` describing the chart and a text summary/alternative of the data. |
| Minor | Run Simulation button | Inline `<button>` (not the shared `Button`) has no `focus-visible` ring class; relies on browser default, inconsistent with the rest of the UI. | Use shared `Button` or add `focus-visible:ring-2 focus-visible:ring-offset-2`. |
| Minor | Inline SVG icons (RefreshCw, Play) | Used inside labeled buttons but lack `aria-hidden`. | Add `aria-hidden="true"` where decorative beside visible text. |

**Positives observed:** Run/Refresh buttons have visible text labels; `aria-hidden` on decorative icons where used; close button has visible text.

---

## 6. MetricsView.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Major | Run selector `<select>` | `<label className="form-label">Select run</label>` has no `htmlFor`; `<select>` has no `id`. | Add matching `htmlFor`/`id`. |
| Major | Baseline availability `<input>` | `<label className="form-label">Baseline availability</label>` has no `htmlFor`; input has no `id`. | Add matching `htmlFor`/`id`. |
| Major | Computed metrics table | `<th>` cells lack `scope="col"`. | Add `scope="col"` to header cells. |
| Major | ECharts charts (trajectory / resilience / deficit) | No `role`, `aria-label`, or text alternative for chart data. | Add `aria-label` and a data summary. |
| Major | Color contrast (domain colors as text) | `className={`font-medium capitalize ${DOMAIN_COLORS[m.domain]}`}` renders domain names in colors such as water `#0ea5e9` on white — approximately 3.1:1, below the 4.5:1 AA threshold for normal text; power `#d97706` is borderline (~4.3:1). | Use darker, contrast-safe text colors (e.g. `text-slate-700`) or keep domain names dark and use color only for non-text marks; verify against a contrast tool. |
| Minor | `Activity` icon in key-metric cards | Decorative `<Activity />` used when no data, with no `aria-hidden`. | Add `aria-hidden="true"`. |
| Minor | Empty-state Play icon | `<Play className="w-8 h-8 text-slate-400" />` passed to `EmptyState` with no `aria-hidden`. | Add `aria-hidden="true"` in the component call or EmptyState itself. |
| Minor | Compute error banner | `computeError` rendered in a `div` with no `role="alert"`/`aria-live`; may not be announced. | Add `role="alert"` or `aria-live="polite"`. |

**Positives observed:** `aria-hidden` on Play/Refresh icons in buttons where used; proper H1→H2→h3 heading structure; SectionHeader used for chart sections.

---

## 7. ConditionObservability.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Major | Condition results table rows | `<tr onClick ... cursor-pointer>` rows are clickable but have no `role`, no `tabIndex`, no keyboard handler. | Make rows keyboard operable. |
| Major | Data table | `<th>` cells lack `scope="col"`. | Add `scope="col"` to header cells. |
| Major | Search input | `<label>Search</label>` has no `htmlFor`; `<input>` has no `id`. | Add matching `htmlFor`/`id` or `aria-label`. |
| Minor | Error banner | Inline error `div` (red background) has no `role="alert"`/`aria-live`. | Add `role="alert"`. |
| Minor | Detail panel | Opens as a section update without `role="dialog"`/`aria-modal`, focus management, or Escape-to-close. | If it behaves as a modal, add dialog roles and focus trapping; otherwise ensure the heading is announced. |

**Positives observed:** Run-selection list items correctly use `role="button" tabIndex={0}` + Enter/Space; verification icons all use `aria-hidden="true"`; Search and Clear-filter icons use `aria-hidden="true"`; two selects correctly use `htmlFor`/`id` (verification-level-select, lifecycle-state-select); good H1→H2→h3 structure.

---

## 8. Layout.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Minor | Mobile toggle `<Menu>` icon | Decorative icon inside a button that already has `aria-label="Toggle navigation"`; icon lacks `aria-hidden`. | Add `aria-hidden="true"`. |
| Minor | Brand `<Map>` icon | Decorative icon beside visible "InfraMesh" text; no `aria-hidden`. | Add `aria-hidden="true"`. |

**Positives observed:** Toggle button uses `aria-label` + `aria-expanded`; sidebar has `aria-label="Main navigation"`; overlay uses `aria-hidden="true"`; `<main>` landmark present; `<nav aria-label>` in Navbar.

---

## 9. Navbar.tsx

| Severity | Element affected | Defect | Recommended fix |
|---|---|---|---|
| Minor | NavLink `aria-label` | `aria-label={item.label}` duplicates the visible `<span>` text. Redundant but not harmful; the icon is correctly `aria-hidden`. | Remove `aria-label` (visible text is sufficient) or keep for consistency. |

**Positives observed:** Home link has `aria-label="InfraMesh home"` with `aria-hidden` on the icon; `<nav aria-label="Main navigation">`; `aria-current="page"` on active link; anchors are natively keyboard reachable.

---

## 10. Shared `ui/` components (cross-cutting)

| Severity | Component | Defect | Recommended fix |
|---|---|---|---|
| Major | `DataTable.tsx` | `<th>` cells render with no `scope="col"`. | Add `scope="col"` in the header row. |
| Minor | `Button.tsx` | `focus:outline-none` is present but paired with `focus-visible:ring` — acceptable; however `focus:outline-none` removes the native fallback if `focus-visible` isn't supported. | Keep `focus-visible:ring`; consider a fallback visible indicator. |
| Minor | `PageHeader.tsx` | Refresh `<RefreshCw>` icon inside an `aria-label`ed button lacks `aria-hidden`. | Add `aria-hidden="true"`. |
| Minor | `ErrorState.tsx` | Retry button's `<RefreshCw>` icon lacks `aria-hidden`. | Add `aria-hidden="true"`. |
| Minor | `Card.tsx` `CardTitle` | Renders `<h3>`; used by MetricCard/ServiceCard for non-heading labels, contributing to heading-level skips. | Use a styled `<span>`/`<div>` for non-heading card titles. |
| Minor | `EmptyState.tsx` | The passed `icon` is not given `aria-hidden` by the component. | Apply `aria-hidden="true"` to the icon wrapper inside EmptyState. |
| Minor | `MetricCard`/`ServiceCard`/`DomainServiceCard` | Decorative icons not `aria-hidden`; metric labels rendered as `CardTitle` (`<h3>`). | Add `aria-hidden="true"` to icons; use non-heading elements for labels. |
| Minor | `LoadingSkeleton.tsx` | No `aria-label`/`role="status"`/`aria-live` to convey loading state to assistive tech. | Add `aria-label="Loading"` or `role="status" aria-live="polite"`. |

---

## Summary of most consequential defects (fix first)

1. **Form inputs without accessible names** — AssetList search input; AssetList, ScenarioBuilder, MetricsView, ConditionObservability labels not bound to inputs (`htmlFor`/`id` missing). (Critical/Major)
2. **Field errors not associated with inputs** — no `aria-describedby` on any invalid field. (Major)
3. **Non-keyboard-accessible clickable controls** — MapView legend toggles; SimulationView and ConditionObservability table rows; MapView domain select has no label. (Major)
4. **Icon-only buttons without names** — MapView zoom in/out. (Major)
5. **Tables without header semantics** — `<th>` without `scope="col"` in Dashboard, AssetList, SimulationView, MetricsView, ConditionObservability. (Major)
6. **Charts without accessible names/alternatives** — SimulationView and MetricsView ECharts. (Major)
7. **Color-contrast risk** — MetricsView domain-name text using domain brand colors on white (water `#0ea5e9` in particular). (Major/Minor)

**No file was modified.** This report does not assert WCAG conformance; it documents observed defects and recommended fixes only.