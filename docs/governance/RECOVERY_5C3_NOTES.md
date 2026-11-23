# Recovery & Policy Notes (Phase 5C-3, verified)

Date: 2026-04-15 (local). Branch: `main`.

## 5C-3 critical issue A — downtime semantics (implemented)
- `inframesh.recovery.metrics` now distinguishes:
  - Failure timestamp, physical repair completion, verified service restoration timestamp (only when `service_restored=True` with explicit timestamp).
  - Physical repair duration = sum of `physical_completion - failure` (per measurement) in seconds.
  - Verified service restoration duration = sum of `(service_restoration - failure)` for verified tasks only (and only if within horizon).
  - Total service downtime = verified downtime + unresolved/censored downtime (censored at observation horizon: `max(0, horizon - failure_time)`). No restoration timestamp invented.
  - Unresolved/censored: tasks without verified restoration evidence by horizon are listed in `unresolved_restorations` / `censored_task_count`; `unresolved_downtime_seconds` recorded explicitly.
- `RecoveryMetrics` fields (current): `horizon_seconds, physical_repair_seconds, verified_service_restoration_seconds, total_service_downtime_seconds, unresolved_downtime_seconds, verified_restorations, unresolved_restorations, censored_task_count, double_counted_tasks`.
- Unit: seconds (simulation time). `repair_hours_to_seconds` helper unchanged.
- Tests updated in `tests/unit/test_recovery_metrics.py`; focused run passed (6 passed).

## Critical issue B — recovery-policy comparison reproducibility (current behavior)
- `experiments.power_water.recovery.compare_recovery_policies()` builds a fixed scenario (`_build_power_water_scenario`) and for each policy creates fresh `Scheduler` + deep copies of tasks/resources via `to_dict()/from_dict()` (see implementation). This gives independent initial state per policy in that flow.
- Policies compared: FIFO, shortest duration, criticality-first, dependency-aware (existing implementations). Selection tie-breakers are task-id based in existing code (FIFO by failure time then task_id; others have deterministic secondary ordering).
- Reported outputs include makespan, downtime (from scheduler results), utilization, and schedules. Any “superiority” claims must be tied to equal-input runs and metric definitions above.
- Historical comparisons from earlier phases must not be treated as current benchmark evidence without re-running under the same methodology.

## Known limitations / follow-ups
- `src/infraMesh/recovery/*` (if present as a parallel tree copy) may not be updated in this repo snapshot; canonical code is `src/inframesh/recovery/*`.
- Broader integration tests for “dependency-blocked restoration prevents marking restored” beyond existing eligibility tests were not added in this pass (focus was metrics semantics + existing policy comparison tests). 5C-3 acceptance items around full integration verification should be completed with targeted tests if required before closing Phase 5C fully.
- Determinism claims for policy comparison rely on current implementation; add explicit order-independence tests if not already present in the suite (not done here).
