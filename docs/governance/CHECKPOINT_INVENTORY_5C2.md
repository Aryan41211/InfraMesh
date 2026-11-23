# Checkpoint Inventory & Notes (Phase 5C-2, verified)

Date: 2026-04-15 (local). Branch: `main`. Verified HEAD before changes: `2169ea8` (pushed to `origin/main`).

## Scope verified (inspected)
- `src/inframesh/simulation/coordinator.py` (`checkpoint`, `restore_from_checkpoint`, run/resume flow)
- `src/inframesh/adapters/base.py` (`checkpoint`/`restore_from_checkpoint` contracts)
- `src/inframesh/adapters/power/power_adapter.py`
- `src/inframesh/adapters/water/water_adapter.py`
- `src/inframesh/simulation/run_manifest.py` (manifest structure; separate from in-memory checkpoint)
- Tests: `tests/unit/test_coordinator_checkpoint_events.py`, `tests/unit/test_power_adapter_checkpoint.py`, `tests/test_persistence_restart.py`

## Coordinator checkpoint (current, as implemented)
Produced by `SimulationCoordinator.checkpoint()` and restored by `restore_from_checkpoint()`:
- `clock` (authoritative microsecond clock record via `SimulationClock.checkpoint()` / `from_checkpoint()`) plus legacy fallback from `simulation_time`
- `event_queue` serialized via `EventQueue.to_dict()` / `from_dict()`
- `event_records` (list of dicts), `executed_event_ids`, `scheduled_event_ids`, `internal_event_ids`, `event_counter`
- `dependency_state_dirty`
- `port_availability` (mapping `PortId.value -> float`)
- `adapters_called`, `events_processed`
- `dependency_evaluations` (reconstructed from dicts), `pending_changes` (restored with `PortId` conversion)
- `coupling_evaluations`, `service_history`, `unconsumed_coupling_conditions`
- `condition_application_results`, `coupling_status_records`
- `adapter_checkpoints` (per-adapter `checkpoint()` payloads, restored via `restore_from_checkpoint()` when present)
- `status`, `last_error`
- Resume path: `run(resume_from_checkpoint=True)` preserves in-memory `port_availability`/propagation history rather than reinitializing; event stream restored to avoid duplicate/missing events per tests.

## Adapter checkpoint (current)
- `BaseAdapter`: default empty checkpoint and no-op restore; tracks `_simulation_time`, `_timestep`, consumed/apply result tracking (reset per step logic in base).
- `PowerAdapter`: checkpoints `simulation_time`, `timestep`, `line_in_service`, `service_availability`, `supports_stepping`; restore validates required keys, rejects unknown line indices, re-applies `in_service` to loaded pandapower net when present.
- `WaterAdapter`: checkpoints `simulation_time`, `timestep`, `tank_levels`, `pump_states`, `link_overrides`, `pump_overrides`, `service_availability`; restore backfills legacy link overrides into `PumpOverrideRegistry`.

## Not the same as persistence
- `RunManifest` is a post-run/report artifact (hashable manifest). It is not the same object as an in-memory simulation checkpoint used for mid-run resume.
- DB persistence (`SimulationRun`, repo) stores run manifest/results metadata across API restarts (see `test_persistence_restart.py`); checkpoint files/checkpoint blobs are separate concerns unless explicitly added later.

## Gaps / risks observed (to address in 5C-2)
- No explicit checkpoint **schema version** field in coordinator checkpoint payloads; adapters have their own implicit shapes. Unversioned loads risk silent incompatibility.
- Coordinator restore validates only a small set of required keys (`simulation_time`, `port_availability`, `status`) in current code path; many other fields tolerated as missing/defaulted. This is flexible but can mask corrupted/incomplete checkpoints.
- Recovery scheduler/repair task/resource assignment state is not represented in coordinator checkpoint today (if those live outside coordinator/adapters, they are not captured). 5C-2 must inventory and decide: what is in scope to persist/restore for “documented resume behavior”.
- Deterministic resume claims must be justified by what state is preserved (event queue, executed ids, records ordering, adapter internal mutable state). Existing tests cover event-stream resume determinism in a focused case; broader restart-from-persisted-artifact tests may be needed.
- “Restart the process/application”: current resume is in-process via checkpoint dict objects in tests; 5C-2 should clarify whether checkpoints are persisted to disk/DB in this repo today and what tests are feasible in-process vs persisted form.

## 5C-2 acceptance focus (from prompt)
- Complete state inventory for documented resume behavior; distinguish persistent domain state vs transient runtime objects.
- Explicit checkpoint schema versioning + safe load/validate + clear handling of unsupported/malformed.
- Restoration correctness (clock, event queue, ordering, no dup/loss, resource/scheduler state as applicable, reject invalid).
- Isolated restart tests comparing uninterrupted vs checkpoint+restore+continue (where deterministic guarantee claimed) with clear evidence of limits.
- Failure handling tests (corrupted/missing fields/unsupported version/invalid refs/etc., fail safely).
