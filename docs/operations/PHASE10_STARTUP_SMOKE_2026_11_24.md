# Phase 10 isolated startup and migration smoke test (2026-11-24)

Branch: `main`. This is a local smoke test against a newly created SQLite
database in a temporary directory. It verifies that application startup
applies all Alembic migrations and that the API becomes ready. It is not a
deployment, a production install, or a performance benchmark.

## Method

A temporary script created a fresh database path and started:

```text
python -m uvicorn inframesh.api.main:app --host 127.0.0.1 --port <dynamic>
```

With `INFRAMESH_DATABASE_URL` set to the fresh temporary SQLite file and
`PYTHONPATH` set to `src/`. A dynamic loopback port was selected so no existing
process was interrupted. The process was polled until `/ready` returned 200,
then `/health` and `/openapi.json` were requested. The process was terminated
after the probes.

## Observed result

| Check | Result |
|---|---|
| Fresh database file created | `true` |
| `GET /ready` | `200 {"status": "ready"}` |
| `GET /health` | `200 {"status": "healthy"}` |
| `GET /openapi.json` | `200`, 47,746 bytes |
| Uvicorn stderr lines | 7 |

Migration log lines from the fresh database:

```text
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, initial
INFO  [alembic.runtime.migration] Running upgrade 0001_initial -> 7879a0d18eb8, add_dataset_fields
INFO  [alembic.runtime.migration] Running upgrade 7879a0d18eb8 -> a377d48c8bb9, add_artefact_manifest
```

The smoke-test process was deliberately terminated after the probes; its
Windows exit code of 1 is not an application startup failure. All HTTP probes
completed successfully before termination.

## Existing local database cross-check

The repository's ignored `inframesh.db` was checked read-only:

- Size: 1,785,856 bytes.
- SHA-256:
  `08dc05c810cdad4b2ca28e3c3b5c232a924c76c08a7f5835935f402907e03e1d`.
- `PRAGMA integrity_check`: `ok`.
- `alembic_version`: `a377d48c8bb9`, matching `python -m alembic heads`.
- Non-internal SQLite tables: 5.

The existing database was not modified by this check.

## Limits

- The test used the current global Python environment, not a clean virtual
  environment; fresh-install verification is recorded separately.
- Only SQLite was exercised. PostgreSQL/PostGIS are explicitly out of scope
  per ADR-008.
- No browser, authentication, external service, long simulation or write-path
  load test was performed.
- The temporary database and logs are outside the repository and are not
  release artefacts.
