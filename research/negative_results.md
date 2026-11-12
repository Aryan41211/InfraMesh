# Negative Results — InfraMesh Research Validation

**Status:** Pre-registered negative-results plan  
**Purpose:** Document what InfraMesh does NOT claim, and where experiments may find null or negative results.  
**Principle:** Report null results as valid findings. Do not hide inconvenient runs.

---

## 1. No Physical Validation

InfraMesh is a simulation-first research testbed. It does NOT:

- Ingest live SCADA/OT telemetry
- Control real infrastructure assets
- Claim to represent exact Pune electricity, water, or transport topology
- Claim calibrated physical models
- Validate against observed city measurements

All synthetic and benchmark assets are explicitly labelled with provenance (`synthetic`, `benchmark`, `assumed`) per ADR-012 and ADR-013.

---

## 2. No Unsupported Novelty Claims

InfraMesh does NOT claim:

- Novelty without systematic related-work comparison
- That CityDigitalTwin or other comparators are outperformed
- That coupling always improves outcomes
- That dependency-aware recovery always outperforms heuristics

Candidate contributions (from `research/research_plan.md` §Candidate contribution wording) are hypotheses, not established findings:

> "InfraMesh proposes and evaluates a reproducible service-dependency co-simulation and recovery-comparison workflow across selected benchmark/synthetic electricity, water and road systems."

Use only if implementation/experiments support each phrase.

---

## 3. Expected Null Results

The following outcomes are plausible and would be reported as valid findings:

| Hypothesis | Possible Null Result |
|---|---|
| H1: Coupled analysis changes estimated disruption vs isolated-sector | No statistically significant difference in cumulative service loss |
| H2: Dependency-aware recovery improves service objective | No improvement over FIFO or shortest-duration under fixed resources |
| H3: Backup endurance/threshold changes cascade timing | Sensitivity within declared numerical tolerances |
| H4: Macro-step affects outcomes | No significant difference across tested macro-steps |

---

## 4. Predeclared Exclusions

Exclusions from analysis must be predeclared or justified with impact disclosed:

- Runs that fail to converge (solver non-convergence is never hidden)
- Out-of-memory or timeout runs
- Runs with invalid input data
- Runs excluded due to predeclared criteria

---

## 5. Replication Standards

- Independent scenario/seed replications required (not time samples)
- Paired comparisons under fixed resources
- Bootstrap at replication level where justified
- Report failures alongside successes

---

## 6. Relation to P9 Security/Release

Negative results inform P9 hardening:
- Solver non-convergence handling → error states in UI
- Dependency cycle rejection → validation feedback in scenario builder
- Benchmark unavailability → synthetic fixture fallback in adapters
