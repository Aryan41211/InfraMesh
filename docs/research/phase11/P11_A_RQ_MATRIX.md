# Phase 11 — Research Question Matrix (P11-A)

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft — for implementation planning  
**Classification:** Local research-engineering design, not external validation  

This document establishes the testable research questions for Phase 11, following the structure required by the Phase 11 mission. No hypothesis is assumed true; each is stated as a proposition to be supported or refuted by benchmark evidence.

---

## RQ1: How do interdependent electricity, water, and transport networks amplify infrastructure disruptions?

### Hypothesis
Cross-domain dependency coupling increases cumulative service loss in the consumer domain beyond the loss observed when the same disruption occurs in isolation; the amplification magnitude is bounded by the dependency strength and the duration of the upstream outage.

### Independent variables
- Upstream domain disruption type (power line outage, water pump outage, transport link closure)
- Upstream outage start time and duration
- Dependency coupling strength (partial vs full service dependency)
- Presence vs absence of cross-domain dependency edge

### Dependent variables
- Consumer-domain cumulative service deficit (service-seconds)
- Consumer-domain resilience score (area under resilience curve)
- Consumer-domain T90 restoration time
- Cross-domain impact ratio (coupled deficit / isolated deficit)

### Controlled variables
- Simulation horizon (fixed per experiment matrix cell)
- Repair-resource configuration (fixed crew counts and skills)
- Dependency configuration (fixed topology and response curves)
- Random seed (deterministic solver-backed runs; derived per-trial seeds for stochastic repeats)
- Metric definitions and aggregation method

### Required benchmark scenarios
- No-disruption control (all domains operational, full horizon)
- Single-domain power disruption (line outage, no coupling) — establishes power baseline
- Single-domain water disruption (pump outage, no coupling) — establishes water baseline
- Cross-domain power→water disruption (line outage coupled to pump) — RQ1 primary
- Cross-domain water→power disruption (pump outage coupled to power load) — RQ1 secondary
- Cascading failure scenario (sequential multi-domain disruptions)

### Evaluation metrics
- Service availability (fraction [0,1] over time)
- Cumulative service deficit (service-seconds)
- Resilience score / area under resilience curve [0,1]
- T90 restoration time (simulation seconds)
- Cross-domain impact ratio (dimensionless)

### Evidence required to accept / reject
- **Accept:** Coupled consumer-domain deficit > isolated consumer-domain deficit by a statistically meaningful margin (descriptive effect size), with the difference bounded by dependency strength and outage duration.
- **Reject:** Coupled deficit == isolated deficit within numerical tolerance, or amplification not monotonically related to dependency strength/outage duration.
- **Inconclusive:** Solver non-convergence prevents measurement; reported separately, never as zero service.

---

## RQ2: Which dependency structures contribute most to cascading service degradation?

### Hypothesis
Dependency structures with high downstream fan-out (one upstream asset serving many downstream assets) and short dependency response delays contribute most to cascading service degradation; single-supplier-single-consumer chains produce bounded degradation.

### Independent variables
- Dependency fan-out (number of consumer services per supplier service)
- Dependency response delay (time from supplier failure to consumer impact)
- Dependency strength (fraction of consumer service lost when supplier fails)
- Dependency chain length (number of sequential dependency hops)
- Topology (radial vs meshed upstream network)

### Dependent variables
- Cascading failure extent (number of distinct services degraded below 90% availability)
- Peak consumer-domain service loss rate (deficit per simulation hour)
- Total cascaded service deficit (service-seconds)
- Recovery start time for each degraded service

### Controlled variables
- Initial disruption severity (fixed outage scenario)
- Repair-resource configuration
- Simulation horizon
- Metric definitions
- Random seed

### Required benchmark scenarios
- Single-supplier single-consumer dependency (baseline chain)
- One-to-many dependency (one power bus feeding multiple water pumps)
- Many-to-one dependency (multiple power lines feeding one water pump)
- Multi-hop dependency chain (power → water → transport)
- Mesh vs radial topology comparison (IEEE 14-bus meshed vs IEEE 30/118-bus radial)

### Evaluation metrics
- Cascading failure extent (count of degraded services)
- Peak service loss rate (service-seconds/hour)
- Total cascaded deficit (service-seconds)
- Cross-domain impact ratio

### Evidence required to accept / reject
- **Accept:** High fan-out and short-delay structures produce strictly greater cascaded extent and deficit than single-chain structures under identical disruption.
- **Reject:** No statistically meaningful difference between dependency structures, or degradation inversely correlated with fan-out.
- **Inconclusive:** Solver failure on larger topologies prevents comparison; limitation documented.

---

## RQ3: How do different recovery allocation policies affect service restoration and cumulative service loss?

### Hypothesis
Dependency-aware recovery reduces total downtime and cumulative service loss compared to FIFO, shortest-duration-first, and criticality-first policies when task precedence constraints exist; when no precedence constraints exist, all policies converge to equivalent outcomes.

### Independent variables
- Recovery policy (FIFO, shortest-duration-first, criticality-first, dependency-aware)
- Task precedence structure (with vs without dependency chains)
- Repair-resource count and skill mix

### Dependent variables
- Makespan (time to complete all repair tasks)
- Total downtime (sum of asset downtime hours)
- Cumulative service loss (service-seconds across all services)
- Average resource utilization
- Time to first service restoration

### Controlled variables
- Initial failure set (identical tasks, durations, criticalities, failure times)
- Repair-resource constraints (identical crews and skills)
- Simulation horizon
- Dependency configuration
- Random seed (deterministic scheduler)

### Required benchmark scenarios
- Four-task power→water repair scenario (line 12, pump 335, water pipe, transformer) with precedence
- Same four tasks with precedence removed (control for policy structure)
- Multi-crew vs single-crew resource configurations
- Recovery-enabled simulation scenario integrated with cascade run

### Evaluation metrics
- Makespan (hours)
- Total downtime (hours)
- Cumulative service loss (service-seconds)
- Average resource utilization (fraction)
- Time to first restoration (hours)

### Evidence required to accept / reject
- **Accept:** Dependency-aware policy achieves strictly lower downtime and cumulative loss than FIFO on precedence-constrained scenarios; all policies equivalent on non-precedence control.
- **Reject:** No policy difference on precedence scenarios, or a non-dependency policy strictly outperforms dependency-aware.
- **Inconclusive:** Scheduler skill-matching limitation (documented pre-existing) contaminates comparison; reported as limitation.

---

## RQ4: Under what network and resource conditions does dependency-aware recovery outperform simpler policies?

### Hypothesis
Dependency-aware recovery outperforms simpler policies when (a) repair resources are scarce relative to task count, (b) dependency chains are long, and (c) critical tasks have long durations; it converges with simpler policies when resources are abundant or dependencies are absent.

### Independent variables
- Repair-resource availability (crew count: 1, 2, 4 crews)
- Dependency chain length (1, 2, 3 hops)
- Task duration distribution (uniform short vs mixed long/short)
- Dependency strength (partial vs full)

### Dependent variables
- Downtime reduction vs FIFO (hours, and percentage)
- Makespan reduction vs FIFO (hours, and percentage)
- Cumulative service loss reduction vs FIFO (service-seconds)

### Controlled variables
- Initial failure set and task definitions
- Simulation horizon
- Metric definitions
- Random seed

### Required benchmark scenarios
- Resource scarcity matrix: 1 vs 2 vs 4 crews × chain length 1 vs 2 vs 3
- Duration matrix: uniform-short vs mixed-long/short
- Abundant-resource control (crews ≥ tasks, all policies equivalent expected)

### Evaluation metrics
- Downtime reduction vs FIFO
- Makespan reduction vs FIFO
- Cumulative service loss reduction vs FIFO

### Evidence required to accept / reject
- **Accept:** Dependency-aware strictly outperforms FIFO under scarcity + long chains; convergence with FIFO under abundant resources.
- **Reject:** Dependency-aware never outperforms FIFO, or outperforms under conditions where theory predicts convergence.
- **Inconclusive:** Insufficient resource granularity in scheduler; limitation documented.

---

## RQ5: How sensitive are the results to disruption severity, dependency strength, available repair resources, and simulation parameters?

### Hypothesis
Outage duration (repair time) is the dominant driver of service resilience; dependency strength and repair-resource availability are secondary; simulation parameters (macro step, horizon) have negligible effect on derived metrics within documented tolerance.

### Independent variables
- Disruption severity (outage start time, outage duration)
- Dependency strength (partial vs full service dependency)
- Repair-resource availability (crew count)
- Simulation parameters (macro step duration, horizon length)

### Dependent variables
- Water resilience score
- Mean service availability
- Cumulative service deficit
- Normalized sensitivity coefficients

### Controlled variables
- All non-varied parameters held at baseline
- Random seed (derived per-trial)
- Benchmark setup (IEEE 30-bus + Net3 baseline; generalization setups secondary)

### Required benchmark scenarios
- One-at-a-time (OAT) matrix: each parameter varied at 2–3 values while others held at baseline
- Bounded 2×2 factorial: outage start × repair time (interaction test)
- Horizon sensitivity: 12 h vs 24 h vs 48 h
- Macro-step sensitivity: 15 min vs 60 min vs 180 min

### Evaluation metrics
- Normalized sensitivity coefficient (|Δmetric/metric_base| / |Δparam/param_base|)
- Effect size (absolute delta in resilience score)
- Confidence intervals for Monte Carlo means

### Evidence required to accept / reject
- **Accept:** One parameter shows normalized sensitivity ≥ 0.5 (dominant driver); others ≤ 0.1 (secondary); simulation parameters show |Δmetric| ≤ 0.01.
- **Reject:** Multiple parameters show comparable high sensitivity (no single dominant driver), or simulation parameters drive metric changes > 0.05.
- **Inconclusive:** Solver non-convergence on KY4 at 48 h (documented precedent); bounded horizon used instead.

---

## Hypothesis status summary

| RQ | Hypothesis direction | Accept condition | Current status |
|----|---------------------|------------------|----------------|
| RQ1 | Coupling amplifies consumer loss | Coupled deficit > isolated deficit meaningfully | Not yet tested in Phase 11 scope |
| RQ2 | High fan-out + short delay = most degradation | Fan-out structures strictly worse than single-chain | Not yet tested |
| RQ3 | Dependency-aware best on precedence tasks | Lower downtime/loss than FIFO on precedence; equal otherwise | Partial (existing `experiments/power_water/recovery.py` shows identical makespan on one scenario) |
| RQ4 | Scarcity + long chains favor dependency-aware | Strict outperformance under scarcity + long chains | Not yet tested |
| RQ5 | Outage duration dominant driver | Normalized sensitivity ≥ 0.5 for duration; ≤ 0.1 for sim params | Partial (existing sensitivity analysis shows repair time dominant at 0.939) |

---

## Limitations (explicit, per Phase 11 rules)

- All benchmarks are synthetic/public-network fixtures (IEEE power cases, WNTR water networks); none are calibrated to any real city.
- No claim of external validation, novelty, superiority, or physical accuracy.
- KY4 48 h runs are solver-infeasible (documented Phase 8 precedent); bounded horizons used where needed.
- Recovery scheduler does not match task `required_skill` to resource skill (pre-existing limitation, documented).
- Numerical reproducibility is within 1e-4 tolerance; manifest hash may vary at float64 epsilon.
- Statistical findings are descriptive (means, CIs); no significance claims without justified assumptions.
