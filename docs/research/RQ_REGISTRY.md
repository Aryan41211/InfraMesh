# Research question registry (Phase 8)

Date: 2026-11-24. Branch: `main`. This registry consolidates research
questions already answered or explicitly deferred in existing reports. It is
**not** a claim of external validation, publication readiness or novelty.

## Evidence conventions

- **observation** — directly recorded solver/run artifact.
- **derived metric** — statistic computed from observations.
- **statistical finding** — descriptive statistic or CI; not significance.
- **solver failure** — incomplete run, reported separately, never as zero service.
- **model assumption** — structural modelling choice; not a physical claim.
- **not evaluated** — no repo evidence in the referenced phase.

All benchmarks are synthetic/public-network experiments (IEEE power cases and
WNTR water networks). No calibrated city twin, real utility data, SCADA/OT
integration or independent expert review is claimed.

## P3 robustness/sensitivity questions

| ID | Question and classification | Variables / controls | Metrics | Repeats and statistics | Status and evidence | Limitations |
|---|---|---|---|---|---|---|
| RQ3-1 | Do benchmark setups complete the intended 48 h horizon, and how are failures distributed? (observation / solver failure) | Network setup (Net3, KY4), outage/repair parameters; common seed 42 for baseline controls | Completion count, failure category, last valid time, observed/unobserved interval | OAT, MC and paired designs; failures reported separately, no averaging away | Answered for tested setups: Net3 completed all tested 48 h cases; KY4 completed none at 48 h (`robustness_sensitivity.md` §9). | Failure is solver non-convergence under the guarded setup, not a physical cascade conclusion. |
| RQ3-2 | Which parameters influence delivered water service, and by how much? (derived metric) | One-factor perturbations of outage start/duration, thresholds, exponent, model and macro step; Net3 baseline | Mean availability, cumulative deficit, delay, delta from baseline | OAT trials; descriptive deltas, no significance claim | Answered for Net3: outage duration dominates (|Δ mean availability| up to 0.334); other tested factors ≤0.007. KY4 not computable at 48 h (`robustness_sensitivity.md` §9). | ON/OFF coupling and assumed ranges constrain interpretation. |
| RQ3-3 | How does service vary over repeated seeded trials? (statistical finding) | Explicit scenario ranges; master seed with derived per-trial seeds | Resilience/availability, deficit, delay, 95% CI | 20 seeded MC trials per setup; success-conditioned statistics only | Answered for Net3 (mean availability 0.7736, 95% CI [0.6995, 0.8476]); KY4 had zero successful 48 h trials (`robustness_sensitivity.md` §9). | Reproducibility is numerical within documented tolerances, not external validity. |
| RQ3-4 | Do Net3 and KY4 differ under matched sampled configurations? (derived metric / solver failure) | Common random numbers; 48 h and bounded 12 h designs | Paired mean availability difference, paired success count, CI | 20 paired trials | Bounded answer: at 48 h zero paired successes; at 12 h 20/20 successful and paired mean availability +0.0002 with CI spanning zero (`robustness_sensitivity.md` §9). | 12 h result is bounded-horizon evidence only. |

## P1 benchmark-generalization questions

| ID | Question and classification | Variables / controls | Metrics | Repeats and statistics | Status and evidence | Limitations |
|---|---|---|---|---|---|---|
| RQ1-1 | Do coupling mechanisms behave consistently across topologies/sizes? (observation) | IEEE 14/30/118-bus + WNTR Net3; fresh networks each run; seed 42 | Registration/evaluation success, cascade occurrence, resilience loss | 48 h full runs plus 4 h short-horizon runs; descriptive | Partially answered: mechanism works across all setups, cascade manifestation is topology/contingency dependent (`benchmark_generalization.md` §§3, 6). | Single-line outage and one pump coupling; no general topology theorem. |
| RQ1-2 | How do network characteristics influence cascades? (observation / model assumption) | Specific line-bus islanding pairs, water network, pump rating | Cascade occurrence, resilience loss, additional deficit, power mean service | Three benchmark setups, seed 42; descriptive | Answered for tested cases: islanding pair drives occurrence; water network/pump rating drive magnitude (`benchmark_generalization.md` §6). | Not a radial-vs-meshed universal rule; no physical validation. |
| RQ1-3 | Does resilience/recovery carry over across benchmark topologies? | Recovery scheduler configuration | Recovery metrics from baseline | Not evaluated in Phase 1 | Not evaluated (`benchmark_generalization.md` §6 RQ3). | Requires separate experiments before any transfer claim. |
| RQ1-4 | Do sensitivity/uncertainty results carry over across topologies? | Coupling-model parameters | Sensitivity coefficients | Not evaluated in Phase 1 | Not evaluated (`benchmark_generalization.md` §6 RQ4). | Phase 3 results cover Net3/KY4, not all benchmark topologies. |
| RQ1-5 | What model limitations bound the results? (model assumption) | ON/OFF capacity rule, single pump, single-line outage | Qualitative limits | N/A | Documented: topology dependence, single coupling, binary capacity rule (`benchmark_generalization.md` §6 RQ5). | Must accompany any interpretation of cascade magnitude. |

## Unmet Phase 8 evidence

The following remain **not evidenced** and are blockers for any strong P8
completion claim:

1. External validation against independent real-world data or expert review.
2. Independent comparison with another implementation under identical scenarios.
3. Prompt 3 comparability rerun with current code and frozen provenance.
4. Peer-reviewed novelty or superiority claims.
5. A release-wide artefact bundle whose git SHA, config hash and standalone
   `provenance.json` all correspond to the same clean checkout.

Artefact provenance from Phase 6 establishes traceability for new CLI runs; it
does not retroactively validate historical reports that predate that schema.

## Phase 8 local evidence (2026-11-24)

The engineering scope of Phase 8 has a local, repository-only evidence path:
`docs/research/PHASE8_REPRODUCIBILITY_2026_11_24.md` records two seeded
bounded CLI reruns with identical scientific metric sections and manifest
hashes, plus provenance fields (`git_sha`, seed-bearing config and
`config_hash`, timestamp, explicit rerun command, package versions). It also
records a standard 48 h baseline rerun with current code that reproduced the
historical metrics (`coupled water resilience 0.6656`, `loss 0.3344`,
`additional deficit 57788.7454 service-seconds`). The fresh-process check was
bounded to 4 h with an explicit configurable timeout and passed. This is
**numerical reproducibility verification**, not external validation.

Phase 8 classification remains **COMPLETE WITH DOCUMENTED LIMITATIONS for
local engineering evidence only**. The five unmet evidence items above remain
unevidenced, and external validation remains **NOT COMPLETE**. No novelty,
superiority, publication readiness or calibrated real-city claim is made.
