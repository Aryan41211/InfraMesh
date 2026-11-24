# Phase 9 security review (2026-11-24)

Branch: `main`. This is an evidence-based local review of the current
repository, not a penetration test or a production security certification.
No remote deployment, authentication system, secret rotation or dependency
upgrade was performed. Advisory results are reported as observed; where a
tool did not provide severity, no severity is invented.

## Scope and commands

- Application: `src/inframesh/api/main.py`, routes, experiment provenance,
  and `frontend/src`.
- Tests: `tests/unit/test_security.py`, `tests/unit/test_experiment_provenance.py`.
- Dependency scans:
  - `python -m pip_audit -r requirements.txt --format json`
  - `python -m pip check`
  - `npm audit --omit=dev --audit-level=high` from `frontend/`
- Static search: `git grep` for secret-like names and `grep` for
  `subprocess`, `eval`, `exec`, upload/form and static-file APIs.

## Findings and status

| ID | Severity | Evidence | Status / mitigation |
|---|---|---|---|
| SEC-01 | Low | Phase 8 artefacts recorded `working_tree_dirty: null` on a clean checkout. `_git()` converted successful empty stdout to `None`. | **Fixed** in `3be35f5`; red test `02af50d`. A clean checkout now reports `False` and failed probes remain `None`. Historical artefacts were not rewritten. |
| SEC-02 | Critical (npm audit) | `maplibre-gl <=6.4.0`, GHSA-jrc7-96c5-q579, XSS sanitizer bypass; fix is `6.19.0`, a breaking upgrade. | **Deferred with mitigation.** Current `MapView.tsx` does not use MapLibre popups or `setHTML`; the style URL is a fixed public demo URL. No untrusted HTML is passed to MapLibre in the reviewed paths. Upgrade requires a separate compatibility change and regression run. |
| SEC-03 | Moderate (npm audit) | `react-router` 6.0.0–7.17.0, GHSA-wrjc-x8rr-h8h6 and GHSA-337j-9hxr-rhxg; fix `react-router-dom@7.18.6`, breaking. | **Deferred with mitigation.** No SSR hydration path was found; navigation targets are application routes rather than arbitrary user-supplied URLs. Upgrade requires route/API compatibility review. |
| SEC-04 | Not supplied by `pip-audit` | Starlette `0.48.0`: 6 advisories (PYSEC-2026-161, -249, -248, -1942, -2281, -2280). Fixes range `0.49.1` to `1.3.1`. | **Deferred with mitigation.** Reviewed code uses explicit FastAPI routes/methods and no `FileResponse`, `StaticFiles`, form parsing or URL-path-derived auth. API binds to loopback. Fixes include major versions and need coordinated FastAPI compatibility work. |
| SEC-05 | Not supplied by `pip-audit` | `python-multipart 0.0.20`: 6 advisories (PYSEC-2026-1852, -3038, -3037, -3036, -3040, -3039). Fixes `0.0.22`–`0.0.31`. | **Deferred with mitigation.** No `UploadFile`, `Form`, `request.form()` or multipart endpoint exists in `src/inframesh`. The vulnerable parsing paths are not reached by current APIs. Upgrade is low-risk but intentionally not applied without a dependency-change commit and full regression run. |
| SEC-06 | Not supplied by `pip-audit` | `pytest 8.3.5`, PYSEC-2026-1845; fix `9.0.3`. | **Deferred.** Development/test-only and advisory is UNIX `/tmp` specific; current Windows local runs do not use that pattern. Upgrade is a major version and may affect the test suite. |
| SEC-07 | Informational | `python -m pip check` exited 1 because unrelated global development tools (`aider-chat`, `langchain-*`, `litellm`, `virtualenv`, etc.) have conflicting pins. InfraMesh's pinned runtime packages themselves are importable and tests run. | **Recorded, not fixed.** The conflicts are outside the repository lock file. Do not treat the global interpreter as a clean release environment; Phase 10 must document a fresh install path. |
| SEC-08 | Informational | `git ls-files .env .env.example` lists only `.env.example`; `git check-ignore` confirms `.env` is ignored; `git log --all -- .env` is empty. Secret-like string search found only `INFRAMESH_SECRET_KEY=change-me-in-production` in `.env.example` and unrelated code identifiers. | **No action needed.** Placeholder only; no secret committed or logged by this review. |

`npm audit --omit=dev --audit-level=high` exited 1 with **3 vulnerabilities
(2 moderate, 1 critical)**. `python -m pip_audit -r requirements.txt --format
json` reported **13 known vulnerabilities in 3 packages** (Starlette,
python-multipart, pytest) and exited 1. No advisory details were copied from
unverified sources; IDs and fix versions are taken from the tool output.

## Controls verified

- CORS uses an explicit allow-list, `allow_credentials=False`, and no `*`;
  tests cover allowed origin, unknown origin, environment override and
  wildcard rejection.
- Security headers are attached to success and 404 responses; HSTS is
  advertised only for HTTPS or `x-forwarded-proto: https`. Regression tests
  were added in `88a8928` and `6e10c20`.
- Error-path tests find no stack trace or internal file path in 404 bodies.
- Asset/scenario ID validation tests cover SQL-injection-like, path-like and
  script-like strings.
- Runtime safety: the only `subprocess.run` in `src/inframesh` is the Git
  probe in `reproducibility.py`, with `timeout=15` and handled
  `OSError`/`SubprocessError`. No `eval`, `exec` or `os.system` was found in
  `src`.
- Local-only deployment boundary and absence of auth are documented in
  `docs/security/security.md`; no binding address was widened.

## Fixes applied

- `02af50d` added provenance Git-probe regression coverage (red for the empty
  successful status result).
- `3be35f5` fixed `_git()` to preserve empty successful output and kept
  `current_git_sha()` nullable only on real failure.
- `88a8928` added response-security-header regression coverage.
- `6e10c20` added HTTPS-only HSTS regression coverage.

## Release-gate consequence

The critical `maplibre-gl` advisory remains unresolved. Phase 10 must classify
dependency security as **NOT READY** until the breaking upgrade is reviewed
and tested, or an explicit accepted-risk decision is recorded. This review
does not claim production security readiness.

## Next task

Complete the Phase 9 performance baseline documentation from the measured
`npx vite build` output, then run the targeted security/provenance regression
suite before the Phase 9 completion record.
