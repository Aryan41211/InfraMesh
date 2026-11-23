# Persistence Notes (Phase 5C-1 inventory, verified)

Date: 2026-04-15 (local). Branch: `main`. HEAD at start of 5C-1 work: `dd2cecb` (verified before changes).

## Scope (verified)
Inspected: `src/inframesh/persistence/{database,models,repository,bootstrap}.py`, `src/inframesh/api/main.py`, `src/inframesh/api/routes/{assets,scenarios,simulations,conditions}.py`, Alembic config/migrations present, tests `test_database_bootstrap.py`, `test_persistence_restart.py`, `test_api.py`.

## Authoritative schema
- Alembic is authoritative. `persistence.bootstrap.upgrade_database()` runs in FastAPI lifespan; `database_is_ready()` checks required tables: `adapters`, `assets`, `scenarios`, `simulation_runs`.
- Models: `SimulationRun`, `Scenario`, `Asset`, `AdapterRegistry` (no explicit FKs between logical references in current models; string IDs used).

## Session/transaction patterns (current)
- `persistence.database.get_db()` yields a SQLAlchemy `Session` with `finally: db.close()` (FastAPI DI style exists).
- `persistence.repository.get_session()` returns `SessionLocal()`; callers must close.
- Repository creators (`create_run/create_scenario/create_asset/create_adapter`) call `db.add(...)`, `db.commit()`, `db.refresh(...)` (commit inside repository). Reads/lists do not commit.
- API routes: many use direct `SessionLocal()` (not consistently `Depends(get_db)`). Some routes keep **in-memory mirrors** as runtime authority for reads (`assets._assets`, `scenarios._scenarios`, `simulations._runs/_adapters`) while writing to DB best-effort in places (swallowing/rollback patterns in parts of flows). This can produce in-memory/DB divergence.

## Identified risks (5C-1 focus)
1. Dual authority (memory + DB) without a single declared source of truth per endpoint family.
2. Fragmented session lifecycle and implicit commit boundaries (repo commits inside + route-level commits/rollbacks mixed).
3. No DB FKs for logical relationships (referential integrity enforced by app logic only).
4. No optimistic concurrency/versioning; read-modify-write patterns (e.g. scenario event append) are last-write-wins.
5. Some “best effort” persistence paths may hide failures; API success may not imply durable persistence in those flows.

## Constraints for 5C work
- Use `get_db()` DI pattern where refactoring routes (Phase 5A direction). Avoid a second session mechanism.
- Alembic only for schema changes; no destructive migrations without justification.
- Prefer smallest coherent changes; one file per commit+push.
- Preserve simulation semantics and existing API behavior unless a verified defect requires change.

## Out of scope for 5C-1 code changes unless required
- Full redesign of in-memory mirrors to DB-backed reads (large behavioral change) unless chosen explicitly with tests.
- Adding FKs/migrations beyond justified minimal fixes (defer if risky).
