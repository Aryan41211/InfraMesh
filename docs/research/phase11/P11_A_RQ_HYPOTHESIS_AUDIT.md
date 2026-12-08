# P11-A Research Question and Hypothesis Audit

Date: 2026-12-08
Branch: `main`
Scope: audit/design only. This document audits the registered Phase 11 research questions against current implementation and evidence. It does not replace `P11_A_RQ_MATRIX.md`, which remains the canonical hypothesis registration.

## 1. Evidence convention

| Label | Meaning |
|---|---|
| IMPLEMENTED | Harness or primitive exists in current source. |
| LOCAL EVIDENCE | A repository phase record reports a bounded, synthetic/public-benchmark observation; not external validation. |
| NOT DECISIVELY TESTABLE | Current harness cannot isolate all variables in the registered hypothesis. |
| NOT EVALUATED | No repository evidence supports a directional conclusion. |
| UNSUPPORTED CLAIM | The wording implies evidence that is explicitly absent. |

Primary references: `docs/research/phase11/P11_A_RQ_MATRIX.md`, `docs/research/RQ_REGISTRY.md`, `docs/research/phase11/P11_G_RESEARCH_METHODOLOGY.md`, `docs/research/phase11/P11_G_*` reports.

## 2. Hypothesis-to-capability crosswalk

| RQ | Registered hypothesis (condensed) | Current implementation support | Evidence status | Decidable now? | Audit verdict |
|---|---|---|---|---|---|
| RQ1 | Cross-domain coupling amplifies consumer service loss beyond isolated operation; magnitude bounded by dependency strength and outage duration. | `experiments/power_water/runner.py` / `generic_runner.py` run isolated vs coupled power→water; `coupling/pump_power.py` implements ON/OFF pump-power rule; `scenarios/scenario.py` + `scheduling.py` schedule disruptions. No water→power or transport→power/water runner found. | LOCAL EVIDENCE for power→water only: `RQ_REGISTRY.md` records coupled water resilience ~0.6656 vs isolated 1.0 and additional deficit ~57,788.7454 service-seconds; `P11_G_BENCHMARK_CATALOGUE.md` records topology-dependent cascade manifestation. | Partial | NOT DECISIVELY TESTABLE as written. Narrow RQ1 to power→water, or add water→power/transport coupling before claiming the full RQ is answered. |
| RQ2 | High downstream fan-out and short dependency delays cause the most cascading degradation; simple chains are bounded. | `dependencies/response.py` supports LINEAR/STEP/PROPORTIONAL/ASSUMED_CUSTOM; `dependencies/evaluator.py` supports fail/restore hysteresis, delay, and `last`/`min` aggregation; `domain/graph.py` validates DAG order. No fan-out/chain-length/topology matrix harness found beyond registered benchmark setups. | NOT EVALUATED for fan-out or chain length. `RQ_REGISTRY.md` RQ1-2 gives bounded observations about islanding pairs and pump rating, not a fan-out law. | No | NOT EVALUATED. Instrument fan-out, delay, and chain length as explicit independent variables before testing. |
| RQ3 | Dependency-aware recovery lowers downtime and cumulative loss vs FIFO/shortest-duration/criticality-first when precedence constraints exist; policies converge without precedence. | `recovery/policy.py` implements all four policies; `experiments/power_water/policy_comparison.py` runs controlled schedule comparisons with identical tasks/resources/seed and records identity/effect sizes. `scenarios.py` adds a recovery-enabled scenario path. | LOCAL EVIDENCE for harness operation; no empirical directional result is claimed in `P11_G_RECOVERY_POLICY_COMPARISON.md`. `RQ_REGISTRY.md` notes an older scenario showed identical makespan for one case. | Partial | NOT EVALUATED. Harness exists, but the registered precedence/no-precedence acceptance test has not been reported as decisive. Skill-matching limitation contaminates strict interpretation. |
| RQ4 | Dependency-aware recovery wins when crews are scarce, chains are long, and critical tasks are long; converges with abundant resources or no dependencies. | `experiments/power_water/sensitivity_matrix.py` varies crews at 1/2/4. No chain-length axis and no abundant-resource control (`crews >= tasks`) found. Dependency strength is bounded to isolated (0.0) vs coupled (1.0). | NOT EVALUATED for the stated three-way interaction. `P11_G_SENSITIVITY_ANALYSIS.md` documents expected behavior, explicitly not results. | No | NOT DECISIVELY TESTABLE. Resource scarcity axis exists; chain length and abundant-resource control are missing. |
| RQ5 | Outage duration is the dominant resilience driver; dependency strength and crews are secondary; simulation parameters have negligible effect within tolerance. | `experiments/power_water/sensitivity.py` OAT; `uncertainty.py` Monte Carlo; `interaction.py` 2×2 outage×repair; `sensitivity_matrix.py` horizon/crew/strength bounds. | LOCAL EVIDENCE: `RQ_REGISTRY.md` records repair-time normalized sensitivity 0.939, outage start 0.189–0.220, and Net3/KY4 bounded results. | Partial | PARTIAL LOCAL EVIDENCE. Macro-step sensitivity and intermediate dependency strength are not fully covered; do not generalize beyond bounded setups. |

## 3. Acceptance-criterion audit

| RQ | Registered accept/reject rule | Scientific adequacy | Required tightening |
|---|---|---|---|
| RQ1 | Accept if coupled deficit exceeds isolated by a "statistically meaningful margin" and tracks dependency strength/outage duration. | "Meaningful" is undefined; strength has only two levels; no significance procedure declared. | Pre-register an absolute effect threshold and tolerance band; restrict strength claims to ON/OFF or implement intermediate strengths. |
| RQ2 | Accept if high fan-out/short-delay structures produce strictly greater extent/deficit than single-chain structures. | No operational definition of fan-out buckets or delay range in the harness. | Define fan-out levels, delay levels, chain lengths, and held-out topology before execution. |
| RQ3 | Accept if dependency-aware is strictly lower on precedence tasks and equivalent on non-precedence control. | "Strictly lower" has no tolerance; scheduler skill-matching limitation can dominate. | Define numerical tolerance and include/exclude skill matching as an explicit treatment; report failures separately. |
| RQ4 | Accept if dependency-aware outperforms FIFO under scarcity+long chains and converges under abundance. | Two required axes are absent; convergence has no tolerance. | Add chain-length and abundant-resource axes; define convergence band. |
| RQ5 | Numeric thresholds exist (sensitivity >= 0.5 dominant, <= 0.1 secondary, simulation-parameter delta <= 0.01). | Most concrete rule, but tolerances and solver-failure handling need pairing with identity preflight. | Freeze the rule before run; require matched successful runs and report infeasible cells separately. |

## 4. Claim-boundary findings

| ID | Finding | Evidence | Verdict |
|---|---|---|---|
| Q-1 | RQ1 names transport, but transport is not coupled into any power/water experiment runner. | `adapters/transport/transport_adapter.py` exists; no transport coupling wiring found in `experiments/power_water/` or `coupling/`. | UNSUPPORTED CLAIM if RQ1 is reported as answered across electricity, water, and transport. |
| Q-2 | RQ2 assumes a dependency-strength continuum, but current coupling is binary ON/OFF. | `coupling/pump_power.py`; `P11_G_SENSITIVITY_ANALYSIS.md` §1.3. | Only isolated-vs-coupled bounds can be claimed. |
| Q-3 | RQ3/RQ4 policy comparisons are schedule-level unless explicitly run through a coupled simulation scenario. | `policy_comparison.py` computes scheduler metrics; `scenarios.py` provides a narrower recovery-enabled scenario. | Do not equate schedule makespan/downtime with verified service restoration. |
| Q-4 | `P11_G_*` reports intentionally state "expected behaviors, not results". | `P11_G_RECOVERY_POLICY_COMPARISON.md` §4.1; `P11_G_SENSITIVITY_ANALYSIS.md` §1. | None of these documents can be cited as evidence that a hypothesis was accepted. |
| Q-5 | Phase 8 explicitly records unresolved external validation and independent comparison needs. | `RQ_REGISTRY.md` "Unmet Phase 8 evidence"; `external_validation.md`. | All RQ statuses remain local-engineering evidence only. |
| Q-6 | Historical artifacts predate the current provenance schema cannot be retroactively treated as identity-complete. | `RQ_REGISTRY.md` artifact-provenance note. | Use fresh runs with frozen identity for any future hypothesis decision. |

## 5. Recommended status register

| RQ | Recommended status for external communication | Safe statement |
|---|---|---|
| RQ1 | Partial local evidence, narrowed to power→water | "In the IEEE/WNTR benchmark path, coupled operation produced greater water-service loss than isolated operation in recorded local runs." |
| RQ2 | Not evaluated | "The dependency evaluator supports the required primitives, but the fan-out/delay hypothesis has not been tested." |
| RQ3 | Harness implemented; hypothesis not evaluated | "A controlled four-policy schedule comparison harness exists; no directional superiority claim is made." |
| RQ4 | Not decisively testable | "Crew-count sensitivity is available; chain-length and abundance controls are still required." |
| RQ5 | Partial local evidence | "Repair duration was the dominant driver in bounded Net3 robustness runs; results do not extend to untested topologies or horizons." |

## 6. Preconditions before any future hypothesis decision

1. Freeze metric version, code revision, benchmark IDs, scenario IDs, policies, seeds, horizons, and macro-step in a canonical run record.
2. Run only cells that pass a comparison preflight; report infeasible/failed cells separately.
3. Pre-register effect thresholds and tolerances before examining outcomes.
4. Separate descriptive local evidence from external validation and expert review.
5. Narrow or reword RQ1/RQ2 until transport and intermediate dependency strength are actually implemented, or implement those capabilities first.
6. Do not cite expected-behavior sections of `P11_G_*` documents as empirical results.
