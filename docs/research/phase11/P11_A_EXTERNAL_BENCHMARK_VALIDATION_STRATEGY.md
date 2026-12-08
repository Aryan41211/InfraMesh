# P11-A External Benchmark Validation Strategy

Date: 2026-12-08
Branch: `main`
Status: proposed strategy. No external validation, dataset acquisition, solver comparison, or expert review was performed in this work package.

## 1. Purpose and claim boundary

This document defines how external benchmark validation could be performed in a future work package. It does not declare validation complete.

Current repo evidence supports:

- local software verification of implemented contracts;
- bounded numerical reproducibility under pinned solver/package versions;
- synthetic/public benchmark experiments using runtime-loaded IEEE and WNTR networks.

Current repo evidence does **not** support:

- calibrated real-city or Pune infrastructure behavior;
- physical accuracy of cascade magnitude;
- novelty, superiority, or publication readiness;
- external expert review;
- independent implementation comparison;
- a clean release artefact bundle with matching git SHA, config hash, and provenance.

Basis: `docs/research/RQ_REGISTRY.md` ("Unmet Phase 8 evidence"), `docs/research/external_validation.md`, `docs/research/benchmark_licensing.md`, `docs/governance/PHASE10_RELEASE_READINESS_2026_11_24.md`.

## 2. Validation tiers

| Tier | Goal | Method | Current status | Evidence required to pass | Blocking conditions |
|---|---|---|---|---|---|
| T0 Internal software verification | Confirm code implements declared contracts and fails safely. | Existing pytest/Playwright suites; targeted unit/integration tests. | DOCUMENTED in phase records; not rerun in this audit. | Targeted tests pass on the frozen checkout; exact commands and outputs recorded. | None for local engineering; do not call this external validation. |
| T1 Solver-reference verification | Confirm pandapower/WNTR outputs match independent published reference values. | Compare IEEE 30-bus bus voltages/line loadings/power balance and Net3 pressures/flows/tank levels against published case solutions or direct EPANET output. | NOT EXECUTED. `external_validation.md` §3.1–3.3. | Pre-registered tolerances; pinned solver versions; input hashes; output artifacts; failures reported separately. | License clarity; reference values with verified provenance; same units and demand model (PDD vs DDA). |
| T2 Controlled benchmark replication | Confirm isolated-vs-coupled and recovery results reproduce from frozen provenance. | Fresh runs of `python -m inframesh.experiments.power_water.cli` and scenario/policy harnesses with seed/config identity captured. | LOCAL REPRODUCIBILITY DOCUMENTED; independent replication NOT EXECUTED. | Matching metric values within declared tolerance; matching identity fields; run-scoped artifact hashes. | Dirty working tree; missing identity; overwritten artifacts. |
| T3 Independent implementation comparison | Confirm results are not artifacts of InfraMesh's own solver path. | Reproduce same scenarios with an independent implementation (e.g., MATPOWER-class power solver or direct EPANET tooling) under matched topology, units, and disruption. | NOT EXECUTED. | Cross-implementation delta table; documented modeling equivalences; reviewer sign-off. | External partner/environment; version and unit alignment. |
| T4 External data/expert review | Assess relevance and plausibility beyond synthetic fixtures. | Licensed utility data or structured expert review; no SCADA/OT access. | NOT EXECUTED. | Data agreement; provenance/calibration record; reviewer report; explicit limitations. | Owner/legal approval; licensed dataset availability; no real critical-asset disclosure. |
| T5 Release artefact bundle | Let an independent reviewer recreate a reported result from one coherent package. | Bundle code revision, lock snapshot, dataset metadata/hashes, config, provenance, commands, outputs, and checks. | BLOCKED: Phase 10 record notes no clean bundle. | `HEAD == origin/main`; clean tree; matching git SHA/config hash/provenance; CI or recorded reproducible environment. | Unresolved critical MapLibre advisory; unverified CI; no clean bundle. |

## 3. Claim-to-evidence matrix

| Claim candidate | Current classification | Required validation evidence | May be stated now? |
|---|---|---|---|
| "Power flow converges on IEEE 30-bus" | Local benchmark observation | T1 plus independent reference comparison for external framing | Only as local benchmark evidence. |
| "WNTR Net3 hydraulics converge" | Local benchmark observation | T1 with verified EPANET/Net3 reference values | Only as local benchmark evidence. |
| "Coupling increases consumer service loss in the tested power-water benchmark" | Local controlled observation | T2 with frozen identity; T3 for independence | Only as bounded local result. |
| "Dependency-aware recovery is superior" | Not evaluated | Decisive RQ3/RQ4 runs with pre-registered thresholds and independent replication | No. |
| "Results generalize across topologies" | Partial local evidence | Held-out benchmark matrix with successful matched runs and failures disclosed | No general claim; only tested setups. |
| "InfraMesh models Pune or a real city" | Unsupported | Licensed real data, calibration, and expert review (T4) | No. |
| "Externally validated / physically accurate" | Unsupported | T1–T4 evidence plus reviewer package | No. |
| "Novel / superior to other platforms" | Unsupported | Systematic related-work review plus T3/T4 and statistical evidence | No. |

## 4. Pre-registered validation protocol

1. **Freeze scope.** Select exact benchmark IDs from `src/inframesh/experiments/benchmark_registry.py`; record source, version, license notes, canonical URL, access date, and verification depth. Do not add new datasets in this work package.
2. **Freeze code and environment.** Record `HEAD`, clean/dirty state, Python version, platform, package versions, and dependency lock snapshot. Refuse to start on a dirty or unsynchronized checkout.
3. **Freeze experiment identity.** Benchmark ID, scenario ID, policy ID, config hash, code revision, seed, horizon, macro-step, metric version, and start/completion timestamps must be captured before result comparison.
4. **Define tolerances.** Pre-register absolute/relative tolerances for each metric and a solver-failure policy. Infeasible or failed runs are reported separately, never as zero service.
5. **Execute in isolated output directories.** Use run-scoped directories and record SHA-256 hashes for report, service curves, provenance, config snapshot, and any reference input metadata.
6. **Compare to the independent reference.** Normalize units and demand models first. Report every mismatch, including sign, magnitude, and suspected cause.
7. **Reproduce.** Repeat the exact command from provenance in a fresh process; compare identity fields and metric values within the declared tolerance.
8. **Review.** Package evidence for an independent reviewer; do not interpret reviewer silence as approval.
9. **Publish only after owner/legal decision.** Licensing and release gates remain explicit.

## 5. License and data governance gates

The benchmark registry records provenance and license metadata, but `docs/research/benchmark_licensing.md` flags unresolved items:

- IEEE 14/30/118-bus case data: redistribution and commercial-use terms unclear; owner/legal review required.
- pandapower software: BSD 3-Clause per project documentation, but installed package metadata does not declare a license.
- WNTR software: installed metadata reports Revised BSD; project documentation states MIT; discrepancy unresolved.
- WNTR `.inp` example datasets: loaded at runtime and not committed; separate dataset review required.
- SimBench: ODbL/DCL/GFDL with share-alike obligations; deferred.

Rules for any future validation work:

- package software licenses do not automatically cover bundled datasets;
- no benchmark files are downloaded, committed, redistributed, or published without owner/legal approval;
- no OSM tile scraping or bulk downloads;
- transformations must be scripted, versioned, and hashed;
- metadata/abstract-level source checks must not be described as full-text review.

## 6. Required owner/external decisions

| ID | Decision | Source |
|---|---|---|
| D-1 | Approve IEEE case-data use despite unclear redistribution/commercial terms, choose another power benchmark, or defer public claims. | `benchmark_licensing.md` §7 |
| D-2 | Resolve WNTR software license discrepancy (Revised BSD vs MIT). | `benchmark_licensing.md` §7 |
| D-3 | Review WNTR `.inp` dataset license or select another water benchmark. | `benchmark_licensing.md` §7 |
| D-4 | Decide SimBench integration after license review; remain deferred otherwise. | `benchmark_licensing.md` §7 |
| D-5 | Commission independent implementation comparison and identify partner. | `external_validation.md` §7 |
| D-6 | Commission external expert review and identify reviewer. | `external_validation.md` §7 |
| D-7 | Pursue licensed utility dataset only with data-owner approval; no SCADA/OT integration. | `external_validation.md` §7 |
| D-8 | Authorize public release only after clean artefact bundle and dependency-security gate are resolved. | `PHASE10_RELEASE_READINESS_2026_11_24.md`, `project_status.md` |

## 7. Stop conditions

Stop the validation work package and report if any of the following occur:

- license or redistribution status is unresolved for a dataset that must be shared;
- reference values cannot be traced to a verified source and exact version;
- solver versions differ from the pinned environment and no equivalence study is declared;
- dirty working tree, unsynchronized `HEAD`/`origin/main`, or missing provenance;
- comparison preflight fails on benchmark/scenario/policy/horizon/seed/metric version;
- an unresolved critical/high security advisory blocks release publication;
- push to `origin/main` fails for any committed deliverable.

## 8. Validation package checklist

Future evidence bundle should contain:

- [ ] frozen code revision and clean-tree statement;
- [ ] dependency lock snapshot and package versions;
- [ ] benchmark registry extract with source/version/license/verification depth;
- [ ] pre-registered tolerances and failure policy;
- [ ] run-scoped artifacts with SHA-256 hashes;
- [ ] `provenance.json` with identity, rerun command, and environment;
- [ ] independent reference values and their provenance;
- [ ] comparison table with deltas and unresolved mismatches;
- [ ] reviewer report, if external review is commissioned;
- [ ] owner/legal decision record for licensing and release.

## 9. Guardrails for reporting

Use "local benchmark evidence" or "bounded reproducibility check" for current results. Do not use "externally validated", "physically accurate", "calibrated city model", "novel", "superior", or "paper-ready" until the corresponding tier is evidenced and approved.
