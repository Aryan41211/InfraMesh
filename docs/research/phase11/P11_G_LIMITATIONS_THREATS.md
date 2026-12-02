# Phase 11 — Research Limitations and Threats to Validity

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft  
**Classification:** Local research-engineering limitations, not external validation  

This document discloses the limitations and threats to validity of Phase 11
benchmark experiments. These limitations bound the interpretation of all
results; they are not weaknesses to be hidden but essential context for
scientific defensibility.

---

## 1. Benchmark and Data Limitations

### 1.1 Synthetic / Public Networks Only

All benchmarks are synthetic or public-network fixtures (IEEE 14/30/118-bus
power cases, WNTR Net1/2/3/6/KY4 water networks). None are calibrated to
any real city's infrastructure. **Never describe a synthetic benchmark as a
calibrated real city.**

- IEEE 30-bus line `max_i_ka` values are placeholders (99999.0), so thermal
  loading is not physically meaningful.
- WNTR Net3 has node-10 sub-atmospheric head (structural pump-suction
  behavior), not a demand-driven deficit.

### 1.2 No Real Utility Data

No real Pune utility infrastructure dataset, SCADA/OT data, or exact
critical-asset disclosure is included. OSM geography, benchmark networks,
and synthetic assets remain separate provenance layers (ADR-002).

---

## 2. Validity Threats

### 2.1 Construct Validity

**Threat:** Metrics may not capture the construct they claim to measure.

**Mitigation:**
- Each metric mathematically documented (P11_E_METRIC_DEFINITIONS.md).
- Physical repair completion distinguished from verified service restoration.
- T90 = None when service does not recover; never silently assigned.
- Numerical behavior tested (test_metrics_numerical.py, 24 tests).

**Residual risk:** Trapezoidal integration assumes linear availability
change between macro-step samples; rapid within-step changes not captured.

### 2.2 Internal Validity

**Threat:** Confounding variables may bias policy comparisons.

**Mitigation:**
- Experiment identity enforces identical conditions (P11-B).
- Fresh task/resource copies per policy run (no cross-contamination).
- Config hash detects any configuration deviation.
- Deviations recorded explicitly; different configurations never compared.

**Residual risk:** Recovery scheduler does not match task
`required_skill` to resource skill (documented pre-existing limitation).

### 2.3 External Validity

**Threat:** Results may not generalize beyond tested benchmarks.

**Mitigation:**
- Benchmark generalization documented (IEEE 14/30/118-bus, WNTR Net3/KY4).
- No claim of external validation without independent evidence.
- Results bounded to tested configurations only.

**Residual risk:** KY4 48 h runs are solver-infeasible (Phase 8 precedent);
bounded horizons used where needed. Results may not generalize to networks
not tested.

### 2.4 Conclusion Validity

**Threat:** Statistical conclusions may be unsupported.

**Mitigation:**
- No statistical significance invented; findings descriptive only.
- Multiple documented seeds for stochastic experiments.
- Mean, standard deviation, confidence intervals reported where justified.
- Sample sizes and limitations documented.
- Statistical tests avoided when assumptions not satisfied.

**Residual risk:** Small sample sizes limit CI precision; CIs are
descriptive and unconstrained.

### 2.5 Numerical Validity

**Threat:** Floating-point variation may undermine reproducibility claims.

**Mitigation:**
- Documented 1e-4 tolerance for derived metrics.
- Manifest hash may vary at float64 epsilon (~1e-16); not presented as
  nondeterminism.
- Bit-exact reproducibility not claimed.

**Residual risk:** Different solver versions may produce different results.

---

## 3. What Is Not Claimed

Per project governance and Phase 11 rules:

| Claim | Status |
|-------|--------|
| Publication readiness | Not claimed |
| Peer-reviewed novelty | Not claimed |
| Superiority over other methods | Not claimed |
| External validation | Not claimed |
| Real-city calibration | Not claimed |
| Physical accuracy | Not claimed |
| SCADA/OT integration | Not in scope |
| ML / live telemetry | Not in scope (ADR-010) |
| Microservices / containers | Not in scope (ADR-003) |

---

## 4. Documented Assumptions

All scientific assumptions are explicit:

| Assumption | Where Documented |
|------------|-----------------|
| Binary ON/OFF pump coupling | experiments/power_water/recovery.py, sensitivity_matrix.py |
| Linear interpolation between service curve samples | metrics/service_curve.py |
| Trapezoidal integration for resilience/deficit | metrics/resilience.py, metrics/deficit.py |
| Availability defaults to 1.0 when absent from history | metrics/service_curve.py |
| Deterministic scheduler (no wall-clock) | recovery/scheduler.py |
| Uniform sampling for UQ (not calibrated distributions) | experiments/power_water/uncertainty.py |
| Benchmarks uncalibrated feasibility fixtures | benchmark_registry.py, P11_G_BENCHMARK_CATALOGUE.md |

---

## 5. Threat-to-Validity Matrix

| Threat Type | Specific Threat | Severity | Mitigation Status |
|-------------|----------------|----------|-------------------|
| Construct | Metric definition mismatch | Medium | Documented + tested |
| Internal | Confounding in comparisons | Low | Experiment identity enforced |
| External | Non-generalizable results | Medium | Bounded to tested configs |
| Conclusion | Unsupported statistics | Low | Descriptive only, no significance |
| Numerical | Float64 variation | Low | 1e-4 tolerance documented |
| Construct | Repair ≠ restoration | Low | Distinction maintained |

---

## 6. How to Interpret Results

When reading Phase 11 experiment outputs:

1. Check `execution_status` — failed runs report errors, never zero service.
2. Check `config_hash` — comparisons valid only under identical config hash.
3. Check T90 — None means not recovered within horizon, not "instant recovery."
4. Check metric version — different versions may not be comparable.
5. Remember: all benchmarks are synthetic, uncalibrated fixtures.
6. Remember: no claim of novelty, superiority, or external validation.
