# Phase 11 — Research Methodology Document

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft  
**Classification:** Local research-engineering methodology, not external validation  

This document describes the research methodology for Phase 11 of InfraMesh,
establishing the testbed as a reproducible, scientifically defensible
research platform for studying cascading failures, cross-domain
infrastructure dependencies, service degradation, and recovery strategies.

The objective is to establish trustworthy experimental evidence, not to
manufacture impressive results. No hypothesis is assumed true.

---

## 1. Research Questions

Five research questions (RQ1–RQ5) guide the benchmark experiments. Each is
registered with hypothesis, independent/dependent/controlled variables,
required scenarios, evaluation metrics, and evidence criteria.

| RQ | Question |
|----|----------|
| RQ1 | How do interdependent electricity, water, and transport networks amplify infrastructure disruptions? |
| RQ2 | Which dependency structures contribute most to cascading service degradation? |
| RQ3 | How do different recovery allocation policies affect service restoration and cumulative service loss? |
| RQ4 | Under what network and resource conditions does dependency-aware recovery outperform simpler policies? |
| RQ5 | How sensitive are the results to disruption severity, dependency strength, available repair resources, and simulation parameters? |

Full registration: `docs/research/phase11/P11_A_RQ_MATRIX.md`

---

## 2. Experimental Design

### 2.1 Controlled Comparability

Every policy comparison uses identical:
- Initial network state
- Disruption scenario / failure set
- Repair-resource constraints
- Simulation horizon
- Dependency configuration
- Metric definitions
- Random seed (where stochastic)

Deviations are recorded explicitly. Results under different configurations
are never compared as controlled experiments.

### 2.2 Experiment Identity

Each run records a machine-readable `ExperimentIdentity` containing:
- Benchmark ID, scenario ID, policy ID
- Configuration hash, code revision (Git SHA), random seed
- Simulation horizon, metric version
- Start and completion timestamps
- Execution status (running/completed/failed)
- Artifact content hashes (SHA-256)

Implemented in `src/inframesh/experiments/identity.py` and embedded in
provenance via `src/inframesh/experiments/reproducibility.py`.

### 2.3 Benchmark Scenarios

Six scenario types (Category A, Phase 11 section 2):

| Scenario | Purpose |
|----------|---------|
| No-disruption control | Baseline: no loss, all domains operational |
| Single-domain power | Isolate power-domain degradation |
| Single-domain water | Isolate water-domain degradation |
| Multi-asset disruption | Simultaneous multi-domain failures |
| Cascading failure | Sequential multi-domain disruptions |
| Recovery-enabled | Recovery scheduler integrated with simulation |

Implemented in `src/inframesh/experiments/power_water/scenarios.py`.

### 2.4 Recovery Policies

Four existing policies compared (Category B). No new policy implemented:

| Policy | Description |
|--------|-------------|
| FIFO | First failed, first repaired |
| Shortest-duration | Shortest repair task first |
| Criticality-first | Most critical asset first |
| Dependency-aware | Task unblocking most downstream assets first |

Implemented in `src/inframesh/recovery/policy.py`. Comparison harness in
`src/inframesh/experiments/power_water/policy_comparison.py`.

### 2.5 Sensitivity Experiments

Bounded one-at-a-time matrices (Category C), avoiding combinatorial
explosion:

| Axis | Values |
|------|--------|
| Simulation horizon | 12 h, 24 h, 48 h |
| Repair-resource availability | 1, 2, 4 crews |
| Dependency strength | Bounded: isolated (0.0) vs coupled (1.0) |

Implemented in `src/inframesh/experiments/power_water/sensitivity_matrix.py`.

Existing sensitivity/uncertainty (P6/P8): outage time, repair time,
pump efficiency, motor efficiency, power factor; Monte Carlo UQ.

---

## 3. Metrics

### 3.1 Metric Definitions

Each metric documented with mathematical definition, units, input data,
aggregation method, simulation time interpretation, missing-value
handling, zero-denominator handling, and numerical limitations:

| Metric | Definition | File |
|--------|-----------|------|
| Service curve | Availability over time | `metrics/service_curve.py` |
| Resilience score | Area under resilience curve [0,1] | `metrics/resilience.py` |
| Deficit (max/avg/cumulative) | Shortfall from baseline | `metrics/deficit.py` |
| T90 recovery time | Time to 90% baseline + dwell | `metrics/t90.py` |
| Cross-domain impact ratio | Coupled vs isolated deficit | Runners |
| Recovery metrics | Makespan, downtime, utilization | `recovery/scheduler.py` |

Full documentation: `docs/research/phase11/P11_E_METRIC_DEFINITIONS.md`

### 3.2 Physical Repair vs Verified Service Restoration

Maintained throughout: physical repair completion is not equated with
verified service restoration. A repaired asset may remain without service
because a supplier, coupling condition, or input port is still missing.

T90 = None when service does not recover within the horizon; never
silently assigned a restoration time.

---

## 4. Reproducibility

### 4.1 Provenance

Every run produces `provenance.json` containing:
- Git SHA, working tree dirty flag
- Configuration hash (SHA-256 of config + inputs)
- Rerun command (effective parsed arguments)
- Runtime environment (Python, platform, package versions)
- Experiment identity (embedded)

Implemented in `src/inframesh/experiments/reproducibility.py`.

### 4.2 Artefact Preservation

Generated artefacts are written to gitignored `outputs/` directories.
Each run uses its own output directory; historical artefacts are never
overwritten. Artefact content hashes (SHA-256) recorded for traceability.

### 4.3 Numerical Reproducibility

Bit-exact reproducibility is not guaranteed at float64 epsilon (~1e-16)
due to WNTR solver floating-point accumulation. Derived metrics are
reproducible within a documented 1e-4 tolerance (Phase 8 boundary).

---

## 5. Statistical Evaluation

### 5.1 Stochastic Experiments

Where stochastic behavior exists:
- Multiple documented seeds
- Per-trial seeds derived from a master seed
- Mean, standard deviation, confidence intervals reported
- Sample sizes documented

### 5.2 Deterministic vs Stochastic

Deterministic outputs (solver-backed scenario runs) distinguished from
stochastic outcomes (Monte Carlo UQ). Statistical tests avoided when
assumptions not satisfied. Effect sizes quantified for policy
comparisons (vs FIFO baseline).

No statistical significance invented; findings are descriptive only.

---

## 6. Limitations and Threats to Validity

Documented explicitly:

- All benchmarks are synthetic/public-network fixtures (IEEE power cases,
  WNTR water networks); none calibrated to any real city.
- No claim of external validation, novelty, superiority, or physical
  accuracy.
- KY4 48 h runs solver-infeasible (documented Phase 8 precedent).
- Recovery scheduler does not match task `required_skill` to resource
  skill (pre-existing limitation).
- Numerical reproducibility within 1e-4 tolerance; manifest hash may vary
  at float64 epsilon.
- Statistical findings descriptive; no significance claims.

Full limitations: `docs/research/phase11/P11_A_RQ_MATRIX.md` (limitations
column), `P11_E_METRIC_DEFINITIONS.md` (Limitations section).

---

## 7. Evidence Conventions

- **Observation**: directly recorded solver/run artifact.
- **Derived metric**: statistic computed from observations.
- **Statistical finding**: descriptive statistic or CI; not significance.
- **Solver failure**: incomplete run, reported separately, never as zero
  service.
- **Model assumption**: structural modeling choice; not a physical claim.
- **Not evaluated**: no repo evidence.

Full conventions: `docs/research/RQ_REGISTRY.md`.

---

## 8. What Is Not Claimed

Per project governance and Phase 11 rules:

- No publication readiness, peer-reviewed novelty, or superiority claim.
- No external validation without independent evidence.
- No real-city calibration; benchmarks are uncalibrated feasibility
  fixtures only.
- No SCADA/OT integration, control action, or sensitive infrastructure
  disclosure.
- No ML, live telemetry, microservices, or additional infrastructure.
