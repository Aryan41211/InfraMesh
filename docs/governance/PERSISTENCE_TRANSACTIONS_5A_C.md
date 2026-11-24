# Persistence transaction and authority policy (Phase 5A/5C)

Date: 2026-11-24. Branch: `main`. This document records the verified pattern
implemented after the Phase 5 audit.

## Authoritative persistence rule

- **SQLite/PostgreSQL via SQLAlchemy is authoritative for durable records**
  created through the API: assets, scenarios, adapter registrations and
  simulation runs.
- The module-level dictionaries in `api/routes/assets.py`,
  `api/routes/scenarios.py` and `api/routes/simulations.py` are
  **non-authoritative compatibility caches**. They hold runtime adapter
  instances and make in-process tests/injected failure fixtures possible.
- Write paths now commit to the database first and only then publish to the
  in-memory cache. A failed durable write is no longer reported as success.
- Read paths still consult the in-memory store first for backward
  compatibility, then fall back to the durable store for simulation runs.
  This means a clean process can reconstruct runs, conditions and manifests
  from the database; it does **not** yet make assets/scenarios reads
  database-first. That remaining asymmetry is an explicit limitation.

## Session and transaction boundary

- `persistence.database.session_scope()` is the single transaction owner for
  API routes. It commits on clean exit when `commit=True` (default), rolls
  back on any exception, and always closes the session. Read-only routes pass
  `commit=False`.
- `persistence.database.get_db()` remains available for FastAPI dependency
  injection but is not used by the current routes.
- Repository creators (`create_run`, `create_scenario`, `create_asset`,
  `create_adapter`) only `add()`, `flush()` and `refresh()`. They never commit.
  This lets a route treat several writes as one atomic unit.

## Duplicate-record behavior

Legacy API tests create the same asset, scenario or adapter ID repeatedly
against a persistent development database. To preserve their expected 201/200
responses, an existing durable row with the same natural key is treated as an
idempotent create: the route keeps the existing immutable row and mirrors the
requested object into the compatibility cache. This is not a silent write
failure; the durable record already exists.

## Readiness

`database_is_ready()` now verifies all of:

1. every table declared in `Base.metadata` exists;
2. every ORM column exists in each table;
3. the `alembic_version` table exists; and
4. its revision set equals the Alembic head revision(s).

Table presence alone is no longer considered sufficient. `/ready` still
returns HTTP 503 when any condition fails.

## Evidence (commands and observed results)

All commands were run from the repository root on Python 3.12.

- `python -m pytest tests/test_persistence_transactions.py
  tests/integration/test_p3_coupling_safety.py -q` → **9 passed**.
  Covers successful commit, rollback on exception, read-only rollback and
  repository flush-only ownership.
- `python -m pytest tests/test_database_readiness.py
  tests/test_database_bootstrap.py tests/test_map_assets_api.py -q` →
  **6 passed**. Covers current head, stale revision, missing column, clean
  bootstrap and fresh-install startup.
- `python -m pytest tests/test_persistence_restart_db_fallback.py -q` →
  **1 passed**. Runs a simulation in an isolated database, clears the
  in-memory run/adapter stores, then retrieves the run, its list entry and
  conditions through a new FastAPI client backed only by SQLite.
- `python -m pytest tests/test_api.py -q` → **38 passed**.
- `python -m pytest tests/test_persistence_restart.py -q` → **1 passed**.

## Remaining limitations

- No FK constraints on logical string references; integrity remains
  application-enforced.
- No optimistic concurrency or row versioning; scenario event append is
  last-write-wins.
- In-memory assets/scenarios remain read-authoritative in the current API, so
  cross-process asset/scenario visibility is not yet complete.
- A combined run of `test_api.py` and `test_persistence_restart.py` can fail
  because both mutate the same module-level adapter registry in one process.
  The restart evidence therefore uses a fresh subprocess with an isolated DB.
- No claim is made about Postgres/PostGIS production behaviour; SQLite is the
  prototype backend per ADR-008.
