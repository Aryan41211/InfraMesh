# Phase 10 fresh-environment install evidence (2026-11-24)

Branch: `main`. This record covers clean, temporary backend and frontend installs outside the repository. No repository dependency file, virtual environment, `node_modules` directory or generated artefact was changed by these checks.

## Backend

Environment: Python `3.12.10`, clean virtual environment at `C:\Users\aryan\AppData\Local\Temp\inframesh-phase10-venv`, created with `python -m venv`.

Commands and results:

| Command | Result |
|---|---|
| `python -m venv <temp>\inframesh-phase10-venv` | exit 0 |
| `python -m pip install --upgrade pip` | exit 0; pip 25.0.1 → 26.3 |
| `python -m pip install -r requirements.txt` | exit 0; all pinned direct and transitive packages installed |
| `python -m pip check` | exit 0; `No broken requirements found.` |
| Import smoke: FastAPI, Uvicorn, SQLAlchemy, Alembic, pandapower, WNTR, NetworkX | `IMPORT_SMOKE_OK`, exit 0 |
| `PYTHONPATH=src python -m pytest tests/unit/test_security.py tests/unit/test_experiment_provenance.py -q` in the fresh environment | **25 passed, 1 warning in 8.63s** |

The warning was a `pytest-asyncio` configuration notice plus a Starlette/AnyIO deprecation summary; no test failed. `requirements.txt` was not modified.

## Frontend

A temporary directory received only copies of `frontend/package.json` and `frontend/package-lock.json`; installation ran there so the repository's existing `node_modules` was untouched.

Environment: Node `v22.17.1`, npm `10.9.2`.

| Command | Result |
|---|---|
| `npm ci` in the temporary copy | exit 0; `added 546 packages, and audited 547 packages in 51s` |
| `npm audit --omit=dev --audit-level=high` in the temporary copy | exit 1; **3 vulnerabilities (2 moderate, 1 critical)** |

`npm ci` also printed a full-tree audit summary of 16 vulnerabilities (12 moderate, 1 high, 3 critical), including development dependencies. The scoped production audit is the release-relevant result and matches the existing Phase 9 evidence: critical `maplibre-gl` GHSA-jrc7-96c5-q579 and moderate React Router GHSA-wrjc-x8rr-h8h6 / GHSA-337j-9hxr-rhxg. All listed fixes require breaking major upgrades and were not applied.

## Interpretation

- The pinned Python backend installs cleanly in a new virtual environment and its pinned dependencies satisfy `pip check`.
- The frontend lock file installs cleanly from scratch on Windows.
- The audit failures are dependency advisories, not install failures. Dependency security remains `NOT READY` because of the unresolved critical MapLibre advisory.
- These checks do not prove a full-suite pass in the fresh Python environment; only the recorded targeted suites were run there. The broader suite evidence comes from the current working environment and phase records.
- No release tag, GitHub release or deployment was created.
