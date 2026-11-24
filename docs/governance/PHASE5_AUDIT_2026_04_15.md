# Phase 5 Audit (read-only inspection, 2026-04-15)

**Repo:** `C:\projects\InfraMesh`, branch `main`, `HEAD == origin/main == d9d15bf202e4cf9be1cad86fb1f487bd2d1e1441` (verified at audit time).

## Scope of this audit
- Inspected: `src/inframesh/persistence/*`, `src/inframesh/api/main.py`, `src/inframesh/api/routes/simulations.py`, `src/inframesh/api/routes/recovery.py`, `docs/governance/PERSISTENCE_NOTES_5C1.md`, `docs/governance/CHECKPOINT_INVENTORY_5C2.md`, `docs/governance/RECOVERY_5C3_NOTES.md`, recent git history relevant to 5C work.
- Did **not** run full test suites in this step; did not modify any source files.

## Verified positives (evidence)
- **Alembic + bootstrap:** `persistence/bootstrap.py` applies migrations via Alembic (`upgrade_database`) and checks required tables; `api/main.py` runs bootstrap in lifespan before serving requests and exposes `/ready`.
- **DB session helper:** `persistence/database.py` provides `SessionLocal` and `get_db()` (sync generator); engine URL from `INFRAMESH_DATABASE_URL`, SQLite default with `check_same_thread` handling for SQLite.
- **Coordinator checkpoints:** `SimulationCoordinator` has explicit schema versioning and validation (`CHECKPOINT_SCHEMA_VERSION` + validation in restore) as documented in `CHECKPOINT_INVENTORY_5C2.md` and prior commits.
- **Recovery metrics (5C-3):** `inframesh.recovery.metrics` semantics updated (verified vs unresolved/censored) per `RECOVERY_5C3_NOTES.md` and related commits; focused recovery/power-water tests were reported passing in prior notes (not re-run here).
- **Recovery scheduler API:** `api/routes/recovery.py` exposes `/schedule` and `/compare` with manual parsing into domain objects (`RepairTask`, `RepairResource`, policies). Uses `fastapi.HTTPException` for validation errors.

## Gaps / risks relevant to Phase 5 completion gate (from roadmap + inspection)
1. **Typed API contracts (P5-B):** `simulations.py` and `recovery.py` accept `payload: dict[str, Any]` and validate manually in many paths; `api/schemas.py` exists but contract coverage appears partial/inconsistent across routes (needs full route audit). OpenAPI may be under-specified relative to runtime validation.
2. **Session/DI and transaction integrity (P5-A/C):** `simulations.py` creates its own `SessionLocal()` instances in handlers (e.g. adapter registration, run persistence patterns shown) with manual `try/finally`, `commit()`, `rollback()` in places. This differs from FastAPI `Depends(get_db)` style. Needs a consistent, reviewed transaction policy (atomicity, error mapping, rollback on failures). `recovery.py` does not touch DB (planning/scheduling only) — lower DB risk there.
3. **Simulation-run body/query compatibility (P5-B):** Not exhaustively enumerated in this audit; requires route-by-route contract documentation and compatibility tests if legacy shapes must be preserved.
4. **Checkpoint/restoration scope (P5-D / 5C-2):** Coordinator checkpointing is versioned/validated; `Scheduler`/`RepairTask`/`RepairResource` have `to_dict/from_dict` helpers (per code inspection in prior sessions) but there is no unified persisted “full restart recovery” artifact flow documented as complete for recovery scheduling in production API flows; risk of claiming more than implemented.
5. **Recovery-policy reproducibility (P5-E):** `experiments.power_water.recovery.compare_recovery_policies` described as rebuilding independent copies in notes; determinism/order-independence tests and documented methodology should be verified/enforced (see `RECOVERY_5C3_NOTES.md` follow-ups).
6. **Duplicate tree risk:** Historical notes mention possible `src/infraMesh/` copies causing drift; current workspace inspection during P5-G1 work showed case/restore issues previously — treat any reappearance as a blocker.

## Critical execution blocker (from user authorization context)
- **64 tracked files under `src/inframesh/` are reported as modified in the working tree** with a known line-ending/index metadata anomaly (prior read-only diagnosis: no byte-content diffs vs index blobs for those entries in the checked cases; `git diff`/`git diff --cached` empty in that context). Per user authorization, these must **not** be staged/committed/normalized/restored as part of this work.  
- **Impact:** Most P5 code fixes (typed schemas, route refactors, persistence/session changes, recovery/coordinator code touches implied by remaining 5C gaps) would require editing files inside that modified set → **cannot be safely committed one-file-at-a-time without risking inclusion of unexplained pre-existing changes** under the stated rules.  
- **Therefore:** Phase 5 implementation work that touches `src/inframesh/` code is **blocked** until either (a) the working tree is in a clean, attributable state for those files, or (b) explicit alternate authorization is given for a specific safe procedure. Documentation-only additions outside that set (and outside preserved untracked artifacts) are possible if verified non-conflicting.

## Recommended next steps (when unblocked)
1. Resolve the `src/inframesh/` modified-anomaly state **without** changing logical content (only with explicit authorization and verified no content diff), so normal one-file commits are safe.
2. P5-B: Introduce/complete Pydantic request/response models for `simulations` and `recovery` routes; update OpenAPI/docs accordingly; add API contract tests.
3. P5-A/C: Standardize DB session usage (`Depends(get_db)`) where appropriate or document and harden the current `SessionLocal()` pattern; add transaction/rollback tests (temp DB).
4. P5-D: Define and implement minimal recovery checkpoint persistence scope (or explicitly defer with docs/tests) consistent with `CHECKPOINT_INVENTORY_5C2.md`.
5. P5-E: Add determinism/order-independence tests for recovery policy comparison; document methodology in docs.
6. Re-run focused then broader test suites and record results before declaring Phase 5 complete.

## Out of scope for this document
- Implementing the above code changes (blocked as noted). UI (Phase 7), research (Phase 8), hardening (Phase 9), release (Phase 10) remain **not started** from a completed-P5 baseline in practice until P5 blockers are addressed.
