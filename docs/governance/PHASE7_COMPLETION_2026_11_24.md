# Phase 7 completion record (2026-11-24)

Branch: `main`. Each file was changed, validated, committed and pushed
separately; after every push `HEAD == origin/main` was verified with
`git rev-parse HEAD origin/main`. No branch, tag, release or deployment was
created.

## Honest classification

**Phase 7: COMPLETE WITH DOCUMENTED LIMITATIONS.**

The frontend now consumes the backend contracts established in Phase 5 and the
metric semantics established in Phase 6. It does not invent missing fields,
does not present synthetic/benchmark data as real infrastructure, and keeps
physical repair completion distinct from verified service restoration. All
frontend unit tests, type checking, linting, production build and the full
Playwright suite pass locally. Limitations below include optional demo tiles,
fixture accumulation in the local test database, and one pre-existing slow
backend reproducibility test outside Phase 7 scope.

## Completed work

### API and view contract alignment

- Simulation run responses are typed as summaries (list) and details
  (`run_id`, `status`, `manifest`, nullable dependency/port data).
- Simulation runs send configuration as query parameters, matching
  `POST /api/v1/simulations/run`.
- Dashboard run lists display manifest hashes; partial query failures are
  surfaced instead of being silently treated as empty data.
- Simulation and metrics views distinguish loading, empty, missing-service,
  failed-request and ready states.
- Metrics labels state that T90 is verified service restoration timing, not
  physical repair completion.
- Scenario event labels state that `repair_complete` means **Physical Repair
  Completion**; the API enum is unchanged.

### Map and data honesty

- Map markers are created only from valid `EPSG:4326` coordinates supplied by
  the API. Missing, unsupported-CRS and out-of-range assets are counted with
  reasons; no coordinates or topology edges are inferred from IDs.
- Added explicit states for hidden layers, empty domain filters and unusable
  coordinates.
- The public demo basemap is documented in the UI; hidden-domain marker color
  is identified in the legend.
- No hardcoded fake production statistics were introduced.

### Playwright portability and isolation

- `playwright.config.ts` derives frontend/backend URLs and ports from
  `PLAYWRIGHT_BASE_URL`, `PLAYWRIGHT_API_URL` and `PYTHON`, with repository
  paths derived from `import.meta.url` instead of absolute Windows paths.
- `vite.config.ts` honors `VITE_DEV_HOST`, `VITE_DEV_PORT` and
  `VITE_API_PROXY_TARGET`.
- All e2e specs use relative frontend URLs and asserted API fixture helpers.
- Fixtures use unique IDs and short labels, assert fixture responses, and no
  longer rely on arbitrary `waitForTimeout` calls. Selector and auto-retrying
  expectations provide synchronization.
- Screenshots are written under Playwright `testInfo.outputPath()`.
- Optional public demo tile failures are excluded from the strict failed
  request assertion; the map audit verifies the container exists without
  depending on external tile availability.

## Files changed and commits

Phase 5/6 contracts were not modified. Phase 7 code commits:

- `7a03960`, `357ada9`, `f43d05c`, `153514c`, `7cf1535`, `4d197af`,
  `d5b40c6`, `086bbfd` — simulation types, query parameters and detail/list
  contract alignment.
- `31e1e28`, `8e233a3`, `5782253`, `0bdd5e7`, `2438162` — dashboard and
  metrics state handling, manifest hashes and T90 labeling.
- `fa7f141`, `cd480b2`, `d3a9e4b`, `8bda22b` — unused-import/state cleanup.
- `3acfb6b`, `1fcbc0f`, `56348a7`, `be13143` — honest repair-completion label.
- `d551393`, `2777b10`, `b635a9d` — map empty/coordinate-state tests and fix.
- `2193ffc`, `1fa17cf`, `646b682` — e2e fixture helper and portable server
  configuration.
- `d73873f`, `3c7ea3c`, `a9f2f6e`, `51868c6`, `95841c2`, `41a247d`,
  `7938e0a`, `8c4b2aa`, `02203b6`, `d106f92`, `e9aa916`, `af67330` —
  per-file e2e isolation, wait removal and environment hardening.

Final verified code/test state before this completion record:
`HEAD == origin/main == af673305120b9d0f9825ee927aa827867698b711`.

## Exact test evidence

Commands ran from `C:\projects\InfraMesh\frontend` unless noted.

- `npx vitest run` → **12 test files passed, 85 tests passed in 10.19s**.
  Non-failing stderr included React Router future-flag warnings, React `act`
  warnings in `ScenarioBuilder.test.tsx`, and an ECharts DOM-size warning in
  `SimulationView.test.tsx`.
- `npx tsc --noEmit` → **exit 0, no output**.
- `npx eslint src --ext .ts,.tsx` → **0 errors, 16 warnings**. Warnings are
  existing a11y/unused-argument/empty-function style findings, not new errors.
- `npx vite build` → **built in 17.72s**. Non-failing Rollup warnings were
  emitted from third-party Zod comments and vendor chunk sizes.
- `npx playwright test --list` → **41 tests in 7 files**.
- `PLAYWRIGHT_API_URL=http://127.0.0.1:8010 npx playwright test --reporter=line --workers=1`
  → **41 passed in 30.3s**. Port 8010 was chosen because local port 8000 was
  occupied by an unrelated `backend.api.app` process; Playwright started the
  correct InfraMesh backend on 8010.

Focused runs during remediation:

- `npx vitest run src/components/MapView.test.tsx` → **16 passed in 5.78s**.
- `npx vitest run src/components/ScenarioBuilder.test.tsx src/services/validation.test.ts`
  → **13 tests passed** (12 ScenarioBuilder, 1 validation).
- `npx playwright test e2e/assets.spec.ts --reporter=line --workers=1` →
  **6 passed in 11.1s**.
- `npx playwright test e2e/dashboard.spec.ts --reporter=line --workers=1` →
  **9 passed in 13.9s**.
- `npx playwright test e2e/routes.spec.ts --reporter=line --workers=1` →
  **7 passed in 13.9s**.
- `npx playwright test e2e/visual-audit.spec.ts --reporter=line --workers=1`
  → **7 passed in 11.1s**.

## Acceptance criteria reviewed

- No hardcoded fake production stats in changed paths: **satisfied**.
- Map uses only API-supplied valid coordinates; no inferred edges:
  **satisfied**.
- Repair completion versus verified service restoration labeling:
  **satisfied in scenario, metrics and simulation/metrics copy**.
- `tsc --noEmit`, frontend tests and build pass: **satisfied**.
- E2E fixture isolation and portability: **satisfied with the limitations
  below**.

## Limitations and issues carried forward

- Public demo tiles can be unavailable offline or in sandboxed environments.
  The UI labels the source; e2e does not treat that external request as a
  product failure.
- No API delete endpoint exists for assets/scenarios/runs, so e2e fixtures use
  unique IDs and remain in the local test database. This is documented, not
  presented as cleanup.
- The full Playwright suite was validated with a non-default backend port
  because an unrelated local process occupied port 8000; no local process was
  killed.
- A separate combined backend run during this window showed
  `tests/unit/test_reproducibility_independent.py::test_fresh_process_reproducibility`
  failing with `subprocess.TimeoutExpired` after its 120-second subprocess
  limit; the whole invocation took 4744.98s (1:19:04). This pre-existing slow
  reproducibility test is outside Phase 7 frontend scope and is carried into
  Phase 8/10 evidence review, not silently counted as passing.
- No external validation, calibrated city twin, SCADA/OT integration, expert
  review or production-readiness claim was introduced.

## Next phase

Phase 8 research validation may use the frozen Phase 6/7 contracts. It must
keep verification distinct from external validation and preserve the
unevidenced novelty/superiority status recorded in `docs/research/RQ_REGISTRY.md`.
