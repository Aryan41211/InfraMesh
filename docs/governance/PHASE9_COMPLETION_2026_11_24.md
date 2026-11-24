# Phase 9 completion record (2026-11-24)

Branch: `main`. Each file below was validated, committed and pushed
separately; after every push `HEAD == origin/main` was verified with
`git rev-parse HEAD origin/main`. No branch, tag, release, deployment,
authentication system or dependency upgrade was created.

## Honest classification

**Phase 9: COMPLETE WITH DOCUMENTED LIMITATIONS.**

Security and performance evidence was collected before changes. One concrete
provenance defect was fixed with a red test first, security header behavior
gained regression coverage, advisory scans were recorded with mitigations,
and a frontend build baseline was measured without claiming optimisation or
runtime performance. Dependency security is **NOT READY** for release because
`npm audit` reports an unresolved critical `maplibre-gl` advisory whose fix is
a breaking major upgrade.

## Completed work

### Provenance correctness and runtime safety

- Traced Phase 8's `working_tree_dirty: null` to `_git()` converting a
  successful empty `git status` result into a failure sentinel.
- Added a red test proving that empty successful output must be preserved.
- Fixed `_git()` and kept `current_git_sha()` nullable only for real failures.
- Verified on the clean checkout that `build_provenance()` now reports
  `working_tree_dirty = False` and the current `git_sha`.
- Confirmed the only `subprocess.run` in `src/inframesh` is the Git probe,
  with a 15 s timeout; no `eval`, `exec` or `os.system` was found in `src`.

### Security coverage and advisory evidence

- Added response security-header coverage for success and 404 responses.
- Added HTTPS-only HSTS coverage.
- Recorded a finding table with severity, evidence, status and mitigation in
  `docs/security/PHASE9_SECURITY_REVIEW_2026_11_24.md`.
- Verified no tracked `.env`, no committed secret and no password/token value
  beyond the `.env.example` placeholder.
- Verified no form/upload/static-file endpoint reaches the vulnerable parser
  paths reported by the dependency advisories.

### Performance baseline

- Measured `npx vite build` on the current tree: 2219 modules, built in
  13.51 s, with two vendor chunks above the 500 kB warning threshold.
- Recorded exact asset sizes, tool versions and hardware limitations in
  `docs/performance/PHASE9_BASELINE_2026_11_24.md`.
- Applied no optimisation and made no runtime performance claim.

## Files changed and commits

- `02af50d` `test(provenance): cover clean-tree Git probe`
- `3be35f5` `fix(provenance): report clean Git checkouts correctly`
- `cf82c98` `docs(research): trace historical dirty-flag gap`
- `5318f2f` `docs(governance): update phase 8 dirty-flag status`
- `88a8928` `test(security): cover response security headers`
- `6e10c20` `test(security): cover HTTPS-only HSTS behavior`
- `c559a58` `docs(security): record phase 9 security review`
- `0842fd1` `docs(performance): record phase 9 build baseline`

Immediately before this completion record:
`HEAD == origin/main == 0842fd13ed7617feaf3e89a1f21bb4e8a08dea48`.

## Exact test and scan evidence

All commands ran from the repository root unless noted.

- Red Git-probe test at `02af50d`:
  `python -m pytest tests/unit/test_experiment_provenance.py::test_git_probe_distinguishes_empty_success_from_failure -q`
  → **1 failed in 5.81s** (`assert None == ''`).
- `python -m pytest tests/unit/test_experiment_provenance.py -q` after
  `3be35f5` → **11 passed in 5.78s**.
- Live provenance probe after `3be35f5` → `git_sha =
  3be35f5c0f16fd705880c925300308700df60734`,
  `working_tree_dirty = False`.
- `python -m pytest tests/unit/test_security.py -q` baseline →
  **12 passed in 6.98s**.
- `python -m pytest tests/unit/test_security.py::test_security_headers_present_on_success_and_error -q`
  → **1 passed in 4.47s**.
- `python -m pytest tests/unit/test_security.py::test_hsts_is_only_advertised_for_https_requests -q`
  → **1 passed in 4.35s**.
- `python -m pytest tests/unit/test_security.py tests/unit/test_experiment_provenance.py -q`
  → **25 passed in 5.23s**.
- `ruff check src/inframesh/experiments/reproducibility.py tests/unit/test_experiment_provenance.py tests/unit/test_security.py`
  → **All checks passed!**
- `python -m pip_audit -r requirements.txt --format json` → **13 known
  vulnerabilities in 3 packages** (Starlette, python-multipart, pytest), exit 1.
- `npm audit --omit=dev --audit-level=high` from `frontend/` → **3
  vulnerabilities (2 moderate, 1 critical)**, exit 1.
- `python -m pip check` → exit 1 from unrelated global development tools;
  details and scoping recorded in the security review.
- `npx vite build` from `frontend/` → **2219 modules transformed, built in
  13.51s**, exit 0.
- A full non-slow backend suite (`python -m pytest tests/ -q -m "not slow"`)
  was launched after these targeted checks but had not completed when this
  record was written; it is **not counted as Phase 9 evidence** here.

## Acceptance criteria reviewed

- Confirmed issues tracked with evidence, severity where supplied, status and
  mitigation: **satisfied** in the Phase 9 security review.
- No unresolved critical/high issue is hidden: **satisfied**; the critical
  `maplibre-gl` advisory is explicitly a Phase 10 release blocker.
- Runtime safety: timeouts and no dynamic execution in `src`: **satisfied**
  by static search and probe timeout review.
- Measured before optimisation: **satisfied** by the build baseline; no
  optimisation claim was made.
- CI targeted jobs green locally: **satisfied** for the changed backend
  scope. Remote GitHub Actions was not triggered; the repository workflow is
  `workflow_dispatch` only.
- No auth/RBAC, Docker/Kubernetes, SCADA/OT or paid service introduced:
  **satisfied**.

## Limitations and issues carried forward

- Critical `maplibre-gl` advisory GHSA-jrc7-96c5-q579 is unresolved because
  the available fix is a breaking major upgrade. Phase 10 dependency security
  must be **NOT READY** until it is upgraded and tested or an explicit
  accepted-risk decision is recorded.
- Moderate `react-router` advisories and Python advisories in Starlette,
  python-multipart and pytest remain deferred with documented reachability
  mitigations. No severity was invented where `pip-audit` supplied none.
- The global Python environment has unrelated dependency conflicts; it is not
  a clean release environment.
- The performance baseline is a local, uncontrolled build observation. No
  backend latency, throughput, solver wall-clock or long-simulation memory
  measurement was performed.
- No remote CI execution, release publication or deployment was performed.
- Phase 8 research limitations and unevidenced external validation remain
  unchanged.

## Next phase

Phase 10 release/readiness work may proceed. It must produce a fresh-install
and migration/startup record, complete the readiness table with explicit
`NOT READY` entries for dependency security and external research validation,
and must not publish a release or deploy without authorization.
