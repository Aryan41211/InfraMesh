# Experiment Protocol

## Pre-registration inside the repository

Before primary experiments, version the RQs/hypotheses, outcomes, network cases, scenario IDs, seeds, parameters, policies, resources, solver versions, horizon, macro-step, exclusions and analysis code.

## Experiment groups

- E0 domain verification: reference power/water cases and road graph tests.
- E1 isolated baseline: independent domains under same exogenous events.
- E2 coupled baseline: same inputs with service dependency edges active.
- E3 sensitivity: threshold, response slope, delay, backup endurance and macro-step.
- E4 recovery: FIFO, shortest-duration, criticality-first, dependency-aware greedy; optimizer later.
- E5 robustness: alternate benchmarks/topologies and held-out scenarios.

## Run manifest

Store scenario ID/version/hash; network IDs/file hashes; transform commit; model/schema; dependency config hash; seed; coordinator/adapter/solver versions; OS/runtime; solver options; macro-step/horizon; wall-clock start/end; status/warnings/output hashes.

## Paired comparison

Keep scenario, network, demand, failure events, resources, seed and horizon fixed across policies. Change only tested policy. Policy-driven event trajectory differences are outcomes, not reasons to alter exogenous inputs.

## Primary outcomes

Cumulative service per domain; sustained T90; unmet demand in native units; critical-facility service deficit; resource feasibility/use. Secondary: affected assets, cascade depth, runtime, convergence, travel distance/cost and distributional inequality.

## Analysis

Use independent scenario/seed replications, not time samples as independent observations. Report mean/median, spread, confidence intervals and effect sizes as appropriate; analyse within-pair differences. Bootstrap at replication level where justified. Describe practical magnitude, not just p-values.

## Sensitivity/ablation

Vary dependency threshold/strength, backup duration/capacity, repair duration, demand, road closure/travel penalty, macro-step and dependency class presence. Ranges need evidence or explicit hypothetical labels.

## Failure policy

Record failed/non-convergent runs and retries. Do not hide inconvenient runs. Exclusions must be predeclared or justified with impact disclosed.
