# Phase 3 — Robustness, Sensitivity and Uncertainty Research Report

**Date:** 2026-11-16  
**Phase:** Research Validation Phase 3  
**Branch:** main  
**Status:** Complete  
**Solver versions:** pandapower 3.5.6, WNTR 1.5.0, Python 3.12.10

---

## 1. Research Objective

Phase 3 evaluates the robustness, sensitivity and uncertainty of the
InfraMesh power→water cascade experiment across two benchmark
configurations (IEEE 30-bus + WNTR Net3, and IEEE 30-bus + WNTR KY4).
It answers:

- **RQ1 (Robustness):** Do configurations complete their intended horizon,
  or do they fail before repair? How are failures distributed in time and
  across parameter values?
- **RQ2 (Sensitivity):** Which parameters genuinely influence delivered
  water service, and by how much?
- **RQ3 (Uncertainty):** How does service vary across repeated, seeded
  trials over explicit scenario ranges?
- **RQ4 (Cross-configuration):** Do Net3 and KY4 deliver different service
  under matched sampled configurations (common random numbers)?

Phase 3 is executed on top of the mandatory Phase 2 audit
(`outputs/phase2/phase2_results.json`). Phase 2 artifacts are preserved
and never regenerated. Pre-guard Phase 2 KY4/multi records are labelled
provisional and do not override guarded Phase 3 results.

---

## 2. Claim-classification convention

Every result in this report is classified as one of:

- **observation** — a directly recorded solver artifact (status, failure
  time, last valid step, raw metric).
- **derived metric** — a statistic computed from observations (mean, CI,
  effect, paired delta).
- **solver failure** — a run that stopped before its horizon, classified
  by failure category (e.g. `solver_non_convergence`). Never treated as
  zero service, successful recovery, or physical cascade.
- **model assumption** — a structural choice (ON/OFF capacity rule,
  PDD vs DDA, threshold values). Not a physical claim.
- **statistical finding** — a descriptive statistic or CI over successful
  trials. Not a statistical-significance claim.
- **interpretation** — a reasoned reading of the above.
- **hypothesis** — an untested suggestion for follow-up work.

No universal thresholds, physical-validation, statistical-significance,
or benchmark-generalization claims are made. Averages are never taken
away from failures: success and failure are reported separately, and
metrics are computed only over successful full-horizon trials.

---

## 3. Methodology

### 3.1 Designs

Three designs are implemented in `ops/run_phase3_experiments.py` using
the failure-aware protocol in `src/inframesh/experiments/power_water/robustness.py`:

- **`oat`** — one-factor-at-a-time sensitivity on a 48 h horizon. Each
  parameter is varied alone against the documented baseline. Every
  outcome records absolute metrics plus the change from the baseline
  trial. Failing runs are recorded separately with their observed
  interval; the unobserved remainder is never treated as zero service.
- **`mc`** — seeded repeated trials over explicit scenario ranges (not
  calibrated probability distributions). Timing is quantized to 1 h so
  events land on macro-step boundaries. Each trial records success,
  infeasibility or failure separately.
- **`bounded`** — repeated trials on a fixed 12 h horizon, identical for
  every setup. Introduced because no 48 h KY4 trial completes; the
  shorter horizon lets every matched trial reach its horizon.
- **`cross`** — pairs two repeated-trial artifacts (mc or bounded) that
  share a master seed and reports matched outcome differences. Only
  trials successful on both configurations enter the paired-delta
  statistics; failure counts are reported separately.

The bounded design and cross pairing were added during Phase 3
execution specifically because the KY4 48 h solver failures made a
48 h matched comparison impossible (zero paired successes).

### 3.2 Configurability and parameter justification

`ExperimentConfig` exposes configurable PDD water-side fields
(`demand_model`, `minimum_pressure_m`, `required_pressure_m`,
`pressure_exponent`) plumbed into `build_water_network_generic`, with
defaults that preserve the documented baseline experiment exactly
(verified by unit tests in `tests/unit/test_experiment_config.py`).

Parameters excluded from the sensitivity design after empirical
verification (identical Net3 metrics `0.6656 / 0.0 / 57788.7454 /
0.9833` across all tested values): `pump_efficiency`,
`motor_efficiency`, `power_factor`, `pump_load_kw`. Reason: the
implemented `ON_OFF_CAPACITY` coupling compares available vs rated power
of the same pump, so the rating cancels, and binary voltage availability
does not change. Varying parameters that cannot affect the tested
configuration is avoided.

OAT domains (baseline = documented experiment: outage t=6 h, repair t=30 h,
24 h duration, required pressure 20 m, minimum pressure 0 m, exponent 0.5,
PDD, 3600 s step):

| Parameter | Values | Baseline | Unit |
|---|---|---|---|
| outage_start_hours | 3, 6, 9, 12 | 6 | h |
| outage_duration_hours (Net3) | 6, 12, 18, 24, 30 | 24 | h |
| outage_duration_hours (KY4) | 6, 9, 12, 15, 18, 21, 24 | 24 | h |
| required_pressure_m | 10, 15, 20, 25, 30 | 20 | m |
| minimum_pressure_m | 0, 2.5, 5 | 0 | m |
| pressure_exponent | 0.25, 0.5, 0.75, 1.0 | 0.5 | - |
| demand_model | PDD, DDA | PDD | - |
| macro_step_seconds | 3600, 7200 | 3600 | s |

MC domains (same for every parameter structure; timing quantized to 1 h;
master seed `20261116`):

| Parameter | Distribution | Range | Baseline |
|---|---|---|---|
| outage_start_hours | uniform | 3–12 h | 6 h |
| outage_duration_hours (Net3) | uniform | 6–30 h | 24 h |
| outage_duration_hours (KY4) | uniform | 6–24 h | 24 h |
| required_pressure_m | uniform | 15–25 m | 20 m |
| minimum_pressure_m | uniform | 0–5 m | 0 m |
| pressure_exponent | uniform | 0.25–1.0 | 0.5 |
| demand_model | categorical | PDD / DDA | PDD |

The KY4 MC duration range is capped at 24 h (Net3 at 30 h) to bracket each
setup's observed feasibility boundary. Because the MC domains differ by
setup, the mc cross comparison between Net3 and KY4 is not common-random-
number matched (see §6.4).

### 3.3 Execution

Every trial constructs fresh pandapower and WNTR network objects with no
solver-state reuse and runs through the existing coordinator
(`run_coupled_scenario`). Repeated trials use explicit child seeds derived
from one master seed via `SeedSequence.spawn`, so every trial records its
full configuration, a unique experiment ID, and full config provenance.
`ensure_unique_experiment_ids` guards against ID collision.

A configuration rejected by `ExperimentConfig` validation is recorded as
`infeasible` and never executed. A run that stops before its horizon is
recorded as `failed` with its observed interval and last-valid sample;
metrics are `None` and the unobserved remainder is never treated as zero
service. Descriptive statistics (mean, std, median, min/max, 5th/95th
percentile, Student-t 95% CI when n > 1 and std > 0) are computed only
over successful full-horizon trials. CI intervals are unconstrained and
can extend below 0; they are labelled descriptive, not significance
claims.

Service restoration is measured from the actual service curve
(`service_restoration_delay`), not from component status: sustained
recovery requires availability ≥ 0.9 from a sample at/after repair through
the end of the curve.

---

## 4. Phase 2 audit (mandatory, preserved)

The Phase 2 matrix ran to completion and was preserved at
`outputs/phase2/phase2_results.json` (21 records across 7 experiments
and 4 scenario matrices). It is not regenerated.

| Setup | Config | Status | Coupled water resilience | Loss | Additional deficit (s) |
|---|---|---|---|---|---|
| ieee30-net3 | baseline-48h | ok | 0.6656 | 0.3344 | 57,788.7454 |
| ieee14-net3 | baseline-48h | ok | 1.0000 | 0.0000 | 0.0000 |
| ieee118-net3 | baseline-48h | ok | 0.6656 | 0.3344 | 57,788.7454 |
| ieee30-ky4 | baseline-48h | **failed** | — | — | — |
| ieee118-ky4 | baseline-48h | **failed** | — | — | — |
| ieee30-ky4 | short-outage-48h | ok | 0.9548 | 0.0373 | 6,442.3750 |
| ieee118-ky4 | short-outage-48h | ok | 0.9548 | 0.0373 | 6,442.3750 |

- The two KY4 baseline-48h experiments fail at t=108000 s (30 h), the
  repair step: `water adapter step failed at t=108000.0: WNTR returned
  no hydraulic results`. **Classification: solver failure** (observation).
- The KY4 short-outage experiments (repair at 18 h) complete: resilience
  0.9548, loss 0.0373. **Classification: observation.**
- Scenario matrices confirm Net3 single-outage-335 = 0.6656; KY4-multi
  baseline scenarios all complete (0.9194–0.9912); KY4 baseline
  `single-outage-Pump_2` fails.

**Limitation (observation → interpretation):** The pre-guard Phase 2
KY4 "ok" records are provisional (imported pre-guard code) and must not
override guarded Phase 3 results. Guarded Phase 3 shows every 48 h KY4
run fails (§5).

---

## 5. Phase 3 results

### 5.1 Outage-duration sweep (robustness)

**Net3** (`outputs/phase3/net3_outage_sweep.json`): all durations
6–24 h complete 48 steps. No failures. **Classification: observation.**

| Duration (h) | Mean service | Min service | Final service |
|---|---|---|---|
| 6 | 0.9996 | 0.9833 | 1.0 |
| 9 | 0.9781 | 0.0 | 1.0 |
| 12 | 0.9156 | 0.0 | 1.0 |
| 15 | 0.8531 | 0.0 | 1.0 |
| 18 | 0.7906 | 0.0 | 1.0 |
| 21 | 0.7281 | 0.0 | 1.0 |
| 24 | 0.6656 | 0.0 | 1.0 |

**KY4** (`outputs/phase3/ky4_outage_sweep.json`): **all tested durations
fail** with `solver_non_convergence`. Failures are non-monotonic in
duration and occur before the repair step:

| Duration (h) | Failed at (h) | Last valid (h) | Min service observed |
|---|---|---|---|
| 6 | 15 | 15 | 0.9983 |
| 9 | 40 | 40 | 0.9277 |
| 12 | 21 | 21 | 0.8852 |
| 15 | 21 | 21 | 0.0 |
| 18 | 24 | 24 | 0.0 |
| 21 | 27 | 27 | 0.0 |
| 24 | 30 | 30 | 0.0 |

Coupled 12 h / 24 h cases fail at 21 h / 30 h respectively; equivalence
checks show direct and coordinator paths fail at the same step and
category (t=75600 s, both `solver_non_convergence`). **Classification:
solver failure (observation).**

Tank stress: T-2 initial headroom above min = 0.0 m; T-1 = 1.524 m.
Failures are solver-specific and non-monotonic in outage duration (6 h
fails at 15 h; 9 h fails at 40 h). **Classification: observation.**

**Interpretation:** Net3 is hydraulically feasible across the full
24 h outage range on a 48 h horizon; KY4 is not feasible for any tested
duration on the same horizon. The KY4 boundary is a solver-feasibility
boundary of this configuration (PDD formulation, pump schedule, initial
tank state, solver settings), not a universal water-system threshold and
not a validated operating limit. KY4 tank T-2 starts at its minimum
level with zero headroom, which the guarded sweep suggests constrains
the solvable region, but this is not physically validated.

### 5.2 OAT sensitivity (Net3)

`outputs/phase3/oat_net3.json`: 19/19 success, 0 failures.
Baseline (outage t=6 h, repair t=30 h): mean availability 0.6656,
resilience 0.6656, cumulative deficit 57,788.7454 s, restoration delay
3600 s. Outage-free reference: mean 1.0, resilience 1.0, deficit 0.

**Classification of the baseline gap: derived metric (relative to
outage-free reference), observation (raw metrics).**

OAT effects (delta = trial − baseline; normalized delta = delta / base
÷ parameter change / baseline value):

| Parameter | Value | Δ mean availability | Δ min availability | Δ restoration delay (s) |
|---|---|---|---|---|
| outage_start | 3 h | −0.0004 | 0.0 | 0 |
| outage_start | 9 h | +0.0215 | 0.0 | 0 |
| outage_start | 12 h | +0.0215 | 0.0 | 0 |
| outage_duration | 6 h | +0.3340 | +0.9833 | −3600 |
| outage_duration | 12 h | +0.2500 | 0.0 | +3600 |
| outage_duration | 18 h | +0.1250 | 0.0 | +3600 |
| outage_duration | 30 h | −0.1250 | 0.0 | +3600 |
| required_pressure | 10 m | +0.0010 | 0.0 | +3600 |
| required_pressure | 15 m | +0.0007 | 0.0 | +3600 |
| required_pressure | 25 m | −0.0023 | 0.0 | +3600 |
| required_pressure | 30 m | −0.0066 | 0.0 | +3600 |
| minimum_pressure | 2.5 m | −0.0002 | 0.0 | +3600 |
| minimum_pressure | 5.0 m | −0.0004 | 0.0 | +3600 |
| pressure_exponent | 0.25 | +0.0004 | 0.0 | +3600 |
| pressure_exponent | 0.75 | −0.0004 | 0.0 | +3600 |
| pressure_exponent | 1.0 | −0.0007 | 0.0 | +3600 |
| demand_model | DDA | +0.0011 | 0.0 | +3600 |
| macro_step_seconds | 7200 | −0.0001 | 0.0 | +7200 |

**Statistical finding:** Outage duration dominates sensitivity (Δ up to
±0.334 on mean availability). Outage start has a small effect (+0.0215
for later starts). Threshold, exponent, demand-model and macro-step
effects are tiny (|Δ| ≤ 0.007 on mean availability). **Interpretation:**
for this configuration, repair timing (outage duration) is the dominant
driver of delivered water service; hydraulic-threshold and model-structure
parameters have second-order effects within the tested range.

The 7200 s macro step changed mean by −0.0001 but restoration delay by
+3600 s: coarser reporting shifts the measured recovery boundary without
changing service materially. **Classification: observation.**

`outputs/phase3/oat_ky4.json`: 21/21 fail, all `solver_non_convergence`
(failed at 15–40 h). No OAT effects are computable on KY4 because no
trial completes. **Classification: solver failure (observation).**

### 5.3 Monte Carlo uncertainty

`outputs/phase3/mc_net3.json`: 20/20 success, 0 failures, master seed
20261116. Outage-free reference succeeds (mean 1.0).

| Statistic | water_mean_availability | water_min_availability | water_resilience_score | water_cumulative_deficit (s) | water_restoration_delay (s) |
|---|---|---|---|---|---|
| Mean | 0.7736 | 0.0500 | 0.7736 | 39,124.41 | 3,420.0 |
| Std | 0.1582 | 0.2236 | 0.1582 | 27,342.24 | 804.98 |
| Median | 0.7702 | 0.0000 | 0.7702 | 39,718.29 | 3,600.0 |
| Min | 0.5417 | 0.0000 | 0.5417 | 0.0 | 0.0 |
| Max | 1.0000 | 1.0000 | 1.0000 | 79,200.0 | 3,600.0 |
| 95% CI | [0.6995, 0.8476] | [−0.0547, 0.1547] | [0.6995, 0.8476] | [26,327.85, 51,920.97] | [3,043.26, 3,796.74] |

- `water_min_availability` CI extends below 0 ([−0.0547, 0.1547]): an
  unconstrained descriptive interval, labelled as such, not a significance
  claim.
- `demand_model` DDA trials did not fail; DDA yields binary full service
  while PDD degrades, so demand-model choice can mask pressure deficits.
  **Classification: model assumption / observation.**

`outputs/phase3/mc_ky4.json`: 0/20 success, 20 failures, all
`solver_non_convergence`, failed at 13–39 h. Outage-free reference also
fails (at 19 h). No success-conditioned statistics are computable.
Failure concentration shows failures spread across all sampled outage
starts (3–10 h) and durations (6–28 h); no single parameter value
concentrates failures. **Classification: solver failure (observation).**

### 5.4 Bounded repeated-trial design (12 h horizon)

Because no 48 h KY4 trial completes, a fixed 12 h bounded design was run
identically on both setups (master seed 20261116, 20 trials each):

| Setup | Successes | Failures | Failure rate | Mean water availability (95% CI) |
|---|---|---|---|---|
| Net3 | 20 | 0 | 0.0 | ~1.0 (short outages inside horizon) |
| KY4 | 20 | 0 | 0.0 | ~1.0 |

Outage-free references succeed on both (mean 1.0). **Classification:
observation.** This design is not a substitute for the 48 h design; it is
a bounded-horizon feasibility demonstration labelled as such.

### 5.5 Cross-configuration comparison

**Bounded (common random numbers, matched)** (`outputs/phase3/cross_bounded.json`):
- 20 matched trials, 20 both_successful, 0 failures on either side.
- Paired deltas (KY4 − Net3): water_mean_availability mean +0.0002,
  95% CI [−0.0, 0.0004]; water_resilience_score mean +0.0002,
  CI [−0.0, 0.0004]; water_cumulative_deficit mean −8.42 s,
  CI [−18.04, 1.20]; restoration delay 0.0 s for all pairs.

**Statistical finding:** under matched sampled configurations on the 12 h
bounded horizon, Net3 and KY4 deliver essentially identical water service
(paired mean difference ≈ 0, CI spanning 0). **Classification: derived
metric.**

**MC (48 h, not common-random-number matched because the MC duration
domains differ by setup: Net3 U(6,30) h, KY4 U(6,24) h)** (
`outputs/phase3/cross_mc.json`):
- 20 matched trials, 0 both_successful, 20 left_success_right_failed
  (Net3 succeeds, KY4 fails), 0 paired deltas.

**Interpretation:** the 48 h matched comparison has zero paired
successes because KY4 never completes; no cross-configuration service
difference can be estimated at 48 h. The bounded design provides the
matched comparison instead, and it shows near-identical service when both
configurations complete.

### 5.6 Recovery robustness

Service restoration delay is measured from the actual service curve at
repair time, requiring sustained availability ≥ 0.9 through the end of
the curve:

- Net3 OAT: delay 0–7200 s (6 h outage → 0 s delay; 12/18/30 h → 3600 s;
  7200 s step → 7200 s).
- Net3 MC: mean delay 3420 s (CI [3043, 3797]), range 0–3600 s.
- KY4: no completed 48 h run, so no restoration delay is measurable;
  failures occur before repair in all cases. **Classification:
  solver failure (observation).** Measured service restoration cannot be
  asserted for KY4 at 48 h.

**Interpretation:** Net3 restores service within one macro step of repair
in every completed run; KY4's failure-before-repair pattern means
restoration is unobservable at the tested horizon.

---

## 6. Solver failures

Every KY4 48 h trial (sweep, OAT, MC) ends in `solver_non_convergence`;
the outage-free KY4 reference also fails (at 19 h). Failures are:

- **Non-monotonic** in outage duration (6 h fails at 15 h; 9 h at 40 h;
  12 h at 21 h; 15–24 h at 21–30 h).
- **Before repair** in every case, so no post-repair recovery is observed.
- Concentrated across all sampled parameter values (no single value
  dominates failure concentration on KY4 MC).
- Guard text example: `AdapterValidationError: WNTR did not complete the
  macro step at t=54000.0 ... Partial-step results are not a valid
  end-of-step service state.; solver warnings: Simulation did not
  converge ... maximum number of iterations: 2999`. **Classification:
  solver failure (observation).**

**Handling (per protocol):** solver failure is never treated as zero
service, successful recovery, or physical cascade. Zero service is never
treated as unavailable service. Failures are averaged away nowhere:
success-conditioned metrics are reported separately from failure counts
and concentration.

**Interpretation:** KY4 48 h feasibility is a solver/configuration
boundary, not evidence of cascade or service absence. Net3 exhibits no
solver failures in any Phase 3 design.

---

## 7. Limitations

1. **KY4 48 h infeasibility:** no 48 h KY4 trial completes, so KY4
   sensitivity effects, restoration delays, and 48 h cross-configuration
   service differences are unobservable. The bounded 12 h design is a
   substitute, not equivalent evidence.
2. **MC domains differ by setup** (Net3 duration U(6,30) h; KY4
   U(6,24) h), so the mc cross comparison is not common-random-number
   matched and yields zero paired successes.
3. **Pre-guard Phase 2 KY4/multi records are provisional** and do not
   override guarded Phase 3 results.
4. **Tank T-2 starts at minimum level (0.0 m headroom)** on KY4; the
   guarded sweep suggests this constrains solvability but this is not
   physically validated — no physical-validation claim is made.
5. **No statistical-significance claims:** CIs are descriptive and
   unconstrained; p-values and hypothesis tests are not used.
6. **No benchmark-generalization claims:** results apply to these two
   configurations only.
7. **SimBench integration is deferred** pending license review and user
   approval (ODbL/DCL/GFDL).
8. Results are uncalibrated to any real city's infrastructure; benchmarks
   are synthetic/research fixtures, not actual Pune infrastructure.

---

## 8. Reproducibility

- Master seed `20261116`; every trial records a unique experiment ID,
  full config provenance, child seed, and software versions
  (pandapower 3.5.6, WNTR 1.5.0, numpy 2.4.6, scipy 1.17.1,
  networkx 3.7, Python 3.12.10).
- Fresh network construction per trial, no solver-state reuse; derived
  metrics numerically reproducible within documented float64 tolerances
  (~1e-16 in service history, metrics identical at 4 decimals).
- Artifacts (gitignored `outputs/phase3/`): `net3_outage_sweep.json`,
  `ky4_outage_sweep.json`, `oat_net3.json`, `oat_ky4.json`,
  `mc_net3.json`, `mc_ky4.json`, `bounded_net3.json`,
  `bounded_ky4.json`, `cross_bounded.json`, `cross_mc.json`.
- Phase 2 matrix preserved at `outputs/phase2/phase2_results.json`.
- Reproduction: `python ops/run_phase3_experiments.py --design oat
  --setup-id ieee30-net3 --out outputs/phase3/oat_net3.json` (and
  `mc`, `bounded`, `cross` variants). `outputs/` is gitignored; raw JSON
  is kept local, derived tables appear in this report.

---

## 8. Expected vs completed trials

| Design | Setup | Requested | Completed (success) | Failed | Infeasible | Notes |
|---|---|---|---|---|---|---|
| oat | Net3 | 19 | 19 | 0 | 0 | baseline + 18 variations |
| oat | KY4 | 21 | 0 | 21 | 0 | all `solver_non_convergence` |
| mc | Net3 | 20 | 20 | 0 | 0 | master seed 20261116 |
| mc | KY4 | 20 | 0 | 20 | 0 | all `solver_non_convergence` |
| bounded | Net3 | 20 | 20 | 0 | 0 | 12 h horizon |
| bounded | KY4 | 20 | 20 | 0 | 0 | 12 h horizon |
| cross | Net3 vs KY4 (bounded) | 20 matched | 20 both successful | 0 | 0 | paired deltas reported |
| cross | Net3 vs KY4 (mc) | 20 matched | 0 both successful | 20 | 0 | Net3 succeeds, KY4 fails |

All requested trials were executed; none were dropped. KY4 48 h
completion is 0% across all three 48 h designs.

## 9. Conclusions

| RQ | Conclusion | Classification |
|---|---|---|
| RQ1 Robustness | Net3 completes every tested 48 h configuration (0 failures).
  KY4 completes no 48 h configuration; every trial ends in
  `solver_non_convergence` before repair. | solver failure / observation |
| RQ2 Sensitivity | Net3: outage duration dominates (Δ mean availability up to ±0.334);
  outage start small (+0.0215); thresholds/exponent/model/macro-step
  effects tiny (|Δ| ≤ 0.007). KY4: no completed trials, so no effects
  computable. | derived metric / solver failure |
| RQ3 Uncertainty | Net3 MC: mean availability 0.7736 (95% CI [0.6995, 0.8476]),
  deficit mean 39,124 s, delay mean 3420 s. KY4 MC: 0 successes, no
  success-conditioned statistics. | statistical finding / solver failure |
| RQ4 Cross-configuration | 48 h: zero paired successes (KY4 never completes). Bounded 12 h:
  20/20 both successful, paired mean availability +0.0002 (CI spanning 0)
  — essentially identical service when both complete. | derived metric |

**Overall verdict:**
- **Net3:** robust across the tested 48 h range; sensitivity concentrated
  in outage duration; uncertainty well-characterized over 20 seeded
  trials.
- **KY4:** configuration-dependent — the 48 h horizon is not feasible
  under the guarded solver; no sensitivity, uncertainty, restoration, or
  48 h cross-configuration conclusions are supported. The bounded 12 h
  design shows both setups deliver near-identical service when they
  complete, but this is bounded-horizon evidence only.

**Next task (bounded-horizon KY4 protocol):** none required — the bounded
design was executed and cross-compared. Remaining: final git audit and
report delivery.
