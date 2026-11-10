# Research Plan

## Candidate research questions

- **RQ1:** Under which controlled scenarios does explicit service dependency modelling materially change estimated disruption vs isolated-sector analysis?
- **RQ2:** Under fixed repair resources and travel constraints, does dependency-aware recovery outperform sector-independent heuristics on cumulative service and recovery time?
- **RQ3:** How sensitive are cascades/recovery to uncertain dependency strength, threshold, delay and backup endurance?
- **RQ4:** What adapter/synchronization contract can coordinate steady-state power snapshots, extended-period hydraulics and road accessibility without violating time/unit semantics?

## Candidate hypotheses — test, do not assume

- H1: In selected coupled scenarios, isolated-domain analysis may underestimate or misattribute downstream service loss.
- H2: Dependency-aware recovery may improve a predeclared service objective under selected constraints.
- H3: Backup endurance/threshold choices may materially change cascade timing and repair order.
- H4: Macro-step and synchronization choices may affect outcomes.

Do not report these as findings before experiments.

## Study design and baselines

A. Independent sectors: solve domains without cross-sector dependency effects.

B. Coupled sectors: same domain inputs plus explicit dependency graph/service exchange.

C. Recovery: FIFO, shortest repair duration, criticality-first, dependency-aware greedy and (later) exact/near-exact optimization.

Keep network versions, exogenous disruptions, demand, horizon, resources, budget, solver settings, seeds and metrics identical when comparing policies.

## Metrics

Service trajectories by sector/asset group; normalized resilience integral; unmet demand in native units; T90 with threshold/dwell; critical-facility availability; repair cost/travel/resource utilization/feasibility; cascade depth with service loss distinguished from physical failure; runtime and convergence rates.

## Statistical practice

Predefine primary outcomes, scenarios, seeds and policies. Use independent scenario/seed replications and paired comparisons. Report confidence intervals/effect sizes and failures. Bootstrap at scenario/seed level, not each correlated time point. Include sensitivity, ablation and negative results.

## Validity threats

Synthetic assumptions; non-local benchmark networks; solver assumptions and coupling step; unknown dependency strengths; missing calibration data; subjective recovery weights; small network generalizability. Mitigate with explicit assumptions, sensitivity, multiple benchmarks and narrowly scoped claims.

## Candidate contribution wording

“InfraMesh proposes and evaluates a reproducible service-dependency co-simulation and recovery-comparison workflow across selected benchmark/synthetic electricity, water and road systems.” Use only if implementation/experiments support each phrase.

## Paper readiness

Systematic related-work search, license review, verification/validation, predeclared outcomes, reproducible runs, baseline comparisons, sensitivity, limitations and safe artifacts are mandatory.
