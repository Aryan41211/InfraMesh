# Risk Register

Review each phase gate. Severity/likelihood remain qualitative until evidence supports numeric scores.

| ID | Risk | Impact | Required control/evidence |
|---|---|---|---|
| R-01 | Benchmark topology misrepresented as Pune infrastructure | Critical factual error | Separate layers, labels, UI warnings, provenance exports |
| R-02 | Incompatible solver/native library versions | Build/runtime failure | P0 matrix, lockfiles, clean install CI |
| R-03 | Inconsistent solver time semantics | Invalid causal sequence | One clock authority, adapter contracts/tests |
| R-04 | Cyclic dependencies oscillate/hang | Unstable run | Reject cycles in MVP; future bounded convergence |
| R-05 | Dataset license unclear | Rights/release blocker | Per-artefact license review and source register |
| R-06 | OSM tile service bulk/offline misuse | Access/service harm | Licensed provider or self-host; policy check |
| R-07 | Synthetic assumptions presented as empirical results | Misleading research | Provenance labels, assumptions, sensitivity |
| R-08 | Unsupported novelty claim | Weak paper | Systematic review and comparator matrix |
| R-09 | Single scenario/seed drives conclusion | Fragile result | Paired multi-scenario/seed experiments, intervals |
| R-10 | Poor service metric hides shortages/surplus | Invalid score | Unit-aware definitions; cap satisfaction at 1 |
| R-11 | Malicious import causes code execution/DoS | Security incident | Strict schemas, no executable code, quotas/sandbox |
| R-12 | Sensitive critical infrastructure exposed | Public safety risk | Synthetic/generalized data; release review |
| R-13 | Dependency thresholds/backup assumptions unsupported | Wrong cascade | Explicit assumptions, sensitivity, hysteresis |
| R-14 | CRS/geometry/topology errors | Wrong map/routes | CRS tests, level separation, geometry QA |
| R-15 | Scope creep (ML/3D/microservices) | Delivery failure | Phase gates; defer optional technology |
| R-16 | Sources/versions/licenses change | Stale decisions | Re-check at P0 and release |
| R-17 | Optimizer returns infeasible/unfair schedule | Bad recovery result | Constraints, baseline comparison, fairness metrics |
| R-18 | T90 threshold jitter/ambiguity | Misleading recovery time | Predefine threshold/dwell; report not recovered |

## Stop conditions

Pause if source licensing cannot be established, simulation timing/units are unresolved, sensitive real infrastructure data is proposed, solver non-convergence is unexplained, or a critical security flaw exists.
