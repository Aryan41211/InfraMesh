# Metrics and experiment contract (Phase 6)

Date: 2026-11-24. Status: verified against the current `src/inframesh/`
tree. This document defines the meanings already implemented in code; it does
not introduce new numeric behavior. All times and durations are **simulation
seconds** unless a helper name explicitly says hours. Wall-clock time is never
used as a simulation measurement.

## 1. Metric inventory and definitions

| Producer | Inputs | Output and units | Aggregation / horizon behavior | Missing and edge cases |
|---|---|---|---|---|
| `metrics.service_curve.ServiceCurve` | `service_id`, time-ordered `(simulation_time, availability)` points, `baseline_availability` | Availability is dimensionless in `[0, 1]`; points in simulation seconds | Linear interpolation between points; before first point uses first point; after last point holds last value | Availability outside `[0, 1]`, baseline outside `[0, 1]`, or unsorted points raise `ValueError`; empty curve returns baseline and zero duration below threshold |
| `metrics.resilience.ResilienceMetrics.compute` | `ServiceCurve`, `horizon_seconds`, optional baseline | `total_service_loss` in service-seconds; `average_availability` dimensionless; `min_availability` dimensionless; `resilience_score` property dimensionless `[0, 1]`. The legacy field `resilience_integral` stores the normalized score, not service-seconds | Trapezoidal integral from t=0 with baseline, extended from the last point to the horizon at that point's value; loss is clamped to non-negative | Non-positive horizon returns a zero integral/loss and score 1.0; empty curve means constant baseline |
| `metrics.deficit.DeficitMetrics.compute` | `ServiceCurve`, `horizon_seconds`, baseline | `cumulative_deficit` in service-seconds; `max_deficit` and `average_deficit` dimensionless | Trapezoidal integration of `baseline - availability`, clamped at zero; extended to horizon | Non-positive horizon returns zeros; empty curve uses baseline for max deficit |
| `metrics.t90.compute_t90` | `ServiceCurve`, threshold fraction (default 0.9), dwell seconds, optional horizon | `t90_seconds` in simulation seconds or `None`; `recovered` boolean | First upward crossing after dropping below the threshold, followed by a continuous dwell at or above the threshold; horizon truncates candidate recoveries | Never below threshold → 0.0 (already recovered); no qualifying crossing or insufficient dwell → `None` (not recovered), never an invented time |
| `recovery.metrics.compute_recovery_metrics` | `RecoveryMeasurement` records with failure, physical completion, optional verified service restoration, plus horizon | All durations in simulation seconds: `physical_repair_seconds`, `verified_service_restoration_seconds`, `total_service_downtime_seconds`, `unresolved_downtime_seconds`; counts and task ID lists | Verified downtime = restoration − failure; unverified or beyond-horizon restoration = `max(0, horizon − failure)` and is censored; totals are additive once per task and rounded to microsecond precision | Negative failure/horizon, physical completion before failure, verified restoration without timestamp, or restoration before physical completion raise `ValueError`; `double_counted_tasks` remains empty by construction |
| `metrics.monte_carlo.MonteCarloResilience` | Curve factory receiving derived integer seeds, horizon, baseline, trial count | Means, sample standard deviations and two-sided 95% normal-approximation CIs for score, loss and integral | Trial seeds are `seed + i`; identical inputs reproduce the same aggregate | Non-positive trials/horizon or baseline outside `[0, 1]` raise `ValueError`; one trial has zero standard deviation and a degenerate CI |
| `metrics.sensitivity.SensitivityAnalyzer` | Metric function, base parameters, fractional perturbation | Absolute and normalized one-at-a-time sensitivity; `sensitivity_hash()` for traceability | Each parameter is perturbed individually; zero values use an absolute small change | Zero parameter change gives `None` sensitivity; zero base value or base metric gives `None` normalized sensitivity |

### 1.1 Repair versus verified restoration

Physical repair completion is **not** service restoration. A service is
counted as restored only when a `RecoveryMeasurement` has both
`service_restored=True` and an explicit `service_restoration_seconds` at or
after physical completion. If that timestamp is beyond the observation
horizon, the task remains censored/unresolved and contributes downtime only
up to the horizon. This separation is mandatory in API payloads, experiment
reports and UI labels.

### 1.2 Cross-domain and cascade measurements

Service curves are per service/port. Cascading impact is reported as a
**difference between two full experiment modes** (isolated and coupled) using
the same configured horizon and service definitions, for example additional
water deficit and water resilience loss. It is not summed into recovery
downtime: the two quantities answer different questions. Cross-domain
comparison is valid only when both modes use the same horizon, macro step,
baseline and seed. Partial runs report their observed interval and
`unobserved_seconds` separately and must not be compared with full-horizon
metrics as if they were equivalent.

## 2. Experiment provenance contract

`inframesh.experiments.reproducibility.build_provenance()` produces the
shared schema (version 1). Both `python -m inframesh.experiments.power_water.cli`
and its `uncertainty` subcommand write it into the report and into a standalone
`provenance.json` beside the report. The dependency lock snapshot is copied
when a repository lock/requirements file exists; no file is invented.

```json
{
  "schema_version": 1,
  "generated_at_utc": "...+00:00",
  "git_sha": "40-hex commit or null when unavailable",
  "working_tree_dirty": "boolean or null when unavailable",
  "config_hash": "sha256 of canonical {config, inputs}",
  "rerun": {"command": "...", "entry_point": "..."},
  "runtime": {
    "python": "...",
    "platform": "...",
    "environment": {"PYTHONHASHSEED": "...", "INFRAMESH_DATABASE_URL": "..."},
    "packages": {"numpy": "...", "scipy": "...", "pandapower": "...", "wntr": "...", "sqlalchemy": "..."}
  },
  "source_dataset_hashes": {}
}
```

- `config_hash` uses sorted-key, compact JSON so dictionary insertion order
  does not change it. It covers the effective config and declared input IDs;
  it is a traceability identifier, not a proof that all source code is pinned.
- `git_sha` and `working_tree_dirty` are recorded from the checkout when Git
  is available; otherwise they are `null`. A dirty checkout is explicitly
  marked and must not be presented as a reproducible release artefact.
- `generated_at_utc` is provenance metadata only; it is **not** part of the
  config hash or simulation time.
- `source_dataset_hashes` is deliberately empty where no external dataset is
  consumed. Benchmark results remain synthetic/benchmark results, not
  calibrated real-city validation.
- The rerun command is a textual instruction, not an executable guarantee;
  environment variables and installed versions must be checked alongside it.
  For the standard power-water CLI it is built from the parsed arguments, so a
  bounded/custom run records the effective horizon, steps, outage, repair,
  seed and output path rather than the default 48 h command.

## 3. Reproducibility and reporting rules

- Numerical equivalence, not bitwise identity, is the documented bar for the
  existing power-water experiment; the historical test tolerance is `1e-4`.
- Monte Carlo runs record master seed and trial count. Per-trial seeds are
  derived deterministically and trial outcomes are retained in the report.
- Software verification, benchmark verification, reproducibility checks and
  external validation are distinct categories. This repository currently has
  evidence only for the first three in limited scopes; external validation is
  not claimed.
- No superiority, novelty, calibrated-city or real-utility claim is supported
  by these artefacts.

## 4. Verification evidence

- `python -m pytest tests/unit/test_experiment_provenance.py -q` → 9 passed.
- `python -m pytest tests/unit/test_recovery_metrics.py -q` → 10 passed.
- The stale-name sweep found no active use of `time_to_restore`,
  `restoration_time` or `restored_at` in `src/inframesh` or `frontend`; these
  names must not be reintroduced for verified service restoration.
- Phase 8 bounded rerun evidence and its limitations are recorded in
  `docs/research/PHASE8_REPRODUCIBILITY_2026_11_24.md`.
