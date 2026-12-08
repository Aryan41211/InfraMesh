# P11-A Scientific Metric Audit

Date: 2026-12-08
Branch: `main`
Scope: audit/design only. This document audits metric semantics against current source and existing documentation. No source code was changed and no tests were rerun during this audit.

## 1. Evidence convention

| Label | Meaning |
|---|---|
| VERIFIED | Directly observed in the current source tree during this audit. |
| DOCUMENTED | Stated in an existing governance/research document but not independently re-executed here. |
| TEST PRESENT | A test file exists in the repository; this audit did not run it. |
| PARTIALLY VERIFIED | Some code path was observed, but the full documented contract is not centralized or enforced. |
| UNVERIFIED | No current repository evidence supports the claim. |

Existing reference documents audited: `docs/research/phase11/P11_E_METRIC_DEFINITIONS.md`, `docs/architecture/METRICS_AND_EXPERIMENT_CONTRACT.md`, `docs/research/RQ_REGISTRY.md`, `docs/research/external_validation.md`.

## 2. Metric-by-metric source audit

| Metric | Source of truth | Source-verified behavior | Documentation alignment | Status |
|---|---|---|---|---|
| `ServiceCurve` | `src/inframesh/metrics/service_curve.py` | Validates `availability` and `baseline_availability` in `[0,1]`; rejects unsorted constructor points; `add_point()` sorts; `availability_at()` linearly interpolates and returns the first/last point outside the sampled range; empty curve returns baseline; `duration_below_threshold()` integrates linear crossings. | `P11_E_METRIC_DEFINITIONS.md` says a point at `t=0` with baseline is prepended. The `ServiceCurve` object itself does **not** prepend that point; the `t=0` baseline is introduced by `ResilienceMetrics.compute()` and `DeficitMetrics.compute()` via `prev_t = 0.0`, `prev_a = curve.baseline_availability`. | VERIFIED with documentation precision gap |
| `ResilienceMetrics.compute()` | `src/inframesh/metrics/resilience.py` | Trapezoidal integration from `t=0` using `curve.baseline_availability` as the starting value; excludes points beyond the horizon; extends the last value to the horizon; clamps loss to non-negative; `resilience_score` is `1 - loss / (baseline * horizon)` clamped to `[0,1]`; non-positive horizon returns score `1.0`. | Matches the documented formula and zero-denominator rule. One subtlety: loss uses `self.baseline_availability` from the `ResilienceMetrics` constructor, while the starting sample uses `curve.baseline_availability`. If those differ, the result is not a single canonical baseline. | VERIFIED; canonical-baseline ambiguity |
| `DeficitMetrics.compute()` | `src/inframesh/metrics/deficit.py` | Max deficit from sampled points only; cumulative deficit by trapezoidal integration with the same `t=0` baseline start and horizon extension; average deficit clamped to `[0,1]`; zero horizon returns zero values. | Matches documented formula and zero-denominator rule. Same constructor-vs-curve baseline ambiguity as resilience. | VERIFIED; canonical-baseline ambiguity |
| `compute_t90()` | `src/inframesh/metrics/t90.py` | Threshold is `curve.baseline_availability * threshold_fraction`; returns `0.0` when no sampled point drops below threshold; detects first upward crossing after a below-threshold state; verifies dwell across overlapping linear segments; returns `None` when no recovery or insufficient horizon. Zero-duration segments do not divide by zero. | Matches documented T90 semantics, including physical repair not equated with service restoration. Dwell extension beyond the final sampled point relies on the curve's hold-last-value assumption rather than an explicit post-final-point check. | VERIFIED with boundary assumption |
| Cross-domain impact ratio | `src/inframesh/experiments/power_water/runner.py`, `generic_runner.py`, `src/inframesh/scenarios/runner.py` | Runners compute absolute `water_additional_deficit = coupled cumulative deficit - isolated cumulative deficit`, and the scenario runner computes per-port additional deficit. No centralized ratio implementation or zero-denominator guard was found. | `P11_E_METRIC_DEFINITIONS.md` defines a ratio `(coupled - isolated) / isolated` and states `N/A` when isolated deficit is zero. Current code reports the numerator only. | PARTIALLY VERIFIED; documented formula not implemented as a metric |
| Recovery metrics | `src/inframesh/recovery/scheduler.py`, `src/inframesh/experiments/power_water/policy_comparison.py` | Scheduler records makespan, downtime, and utilization in hours; policy comparison computes absolute effect sizes as `policy_metric - FIFO_metric`. | Matches `P11_E_METRIC_DEFINITIONS.md`. The documented scheduler skill-matching limitation remains; travel time is a simple distance/speed model. | VERIFIED; limitation documented |
| Monte Carlo resilience | `src/inframesh/metrics/monte_carlo.py` | Uses `trial_seed = master_seed + i`, calls a caller-supplied curve factory, applies the same resilience metric to all trials, and computes mean/std plus a normal-approximation 95% CI (`1.96 * std / sqrt(n)`). | `P11_E_METRIC_DEFINITIONS.md` describes means/CIs generally; `P11_G_SENSITIVITY_ANALYSIS.md` describes Student-t CIs for the separate `uncertainty.py` module. Two statistical implementations coexist with different CI methods. | VERIFIED; method consistency gap |
| API metric endpoints | `src/inframesh/api/routes/metrics.py`, `src/inframesh/api/schemas.py` | Build a `ServiceCurve` from typed request points and call resilience/deficit/T90. No metric version is attached to the response. | `P11_E_METRIC_DEFINITIONS.md` assumes a metric version is carried by the experiment identity; API metric computation bypasses that identity. | VERIFIED; identity gap |

## 3. Numerical and scientific validity findings

| ID | Finding | Evidence | Impact | Severity |
|---|---|---|---|---|
| M-1 | Metric versioning is not enforced at computation sites. `METRIC_VERSION` exists in `experiments/identity.py`, but `metrics/*` and `/metrics/*` do not emit it. | Source audit above. | Results computed under different metric definitions could be compared without detection. | High |
| M-2 | Two baseline values can coexist: `ResilienceMetrics.__init__` / `DeficitMetrics.__init__` and `ServiceCurve.baseline_availability`. | `resilience.py`, `deficit.py`, `service_curve.py`. | Loss and deficit may be computed against a baseline different from the curve's declared baseline. | Medium |
| M-3 | `P11_E_METRIC_DEFINITIONS.md` documents a cross-domain impact ratio, but current runners return only the absolute additional deficit. | `runner.py`, `generic_runner.py`, `scenarios/runner.py`, metric definition doc. | Documentation overstates implemented metric surface; zero-denominator `N/A` rule is therefore untested in production code. | Medium |
| M-4 | Metrics are sampled at macro-step boundaries and interpolate linearly. | `ServiceCurve` construction from `service_history`; trapezoidal integration in resilience/deficit. | Sub-macro-step outages or recoveries are smoothed; rapid transitions can bias resilience/deficit/T90. | Medium |
| M-5 | Monte Carlo uses normal-approximation CIs while the separate uncertainty module uses Student-t CIs. | `monte_carlo.py`, `P11_G_SENSITIVITY_ANALYSIS.md`. | Small-sample uncertainty can be understated if the normal approximation is applied outside its valid regime. | Medium |
| M-6 | Derived seeds are `master_seed + i`, not domain-separated hashes. | `monte_carlo.py`. | Seed reuse across experiments is possible; comparability depends on caller discipline. | Low/Medium |
| M-7 | No metric computation validates finite time values or horizon consistency across compared runs. | `service_curve.py`, `resilience.py`, `deficit.py`, `t90.py`; no comparison validator found in `src/inframesh/metrics/`. | Incompatible curves can be compared if callers do not enforce identity preconditions. | High |
| M-8 | No external physical validation of metric values exists. | `RQ_REGISTRY.md` unmet evidence; `external_validation.md`. | Metrics are scientifically defined and internally tested, but not evidence of real-world accuracy. | High (claim boundary) |

## 4. Test evidence inventory

The following test files exist in the current tree and are relevant to metric semantics. They were **not rerun** in this audit, so no pass/fail claim is made here.

- `tests/unit/test_metrics.py`
- `tests/unit/test_metrics_numerical.py`
- `tests/unit/test_resilience_metrics_independent.py`
- `tests/unit/test_recovery_metrics.py`
- `tests/unit/test_monte_carlo.py`
- `tests/unit/test_policy_comparison.py`
- `tests/unit/test_api_schemas.py`

Historical pass counts are recorded in `P11_I_ACCEPTANCE_AUDIT.md` and governance phase records. Those records are context only, not current execution proof.

## 5. Fitness assessment

| Use | Assessment | Conditions |
|---|---|---|
| Deterministic local service-curve metric computation | Suitable | Use one canonical baseline; keep macro-step and horizon fixed; record metric version manually. |
| Controlled isolated-vs-coupled power-water comparison | Suitable with constraints | Compare only runs with identical config, horizon, seed, network, disruption, and metric implementation; report absolute additional deficit until a ratio metric exists. |
| Recovery policy schedule comparison | Suitable with constraints | Declare task/resource/precedence inputs; disclose skill-matching limitation; do not infer physical service outcomes from schedule metrics alone. |
| Monte Carlo / sensitivity inference | Partially suitable | Pre-register CI method and sample size; avoid significance claims; use domain-separated seeds. |
| Publication, novelty, superiority, or real-city accuracy claims | Not supported | Requires external validation, held-out evidence, and owner/legal review; see `P11_A_EXTERNAL_BENCHMARK_VALIDATION_STRATEGY.md`. |

## 6. Minimum remediation set before stronger research claims

1. Add an explicit `metric_version` to metric results and require it in the comparison preflight.
2. Resolve baseline ambiguity by using the curve baseline as the single source for loss/deficit, or reject mismatched constructor/curve baselines.
3. Either implement the documented cross-domain impact ratio with a zero-denominator rule, or correct the documentation to state that only absolute additional deficit is produced.
4. Record macro-step, horizon, and sampling policy in every run identity.
5. Pre-register one CI method and seed derivation scheme for stochastic experiments.
6. Add tests for baseline mismatch, zero-denominator ratio behavior, and comparison rejection on metric-version drift.
