# Phase 11 — Benchmark Architecture Gap Analysis (P11-A)

**Date:** 2026-12-02  
**Branch:** `main`  
**Commit:** `d44444c`  
**Status:** Draft — implementation input  

This document audits the existing benchmark and experiment infrastructure (per Phase 11 section 2) and identifies gaps against the Phase 11 requirements. It is the basis for the prioritized implementation plan.

---

## 1. Existing infrastructure audit

### 1.1 Benchmark registry — `src/inframesh/experiments/benchmark_registry.py`

| Capability | Status | Details |
|---|---|---|
| Benchmark provenance (id, name, domain, source, license) | ✅ Implemented | 9 benchmarks: IEEE 14/30/118-bus, WNTR Net1/2/3/6, KY4 |
| License/attribution metadata | ✅ Implemented | `BenchmarkProvenance` dataclass with license fields |
| `get_benchmark`, `list_benchmarks`, `assert_license_approved` | ✅ Implemented | Registry accessors |
| Benchmark dataset files committed | ❌ Intentional | Networks loaded at runtime from installed solver packages (per ADR-002/012) |

### 1.2 Experiment configuration — `src/inframesh/experiments/power_water/config.py`

| Capability | Status | Details |
|---|---|---|
| `ExperimentConfig` dataclass (horizon, macro step, outage, repair, pump params) | ✅ Implemented | Frozen dataclass with validation |
| Default 48 h experiment (outage t=6h, repair t=30h) | ✅ Implemented | Matches documented baseline |
| CLI argument parsing | ✅ Implemented | `--horizon-hours`, `--macro-step-minutes`, `--outage-hour`, `--repair-hour`, `--seed`, `--output` |

### 1.3 Experiment runner — `src/inframesh/experiments/power_water/runner.py` + `generic_runner.py`

| Capability | Status | Details |
|---|---|---|
| Isolated vs coupled cascade modes | ✅ Implemented | Real pandapower + WNTR via coordinator |
| Generic benchmark setups (7 registered) | ✅ Implemented | `BENCHMARK_SETUPS`: ieee30-net3, ieee14-net3, ieee118-net3, ieee30-net1, ieee30-ky4, ieee118-ky4, ieee30-ky4-multi |
| Failure classification (success, non-convergence, invalid config/input, unexpected) | ✅ Implemented | `FailureCategory` enum |
| Partial-run metrics (observed interval vs intended horizon) | ✅ Implemented | `PartialRunMetrics`, `RunFailure` |
| Fresh network construction per run | ✅ Implemented | No solver-state reuse |

### 1.4 Recovery policies — `src/inframesh/recovery/policy.py` + `scheduler.py`

| Capability | Status | Details |
|---|---|---|
| FIFO policy | ✅ Implemented | First failed, first repaired |
| Shortest-duration-first policy | ✅ Implemented | Shortest repair task first |
| Criticality-first policy | ✅ Implemented | Most critical asset first |
| Dependency-aware greedy policy | ✅ Implemented | Task that unblocks most downstream assets |
| `Scheduler` with resources, skills, depot distances | ✅ Implemented | Repair-task/resource model |
| `POST /recovery/schedule` and `POST /recovery/compare` API endpoints | ✅ Implemented | Single-policy and multi-policy comparison |

### 1.5 Metrics — `src/inframesh/metrics/`

| Capability | Status | Details |
|---|---|---|
| Resilience (area under curve, score [0,1]) | ✅ Implemented | `ResilienceMetrics`, trapezoidal integration |
| Deficit (max, average, cumulative service-seconds) | ✅ Implemented | `DeficitMetrics` |
| T90 recovery time with dwell | ✅ Implemented | `compute_t90`, None if not recovered |
| Service curve (`ServiceCurve`, `ServiceCurvePoint`) | ✅ Implemented | Availability over simulation time |
| Monte Carlo resilience (`MonteCarloResilience`) | ✅ Implemented | Mean, std, 95% CI |

### 1.6 Sensitivity & uncertainty — `src/inframesh/experiments/power_water/`

| Capability | Status | Details |
|---|---|---|
| OAT sensitivity analysis (5 parameters) | ✅ Implemented | `sensitivity.py`, `PARAMETER_SPECS` |
| Monte Carlo uncertainty quantification (2 parameters) | ✅ Implemented | `uncertainty.py`, Student-t CI, binomial CI |
| Parameter interaction (2×2 factorial) | ✅ Implemented | `interaction.py` |

### 1.7 Provenance — `src/inframesh/experiments/reproducibility.py`

| Capability | Status | Details |
|---|---|---|
| `build_provenance()` (git_sha, config_hash, rerun command, package versions) | ✅ Implemented | `schema_version: 1` |
| `working_tree_dirty()`, `current_git_sha()` | ✅ Implemented | Git probes |
| `write_provenance()`, `write_dependency_lock_snapshot()` | ✅ Implemented | Standalone artefact writing |

### 1.8 CLI — `src/inframesh/experiments/power_water/cli.py`

| Capability | Status | Details |
|---|---|---|
| `_build_rerun_command(args)` (effective parsed args) | ✅ Implemented | Phase 8 fix |
| Artefact writing (`experiment_report.json`, service curves, `provenance.json`) | ✅ Implemented | Gitignored `outputs/` |

---

## 2. Gap analysis vs Phase 11 requirements

### Category A: Baseline scenarios (section 2.A)

| Required scenario | Existing coverage | Gap |
|---|---|---|
| No-disruption control | ❌ Missing | No scenario that runs all domains operational with no disruption events |
| Single-domain disruption | ❌ Missing | Only power→water coupled exists; no isolated single-domain runs |
| Cross-domain disruption | ✅ Partial | Power→water cascade exists (runner isolated vs coupled) |
| Multi-asset disruption | ❌ Missing | No scenario with simultaneous multi-asset failures |
| Cascading failure scenario | ❌ Missing | No sequential multi-domain disruption scenario |
| Recovery-enabled scenario | ⚠️ Partial | Recovery policy comparison exists (`recovery.py`) but is NOT integrated with simulation runs; no end-to-end recovery-enabled simulation scenario |

### Category B: Recovery policy comparisons (section 2.B)

| Policy | Implemented | Operational | Notes |
|---|---|---|---|
| FIFO | ✅ Yes | ✅ Yes | `FIFOPolicy` |
| Shortest-duration-first | ✅ Yes | ✅ Yes | `ShortestDurationPolicy` |
| Criticality-first | ✅ Yes | ✅ Yes | `CriticalityFirstPolicy` |
| Dependency-aware | ✅ Yes | ✅ Yes | `DependencyAwarePolicy` |

All four policies exist and are operational. No new policy needs to be implemented. Gap: no controlled experiment harness that runs all four policies on identical initial state / disruption / resource constraints with experiment identity.

### Category C: Sensitivity experiments (section 2.C)

| Sensitivity axis | Existing coverage | Gap |
|---|---|---|
| Repair-resource availability | ❌ Missing | Sensitivity covers timing/efficiency/power factor, not crew count |
| Initial disruption severity | ✅ Partial | Outage time/duration covered in OAT |
| Dependency strength | ❌ Missing | No parameter for dependency strength / partial dependency |
| Network topology | ✅ Partial | 7 benchmark setups cover topology generalization |
| Recovery prioritization | ✅ Partial | Policy comparison covers this indirectly |
| Simulation horizon | ❌ Missing | Fixed 48 h default; no horizon sensitivity |

### Section 3: Experimental comparability (identity)

| Required identity field | Existing coverage | Gap |
|---|---|---|
| Benchmark ID | ⚠️ Partial | `setup`/`benchmark` referenced but not a formal identity field |
| Scenario ID | ❌ Missing | No scenario identifier |
| Policy ID | ⚠️ Partial | `PolicyType` exists but not in experiment identity |
| Configuration hash | ✅ Yes | `config_hash` in provenance |
| Code revision | ✅ Yes | `git_sha` in provenance |
| Random seed | ✅ Yes | `seed` in config |
| Simulation horizon | ✅ Yes | `horizon_seconds` in config |
| Metric version | ❌ Missing | No metric version field |
| Start/completion timestamps | ⚠️ Partial | `generated_at_utc` only; no start/completion pair |
| Execution status | ❌ Missing | No status field (running/completed/failed) |
| Artifact hashes | ❌ Missing | No artifact content hashes |

### Section 4: Metric documentation

| Requirement | Existing coverage | Gap |
|---|---|---|
| Mathematical definition | ⚠️ Partial | Code implements metrics; no separate mathematical documentation |
| Units | ⚠️ Partial | Implicit in code; not documented per metric |
| Input data | ⚠️ Partial | Implicit; not documented |
| Aggregation method | ⚠️ Partial | Implicit (trapezoidal); not documented |
| Missing-value handling | ❌ Missing | Not documented |
| Zero-denominator handling | ⚠️ Partial | Code guards exist (horizon <= 0, max_loss <= 0); not documented |
| Numerical limitations | ⚠️ Partial | Documented in Phase 8 reproducibility (1e-4 tolerance, float64 epsilon); not per-metric |

### Section 6: Statistical evaluation

| Requirement | Existing coverage | Gap |
|---|---|---|
| Multiple documented seeds | ⚠️ Partial | Master seed with derived per-trial seeds in UQ; OAT uses single seed 42 |
| Mean, std, confidence intervals | ✅ Yes | UQ module provides these |
| Deterministic vs stochastic distinction | ⚠️ Partial | Documented in UQ; not formalized |
| Effect sizes | ❌ Missing | Not computed for policy comparisons |
| Sample size documentation | ⚠️ Partial | UQ documents n_trials; OAT does not |

---

## 3. Prioritized implementation plan (P11-A output)

The following work packages are derived from the gap analysis, ordered by dependency. Each maps to a Phase 11 sub-phase (P11-B through P11-F).

| WP | Phase | Deliverable | Depends on |
|---|---|---|---|
| WP-1 | P11-B | Experiment identity schema (benchmark ID, scenario ID, policy ID, metric version, timestamps, status, artifact hashes) | — |
| WP-2 | P11-B | Provenance extension: start/completion timestamps, execution status, artifact hashes | WP-1 |
| WP-3 | P11-C | No-disruption control scenario | WP-1 |
| WP-4 | P11-C | Single-domain disruption scenario (power-only, water-only) | WP-1 |
| WP-5 | P11-C | Multi-asset disruption scenario | WP-1 |
| WP-6 | P11-C | Cascading failure scenario (sequential multi-domain) | WP-1 |
| WP-7 | P11-C | Recovery-enabled simulation scenario (integrate scheduler + coordinator) | WP-1 |
| WP-8 | P11-D | Controlled policy comparison harness (identical config, experiment identity) | WP-1, WP-7 |
| WP-9 | P11-E | Metric documentation (math def, units, zero-denominator, numerical limits) | — |
| WP-10 | P11-E | Metric unit/numerical tests | WP-9 |
| WP-11 | P11-F | Sensitivity: repair-resource availability | WP-1 |
| WP-12 | P11-F | Sensitivity: dependency strength | WP-1 |
| WP-13 | P11-F | Sensitivity: simulation horizon | WP-1 |
| WP-14 | P11-F | Statistical evaluation: effect sizes, multiple seeds | WP-1 |

### Immediate next step

Proceed to P11-B (WP-1/WP-2): experiment identity and provenance integrity. This is the foundation for all controlled comparisons (section 3) and must be complete before any scenario execution (P11-C).

### Assumptions

- All new scenarios reuse the existing `SimulationCoordinator`, adapters, and metrics modules; no new solver infrastructure.
- New scenario code lives in `src/inframesh/experiments/power_water/` alongside existing `runner.py`/`generic_runner.py`.
- All generated artefacts remain in gitignored `outputs/`; only source, tests, and documentation are committed.
- The one-file-one-commit Git workflow is followed for every change.
