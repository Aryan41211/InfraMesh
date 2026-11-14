# Statistical Analysis Plan — InfraMesh Research Validation

**Status:** Pre-registered analysis plan  
**Purpose:** Define how experimental results will be statistically analyzed before experiments are run.  
**Principle:** Predefine primary outcomes, scenarios, seeds, and policies. Report confidence intervals and effect sizes, not just p-values.

---

## 1. Experimental Groups

Per `research/experiment_protocol.md`:

| Experiment | Description |
|---|---|
| E0 | Domain verification: reference power/water cases and road graph tests |
| E1 | Isolated baseline: independent domains under same exogenous events |
| E2 | Coupled baseline: same inputs with service dependency edges active |
| E3 | Sensitivity: threshold, response slope, delay, backup endurance, macro-step |
| E4 | Recovery: FIFO, shortest-duration, criticality-first, dependency-aware greedy |
| E5 | Robustness: alternate benchmarks/topologies and held-out scenarios |

---

## 2. Primary Outcomes

Per `research/experiment_protocol.md` §Primary outcomes:

| Outcome | Definition | Units |
|---|---|---|
| Cumulative service per domain | Time-integrated service availability | service-seconds |
| Sustained T90 | Time service reaches 90% of baseline and stays for dwell | seconds |
| Unmet demand in native units | Sum of demand - supply across horizon | kW, kPa, m³/h |
| Critical-facility service deficit | Facility availability shortfall | fraction [0,1] |
| Resource feasibility/use | Whether all repairs complete within horizon | boolean / fraction |

Secondary: affected assets, cascade depth, runtime, convergence, travel distance/cost, distributional inequality.

---

## 3. Statistical Practice

Per `research/experiment_protocol.md` §Analysis:

### 3.1 Independent Replications

- Use independent scenario/seed replications as independent observations.
- **Do not** use time samples as independent observations (temporal autocorrelation).
- Bootstrap at replication level where justified.

### 3.2 Paired Comparisons

- Keep scenario, network, demand, failure events, resources, seed, and horizon fixed across policies.
- Change only the tested policy.
- Policy-driven event trajectory differences are outcomes, not reasons to alter exogenous inputs.
- Analyze within-pair differences (paired t-test or Wilcoxon signed-rank as appropriate).

### 3.3 Reporting

- Report mean/median, spread, confidence intervals, and effect sizes.
- Describe practical magnitude, not just p-values.
- Include sensitivity, ablation, and negative results.

### 3.4 Multiple Comparisons

- When comparing k policies pairwise, apply Bonferroni or Holm correction.
- Predeclare primary comparisons; treat others as exploratory.

---

## 4. Sensitivity Analysis

Per `research/experiment_protocol.md` §Sensitivity/ablation:

Vary one-at-a-time:
- Dependency threshold/strength
- Backup duration/capacity
- Repair duration
- Demand
- Road closure/travel penalty
- Macro-step
- Dependency class presence

Ranges need evidence or explicit hypothetical labels.

Use `metrics/sensitivity.py` SensitivityAnalyzer for one-at-a-time analysis:
- Metric function takes parameter dictionary, returns scalar metric.
- Perturbs each parameter by configurable fraction around base case.
- Computes sensitivity (absolute change per unit parameter change) and normalized sensitivity.
- Identifies most sensitive parameter by largest absolute normalized sensitivity.

---

## 5. Negative Results

Record failed/non-convergent runs and retries. Do not hide inconvenient runs. Exclusions must be predeclared or justified with impact disclosed.

Report null results (no statistically significant difference between policies) as valid findings.

---

## 6. Reproducibility

- Store scenario ID/version/hash, network IDs/file hashes, transform commit, model/schema, dependency config hash, seed, coordinator/adapter/solver versions, OS/runtime, solver options, macro-step/horizon, wall-clock start/end, status/warnings, output hashes.
- Use `domain.serialization.model_hash` for content addressing.
- All runs are deterministic for fixed inputs/seed (within declared numerical tolerances).

---

## 7. Validity Threats

Per `research/research_plan.md` §Validity threats:

| Threat | Mitigation |
|---|---|
| Synthetic assumptions | Explicit assumptions, sensitivity, narrow claims |
| Non-local benchmark networks | Multiple benchmarks, clearly labelled |
| Solver assumptions and coupling step | Document solver assumptions, test coupling step sensitivity |
| Unknown dependency strengths | Sensitivity sweep, label as assumed |
| Missing calibration data | No calibration claims, scope narrowly |
| Subjective recovery weights | Predeclare weights, sensitivity test |
| Small network generalizability | Narrowly scoped claims |

---

## 8. Analysis Code Location

- `metrics/sensitivity.py` — SensitivityAnalyzer, SensitivityResult, SensitivityAnalysis
- `metrics/resilience.py` — ResilienceMetrics, ResilienceResult
- `metrics/deficit.py` — DeficitMetrics, DeficitResult
- `metrics/t90.py` — compute_t90, T90Result
- `metrics/service_curve.py` — ServiceCurve, ServiceCurvePoint
- `tests/test_metrics.py` — 19 tests, all passing
- `experiments/power_water/sensitivity.py` — OAT sensitivity analysis on solver-backed experiment
- `experiments/power_water/uncertainty.py` — Monte Carlo uncertainty quantification with Student-t CI, binomial threshold CI, convergence assessment, baseline reference
- `experiments/power_water/interaction.py` — 2x2 factorial interaction analysis
- `experiments/power_water/recovery.py` — Recovery policy comparison
- `tests/test_power_water_*.py` — Experiment-specific tests

## 9. Actual Results Summary

### Deterministic baseline (E2 coupled baseline)
- Horizon: 48 h, macro step: 1 h, outage: t=6h, repair: t=30h
- Coupled water resilience: 0.6656
- Coupled water mean service: 0.6656
- Power mean service: 0.9833 (both modes)
- Isolated water resilience: 1.0 (pump unaffected by power outage)
- Cumulative water deficit increase (coupled − isolated): 57,788.7454 service-seconds
- Water resilience loss: 0.3344

### One-at-a-time sensitivity analysis (48 h horizon)
Metric: coupled-mode water resilience. Baseline: 0.6656.

| Parameter | Baseline | |Normalized Sensitivity| | Structural note |
|---|---|---|---|---|
| repair_time_seconds | 30 h | 0.939 | Dominant — earlier repair → 0.9156; later → 0.5406 |
| outage_time_seconds | 6 h | 0.189–0.220 | Earlier start → 0.6027; later → 0.8121 |
| pump_efficiency | 0.75 | 0.0 | Structurally inactive under ON/OFF rule |
| motor_efficiency | 0.92 | 0.0 | Structurally inactive under ON/OFF rule |
| power_factor | 0.95 | 0.0 | Not used in capacity comparison |

Zero sensitivities for efficiency/power factor are a consequence of the
ON/OFF capacity rule with binary availability: at availability=1.0,
available_kw = rated_kw so pump stays ON regardless of efficiency; at
availability=0.0, pump is OFF regardless of efficiency.

### Monte Carlo uncertainty quantification (10 trials, master seed 42)
Parameters: outage_time_seconds ~ U(3h,12h), repair_time_seconds ~ U(18h,36h).
Baseline (deterministic, NOT in sample): resilience 0.6656.

| Statistic | Value |
|---|---|
| Mean | 0.7324 |
| Median | 0.7386 |
| Std deviation | 0.1611 |
| Min | 0.5194 |
| Max | 0.9370 |
| 95% CI (Student-t) | [0.6171, 0.8476] |
| P(resilience < 0.7) | 0.5000 (CI [0.2366, 0.7634]) |
| P(resilience < 0.9) | 0.9000 (CI [0.5958, 0.9821]) |

Correction: The baseline (0.6656) is NOT at the pessimistic end of the
distribution. The earlier 5-trial result (min 0.7693) was an artifact of
insufficient sample size. With 10 trials, min drops to 0.5194, below
baseline. CI width (0.2305) indicates substantial uncertainty at n=10.

### Parameter interaction analysis (2x2 factorial)
Factors: outage start (6h vs 12h), repair time (18h vs 36h).

| Cell | Duration | Resilience |
|---|---|---|
| outage 6h, repair 18h | 12 h | 0.9156 |
| outage 6h, repair 36h | 30 h | 0.5406 |
| outage 12h, repair 18h | 6 h | 1.0000 |
| outage 12h, repair 36h | 24 h | 0.6871 |

Interaction effect: -0.0621 (small but nonzero). Parameters do not act
purely additively, but interaction is small relative to main effects.

### Recovery strategy comparison
Four repair tasks, two electrical crews, one water crew, all failures at t=6h.

| Policy | Makespan (h) | Downtime (h) |
|---|---|---|
| FIFO | 16.00 | 15.50 |
| Shortest duration | 16.00 | 12.50 |
| Criticality-first | 16.00 | 12.50 |
| Dependency-aware | 16.00 | 12.50 |

Shortest-duration, criticality-first, and dependency-aware reduce downtime
by 19% vs FIFO with identical makespan.

### Reproducibility
Two independent executions of the 48 h experiment: 659/660 fields bit-
identical; 1 field differs at float64 epsilon (~3e-16). All derived
metrics identical at 4 decimal places. Numerically reproducible within
1e-12 tolerance.

