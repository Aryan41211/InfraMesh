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
