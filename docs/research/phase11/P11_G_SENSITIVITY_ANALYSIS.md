# Phase 11 — Sensitivity Analysis Report

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft  
**Classification:** Local research-engineering report, not external validation  

This report documents the sensitivity analysis framework for Phase 11,
investigating the effect of simulation parameters on benchmark results.
All sensitivity matrices are bounded one-at-a-time designs (each axis
varied independently while others held at baseline) to avoid combinatorial
explosion.

Source of truth: `src/inframesh/experiments/power_water/sensitivity_matrix.py`

---

## 1. Sensitivity Axes

### 1.1 Simulation Horizon

Varied: 12 h, 24 h, 48 h  
Held constant: outage time, repair time, seed, network, macro step

**Purpose:** Isolate the effect of simulation horizon on derived metrics
(resilience, deficit, T90). A longer horizon captures more of the recovery
trajectory; a shorter horizon may truncate before recovery completes.

**Expected behavior (documented, not claimed):**
- Resilience score generally decreases with longer horizon (more time in
  degraded state contributes to loss).
- Cumulative deficit increases with horizon.
- T90 unaffected by horizon if recovery occurs within all tested horizons.

### 1.2 Repair-Resource Availability

Varied: 1, 2, 4 crews  
Held constant: task definitions, failure time, horizon, seed

**Purpose:** Isolate the effect of repair-resource availability on
makespan, downtime, and policy ranking under the recovery scheduler.

**Resource split:** Crews divided between electrical and water skills:
- ceiling(crew_count/2) electrical, floor(crew_count/2) water
- For crew_count >= 2, at least one of each skill guaranteed

**Expected behavior (documented, not claimed):**
- More crews → lower makespan and downtime.
- Policy differences more pronounced under resource scarcity.
- Dependency-aware expected to outperform FIFO under scarcity +
  precedence constraints.

### 1.3 Dependency Strength

Varied: Bounded — isolated (0.0) vs coupled (1.0)  
Held constant: all other scenario parameters

**Purpose:** Bound the effect of dependency strength on cascading service
degradation.

**Limitation:** The current pump coupling is binary ON/OFF (full
dependency = 1.0 when coupled, no dependency = 0.0 when isolated).
Intermediate dependency strength values require coupling layer changes
and are not yet implemented. This bounding analysis compares the isolated
and coupled extremes.

**Expected behavior (documented, not claimed):**
- Coupled (strength 1.0) shows greater consumer-domain loss than
  isolated (strength 0.0).
- The difference bounds the effect of dependency strength.

---

## 2. Existing Sensitivity/Uncertainty (P6/P8)

Previously implemented sensitivity and uncertainty analysis
(`experiments/power_water/sensitivity.py`, `experiments/power_water/uncertainty.py`):

| Axis | Values |
|------|--------|
| Outage time | 3 h, 6 h, 12 h |
| Repair time | 18 h, 30 h, 36 h |
| Pump efficiency | 0.65, 0.75, 0.85 |
| Motor efficiency | 0.85, 0.92, 0.98 |
| Power factor | 0.85, 0.95, 0.99 |

Monte Carlo UQ: outage time (uniform 3–12 h), repair time (uniform 18–36 h),
master seed 42, 100 trials, Student-t 95% CI, binomial Clopper-Pearson CI.

Key finding (documented): Repair time (outage duration) is the dominant
driver of water resilience (normalized sensitivity 0.939). Pump efficiency,
motor efficiency, and power factor have zero sensitivity under the
ON/OFF capacity coupling model.

---

## 3. Sensitivity Result Structure

### 3.1 Horizon Sensitivity

`HorizonSensitivityResult`:
- `horizon_results`: mapping of horizon_seconds → ScenarioResult
- `baseline_horizon`: reference horizon (largest tested)
- `successful()`: horizons that completed
- `resilience_by_horizon()`: water resilience per horizon

### 3.2 Resource Sensitivity

`ResourceSensitivityResult`:
- `resource_results`: mapping of crew_count → ControlledPolicyComparisonResult
- `baseline_crew_count`: largest crew count tested
- `successful()`: crew counts where at least one policy succeeded

### 3.3 Dependency Strength Bounding

`DependencyStrengthBounding`:
- `isolated_result`: no-dependency baseline (strength 0.0)
- `coupled_result`: full-dependency scenario (strength 1.0)
- `strength_range`: (0.0, 1.0)
- `dependency_effect()`: coupled − isolated resilience (None if unavailable)

---

## 4. Reproducibility

Every sensitivity matrix cell records an `ExperimentIdentity`:
- Benchmark ID, scenario ID, policy ID
- Configuration hash (SHA-256)
- Code revision (Git SHA)
- Random seed
- Simulation horizon
- Metric version
- Start/completion timestamps
- Execution status
- Artifact hashes

Two matrix runs with identical configuration produce identical results.

---

## 5. Limitations

- Bounded one-at-a-time design: interaction effects between axes not
  captured (2×2 factorial for outage × repair was done in P8 interaction
  analysis, but not for new axes).
- Dependency strength bounded at extremes only; intermediate values
  require coupling layer changes.
- Recovery scheduler skill-matching limitation (documented pre-existing).
- Numerical reproducibility within 1e-4 tolerance.
- No empirical results claimed in this document; values produced at
  runtime only.
- No claim of external validation or physical accuracy.

---

## 6. Usage

```python
from inframesh.experiments.power_water.generic_fixtures import get_benchmark_setup
from inframesh.experiments.power_water.sensitivity_matrix import (
    run_horizon_sensitivity,
    run_resource_sensitivity,
    bound_dependency_strength,
)

setup = get_benchmark_setup("ieee30-net3")

# Horizon sensitivity
hsr = run_horizon_sensitivity(setup, [12, 24, 48])

# Resource sensitivity
rsr = run_resource_sensitivity([1, 2, 4])

# Dependency strength bounding
dsb = bound_dependency_strength(setup)
effect = dsb.dependency_effect()
```
