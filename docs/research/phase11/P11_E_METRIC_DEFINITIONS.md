# Phase 11 — Metric Definitions and Numerical Validation (P11-E)

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft — implementation input  
**Classification:** Local research-engineering design, not external validation  

This document defines every metric used in Phase 11 benchmark experiments, with mathematical definition, units, input data, aggregation method, simulation time interpretation, missing-value handling, zero-denominator handling, and numerical limitations.

The implementation lives in `src/inframesh/metrics/`:
- `service_curve.py` — `ServiceCurve`, `ServiceCurvePoint`
- `resilience.py` — `ResilienceMetrics`, `ResilienceResult`
- `deficit.py` — `DeficitMetrics`, `DeficitResult`
- `t90.py` — `compute_t90`, `T90Result`

A key distinction maintained throughout: **physical repair completion** is not the same as **verified service restoration**. A repaired asset may remain without service because a supplier, coupling condition, or input port is still missing. No restoration time is silently assigned to services that remain unavailable at the end of the simulation horizon (T90 = None in that case).

---

## 1. Service Curve

### Mathematical definition
A service curve is a time-ordered list of points $(t_i, a_i)$ where $t_i$ is simulation time in seconds since $t=0$ and $a_i \in [0,1]$ is the service availability fraction at $t_i$. The curve is piecewise-linear between consecutive points by linear interpolation.

The curve is seeded at $t=0$ with baseline availability $a_0 = 1.0$ (full service before disruption).

**Source file:** `src/inframesh/metrics/service_curve.py` — `ServiceCurve`, `ServiceCurvePoint`

### Units
- `simulation_time`: seconds (simulation time, distinct from wall-clock time)
- `availability`: dimensionless fraction in $[0, 1]$

### Input data
Coordinator `service_history` — a list of `ServiceHistoryPoint` records, each carrying `simulation_time` and a mapping of `service_id -> availability` sampled at the end of each macro step (labelled `t + macro_step`).

### Aggregation method
Points are sorted by `simulation_time`. A point at $t=0$ with availability $1.0$ is prepended. Availability at intermediate times is obtained by linear interpolation between surrounding points.

### Simulation time interpretation
All times are simulation seconds since $t=0$. The horizon $H$ bounds the curve: points beyond $H$ are excluded, and the last valid availability extends to $H$.

### Missing-value handling
If a service is absent from a history point's service map, its availability defaults to $1.0$ (baseline). This assumes a service not yet disrupted is fully available.

### Zero-denominator handling
No denominator in the curve itself. `ServiceCurvePoint` validates availability $\in [0, 1]$; `baseline_availability` must be $\in [0, 1]$.

### Numerical limitations
Availability values are raw float64 solver outputs; the curve does not round or tolerance-filter them. Bit-exact reproducibility is not guaranteed at float64 epsilon (~1e-16); derived metrics are reproducible within a documented 1e-4 tolerance.

---

## 2. Resilience Score (Area Under the Resilience Curve)

### Mathematical definition
Let $A(t)$ be the availability at time $t$ (from the service curve), $B$ the baseline availability (typically $1.0$), and $H$ the horizon in seconds.

The resilience integral (area under the availability curve) is computed by trapezoidal integration:

$$
I = \int_0^H A(t) \, dt \approx \sum_i \frac{A(t_i) + A(t_{i+1})}{2} (t_{i+1} - t_i)
$$

The total service loss:

$$
L = \int_0^H (B - A(t)) \, dt = B \cdot H - I
$$

The resilience score:

$$
R = \max\left(0, \min\left(1, 1 - \frac{L}{B \cdot H}\right)\right)
$$

$R = 1.0$ means no loss; $R = 0.0$ means total loss over the horizon.

**Source file:** `src/inframesh/metrics/resilience.py` — `ResilienceMetrics.compute()`

### Units
- `resilience_integral`: service-seconds (availability $\times$ seconds)
- `total_service_loss`: service-seconds
- `resilience_score`: dimensionless fraction in $[0, 1]$

### Input data
A `ServiceCurve` and `horizon_seconds`.

### Aggregation method
Trapezoidal integration over curve points within $[0, H]$, extended to $H$ with the last point's availability. Loss is clamped to non-negative. Score is clamped to $[0, 1]$.

### Simulation time interpretation
The integral spans the full simulation horizon $[0, H]$. If the curve ends before $H$, the last availability extends to $H$.

### Missing-value handling
If the curve has no points, availability is constant at baseline; integral $= B \cdot H$, loss $= 0$, score $= 1.0$.

### Zero-denominator handling
If $H \le 0$ or $B \cdot H \le 0$, the score returns $1.0$ (no meaningful loss can be computed over a non-positive horizon). Loss is clamped to $\ge 0$.

### Numerical limitations
Trapezoidal integration assumes linear availability change between samples. With macro-step sampling, rapid availability changes within a macro step are not captured. Float64 accumulation may produce ~1e-16 variation across runs; documented as numerical variation, not nondeterminism.

---

## 3. Deficit Metrics

### Mathematical definition
Deficit at time $t$: $D(t) = \max(0, B - A(t))$ where $B$ is baseline availability and $A(t)$ is availability.

- **Max deficit:** $\max_t D(t) = B - \min_t A(t)$
- **Average deficit:** $\frac{1}{H} \int_0^H D(t) \, dt$ (time-averaged deficit fraction)
- **Cumulative deficit:** $\int_0^H D(t) \, dt$ (service-seconds), computed by trapezoidal integration

**Source file:** `src/inframesh/metrics/deficit.py` — `DeficitMetrics.compute()`

### Units
- `max_deficit`: dimensionless fraction in $[0, 1]$
- `average_deficit`: dimensionless fraction in $[0, 1]$
- `cumulative_deficit`: service-seconds

### Input data
A `ServiceCurve` and `horizon_seconds`.

### Aggregation method
Trapezoidal integration of deficit over time within $[0, H]$, extended to $H$ with the last point's availability. Average deficit $= \text{cumulative} / H$.

### Simulation time interpretation
Spans the full simulation horizon $[0, H]$.

### Missing-value handling
If the curve has no points, deficit is constant at $B - B = 0$; all metrics are zero.

### Zero-denominator handling
If $H \le 0$, all deficit metrics are zero. Average deficit is guarded by $H > 0$.

### Numerical limitations
Max deficit is computed from sampled points only (not interpolated between samples). Cumulative deficit uses trapezoidal integration with the same limitations as resilience.

---

## 4. T90 Recovery Time

### Mathematical definition
T90 is the first simulation time $t$ at which availability reaches $90\%$ of baseline ($0.9 \cdot B$) **after having dropped below it**, and remains at or above $0.9 \cdot B$ for a predeclared dwell period.

- If service never drops below threshold: T90 $= 0.0$ (already at baseline), recovered $= \text{True}$.
- If service drops below and never recovers within the horizon: T90 $= \text{None}$, recovered $= \text{False}$.
- If recovery occurs but dwell cannot be satisfied within the horizon: T90 $= \text{None}$, recovered $= \text{False}$.

**Source file:** `src/inframesh/metrics/t90.py` — `compute_t90()`

### Units
- `t90_seconds`: simulation seconds
- `threshold_fraction`: dimensionless (default $0.9$)
- `dwell_seconds`: simulation seconds (default $0.0$)

### Input data
A `ServiceCurve`, `threshold_fraction` (default $0.9$), `dwell_seconds` (default $0.0$), `horizon_seconds`.

### Aggregation method
Scans curve segments for an upward crossing from below threshold to at/above threshold. Linear interpolation estimates the crossing time within a segment. Verifies dwell: availability remains at/above threshold from reach time to reach time + dwell.

### Simulation time interpretation
T90 is a simulation time, not wall-clock time. It measures time from $t=0$ to verified recovery.

### Missing-value handling
If the curve has no points, horizon defaults to 0; no crossing is possible; T90 $= \text{None}$, recovered $= \text{False}$.

### Zero-denominator handling
If a segment has $t_1 = t_0$ (zero-duration segment), the crossing time is set to $t_0$ (no division by zero).

### Numerical limitations
T90 is based on sampled points with linear interpolation; the true crossing time between samples is approximated. If dwell extends beyond the horizon, T90 is None (not silently assigned). **Physical repair completion is not equated with verified service restoration:** a repaired asset may still show availability below threshold if a supplier is unavailable.

---

## 5. Cross-Domain Impact Ratio

### Mathematical definition
For a coupled run vs its isolated control on the same consumer service:

$$
\text{Impact Ratio} = \frac{\text{Coupled Cumulative Deficit} - \text{Isolated Cumulative Deficit}}{\text{Isolated Cumulative Deficit}}
$$

When the isolated deficit is zero, the ratio is undefined and is reported as "N/A" rather than invented.

**Source file:** Computed in experiment runners (`runner.py`, `generic_runner.py`) as `water_additional_deficit` and `water_resilience_loss`.

### Units
- Dimensionless ratio

### Input data
Cumulative deficit from coupled and isolated `ServiceCurve`s for the same consumer service.

### Aggregation method
Difference of coupled minus isolated cumulative deficit; ratio when isolated deficit > 0.

### Simulation time interpretation
Spans the full simulation horizon of both runs (must be identical for a fair comparison).

### Missing-value handling
If either run failed before producing metrics, the ratio is not computed; the failure is recorded separately.

### Zero-denominator handling
If isolated cumulative deficit $= 0$, the ratio is undefined (reported as N/A), not set to zero or infinity.

### Numerical limitations
Only meaningful when coupled and isolated runs share identical configuration (same horizon, seed, network, disruption) — enforced by experiment identity (P11-B).

---

## 6. Recovery Metrics (Policy Comparison)

### Mathematical definition
For a repair schedule with tasks $T_i$, each with failure time $f_i$, completion time $c_i$, and resource assignment:

- **Makespan:** $\max_i c_i$ (time to complete all repair tasks)
- **Total downtime:** $\sum_i \max(0, c_i - f_i)$ (sum of asset downtime hours)
- **Average resource utilization:** $\frac{1}{R} \sum_r \frac{\text{busy time}_r}{\text{horizon}}$
- **Effect size vs FIFO:** $\Delta = \text{metric}_{\text{policy}} - \text{metric}_{\text{FIFO}}$

**Source file:** `src/inframesh/recovery/scheduler.py` — `Scheduler.schedule()`, `ScheduleResult`

### Units
- Makespan: hours (simulation time)
- Total downtime: hours (asset-hours)
- Resource utilization: dimensionless fraction in $[0, 1]$

### Input data
Repair tasks (duration, precedence, criticality, failure time), repair resources (skills, depots), recovery policy.

### Aggregation method
Event-driven scheduler advances simulation time; assignments are recorded on tasks and resources; makespan is the maximum completion time; downtime sums per-task completion minus failure time.

### Simulation time interpretation
All times are simulation hours since $t=0$. The scheduler is deterministic (no wall-clock dependence).

### Missing-value handling
If a task cannot be completed (deadlock), the scheduler raises RuntimeError; the failure is recorded as STATUS_FAILED in the experiment identity.

### Zero-denominator handling
Average resource utilization guards against zero resources. Downtime uses $\max(0, c_i - f_i)$ to avoid negative values.

### Numerical limitations
The scheduler does not match task `required_skill` to resource skill (documented pre-existing limitation). Travel time uses a simple distance/speed model. All times are in hours, not seconds — distinct from the simulation metrics which use seconds.

---

## 7. Metric Comparison Rules (Phase 11 Section 3)

For any controlled comparison (e.g., policy comparison), all runs must use identical:
- Initial network state
- Disruption scenario / failure set
- Repair-resource constraints
- Simulation horizon
- Dependency configuration
- Metric definitions
- Random seed (where stochastic)

Deviations are recorded explicitly in the experiment identity. Results generated under different configurations are never compared as controlled experiments.

---

## Limitations

- All metrics are computed from solver-backed service curves; no synthetic service calculations are substituted.
- Float64 solver accumulation may cause ~1e-16 variation across runs; derived metrics are reproducible within 1e-4 tolerance (documented Phase 8 boundary).
- T90 = None when service does not recover within the horizon; never silently assigned a restoration time.
- Physical repair completion $\ne$ verified service restoration; the two are tracked separately.
- No claim of external validation, novelty, or physical accuracy; metrics apply to synthetic/public-network benchmarks only.
