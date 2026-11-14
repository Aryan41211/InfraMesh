# ML and Model Optimisation Strategy

## 1. No ML in MVP

The core challenge is infrastructure modelling and causal dependency analysis. A neural network trained on a small synthetic dataset will not make the model more credible. Establish deterministic solver baselines and validation first.

## 2. Potential later ML uses

| Candidate | Use | Minimum evidence |
|---|---|---|
| Failure/repair duration model | Estimate repair-time distribution | Credible labels, calibration and subgroup analysis |
| Demand forecasting | Time-varying service demand | Time series, temporal split, baseline, leakage controls |
| Surrogate model | Accelerate expensive simulations | Held-out topology/scenario error bounds and OOD detection |
| Anomaly detection | Flag suspicious patterns | Clear target, labelled evaluation and false-alarm analysis |
| Scenario prioritization | Rank hypothetical scenarios | Auditable criteria, calibration and bias review |

## 3. Optimisation is not ML

Recovery scheduling is first an explicit optimisation problem. Start with baselines:

1. FIFO (first reported, first repaired).
2. Shortest repair duration first.
3. Criticality-first (score fixed before experiment).
4. Dependency-aware greedy (marginal service gain per crew/time/cost).

Then evaluate OR-Tools CP-SAT for integer/binary scheduling or MILP for suitable linear formulations. CP-SAT uses integer variables/coefficients; declare scaling and rounding error for continuous hours/costs/capacities. If domain response is nonlinear, use simulation-in-the-loop heuristics or approximation and validate the discrepancy. Never call greedy globally optimal.

## 4. Objective design

A candidate objective maximizes weighted cumulative service over horizon minus repair cost and travel burden, subject to crew skills, availability, precedence, budget and other declared constraints. Weights must be explicit and sensitivity-tested. Report all objective components and distributional/fairness impacts separately.

## 5. Evaluation

Compare policies under identical scenario, network, seed and resource budgets. Report feasibility, objective components, computation time, optimality gap where meaningful, service curves, T90, critical-facility impacts and resource use. Include baseline, ablations and held-out scenarios/topologies.

## 6. Compute

Start CPU-first. Network simulation, graph algorithms and CP-SAT do not inherently require a GPU. Use GPU only if a later ML workload demonstrates measurable value.

## 7. ML acceptance gate

Require target/label definition, dataset card, provenance/sample size, proper train/validation/test split, baseline, confidence interval, leakage assessment, calibration, subgroup analysis, reproducible environment and drift/deployment plan.
