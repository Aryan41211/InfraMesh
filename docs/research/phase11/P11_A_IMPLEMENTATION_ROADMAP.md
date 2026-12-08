# P11-A Prioritized Implementation Roadmap

Date: 2026-12-08
Branch: `main`
Status: prioritized plan. No implementation was started in this work package.

## 1. Scope

`P11_I_ACCEPTANCE_AUDIT.md` records Phase 11 work packages A–I as complete. This roadmap does **not** reopen or claim that completed work. It prioritizes the gaps found by the P11-A audit set:

- `P11_A_RESEARCH_ARCHITECTURE_AUDIT.md`
- `P11_A_BENCHMARK_CAPABILITY_MATRIX.md`
- `P11_A_EXPERIMENTAL_INTEGRITY_AUDIT.md`
- `P11_A_SCIENTIFIC_METRIC_AUDIT.md`
- `P11_A_RQ_HYPOTHESIS_AUDIT.md`
- `P11_A_EXTERNAL_BENCHMARK_VALIDATION_STRATEGY.md`
- `P11_A_RESEARCH_PLATFORM_ARCHITECTURE.md`

Work packages below are named `P11-R*` to distinguish them from the historically completed `P11-B` through `P11-I` packages.

## 2. Priority definitions

| Priority | Meaning |
|---|---|
| P0 | Blocks defensible controlled experiments or external reproducibility. Do first. |
| P1 | Required for campaign-scale research and validation readiness. |
| P2 | Optional or gated capability; requires a separate decision before implementation. |

## 3. Roadmap

| Order | ID | Priority | Deliverable | Depends on | Definition of done |
|---|---|---|---|---|---|
| 0 | P11-R0 | Done | P11-A audit/design documentation set | — | All eight audit/design docs committed and pushed; `HEAD == origin/main`. |
| 1 | P11-R1 | P0 | Canonical `ExperimentRunRecord` model, Alembic tables, repository methods | R0 | Run identity, controls, inputs, execution status, outputs, and provenance persist for CLI/API/scenario paths; model hash excludes wall-clock metadata; restart test present. |
| 2 | P11-R2 | P0 | Artifact registry and run-scoped immutable output enforcement | R1 | Every run writes to `outputs/<campaign_id>/<run_id>/`; existing artifacts cannot be overwritten; SHA-256 index stored in DB; large solver files remain outside DB. |
| 3 | P11-R3 | P0 | Provenance unification across CLI, API, and scenario runner | R1, R2 | Equivalent runs emit the same identity fields; API no longer relies on mutable `_runs`/`_adapters` for scientific evidence; `scenario_hash="api-run"` replaced with real scenario identity. |
| 4 | P11-R4 | P0 | Comparison preflight validator | R1, R3 | Mismatched benchmark/scenario/policy/horizon/macro-step/seed/config hash/dependency config/metric version are rejected with machine-readable reasons; failed runs excluded from matched comparisons. |
| 5 | P11-R5 | P0 | Metric-version and baseline enforcement; impact-ratio decision | R1, R4 | Metric results carry version; mismatched baselines rejected or normalized; documented impact ratio either implemented with zero-denominator handling or corrected in docs; tests added. |
| 6 | P11-R6 | P1 | Statistical protocol module | R4, R5 | One CI method declared; domain-separated seed derivation; pre-registered effect thresholds stored with campaign; descriptive-only reporting enforced in templates. |
| 7 | P11-R7 | P1 | Benchmark input checksum capture and license gate | R2 | Per-run benchmark/source hashes recorded; no dataset files committed; unclear license status blocks public validation package generation. |
| 8 | P11-R8 | P1 | Research API run/comparison/campaign endpoints | R1–R4 | Existing routes remain compatible; new endpoints expose run records, artifact index, and comparison eligibility; error cases tested. |
| 9 | P11-R9 | P2 | Read-only UI for run evidence and comparisons | R8 | Frontend can inspect identity, provenance, artifact hashes, and comparison decisions; no new map/tile dependency; component tests pass. |
| 10 | P11-R10 | P2 | Transport coupling feasibility spike | R8 plus owner decision | Written decision records whether transport→power/water coupling is scientifically justified; no implementation starts without approval. |
| 11 | P11-R11 | P1 | External validation package assembly (T1/T2 only initially) | R1–R7, D-1…D-4 | Frozen revision, pinned versions, license decisions, run-scoped artifacts, provenance, and tolerance policy bundled; no external claim until reviewer evidence exists. |
| 12 | P11-R12 | P0 (release gate) | Phase 10 release blockers | Owner/security decision | Critical MapLibre advisory resolved or explicitly waived; clean artefact bundle exists; CI result verified; release authorization recorded. |

## 4. Dependency sequence

```text
P11-R0
  -> P11-R1
     -> P11-R2
        -> P11-R3
           -> P11-R4
              -> P11-R5
                 -> P11-R6
     -> P11-R7
        -> P11-R11
  -> P11-R8 -> P11-R9
               -> P11-R10 (gated)
  P11-R12 (release gate, independent of research code but blocks public claims)
```

## 5. Testing strategy for each implementation work package

No tests were run in this audit. A future implementation package must:

1. Write or update tests before or alongside behavior changes.
2. Run targeted tests first, then the relevant regression suite.
3. Record exact commands and observed outcomes in the work-package report.
4. Add provenance/security documentation where the change affects run evidence or data boundaries.
5. Use `git diff --check`, inspect the complete diff, and verify the staged file list before each commit.
6. Keep one-file commits: validate exact path, stage exact path, inspect staged diff, Conventional Commit, push to `origin/main`, verify `HEAD == origin/main`.
7. Never commit generated outputs, datasets, `.env` files, credentials, model weights, or unrelated untracked artifacts.
8. Stop and report on any push failure; do not force-push or rewrite history.

Suggested targeted commands to record when actually executed:

```powershell
python -m pytest tests/unit/<touched_module_tests>.py -q
python -m pytest tests/integration/<relevant_integration_tests>.py -q
cd frontend && npm test
```

## 6. Work-package detail

### P11-R1 — Canonical run record

- Scope: source model, persistence tables, repository methods, migration, tests.
- Evidence: `P11_A_EXPERIMENTAL_INTEGRITY_AUDIT.md` §3, `P11_A_RESEARCH_PLATFORM_ARCHITECTURE.md` §5.
- Acceptance: one record schema covers CLI, API, and scenario paths; wall-clock metadata excluded from hashes; restart persistence verified.
- Risk: additive migration could conflict with existing `RunManifest` fields; preserve backward compatibility.

### P11-R2 — Artifact registry and immutability

- Scope: artifact index table, run-scoped output path policy, write guard, tests.
- Evidence: fixed-filename overwrite risk in `P11_A_EXPERIMENTAL_INTEGRITY_AUDIT.md` §2.
- Acceptance: duplicate output directory fails; artifact SHA-256 values match files; nested solver caches excluded.
- Risk: existing CLI defaults write to `outputs/power_water/`; introduce scoped paths without deleting historical artifacts.

### P11-R3 — Provenance unification

- Scope: shared identity builder applied to API, CLI, scenario runner; remove mutable in-memory experiment state from evidence path.
- Evidence: `scenario_hash="api-run"` and in-memory registries in `P11_A_EXPERIMENTAL_INTEGRITY_AUDIT.md` §2.
- Acceptance: equivalent API/CLI/scenario runs produce the same required identity fields; historical provenance shape remains readable.
- Risk: API response compatibility; migrate additively.

### P11-R4 — Comparison preflight

- Scope: validator module, API/CLI integration, tests.
- Evidence: `P11_A_RQ_HYPOTHESIS_AUDIT.md` §6, `P11_A_SCIENTIFIC_METRIC_AUDIT.md` finding M-7.
- Acceptance: incompatible comparisons rejected; failure categories and observed intervals preserved.
- Risk: too-strict rules may block historical analyses; start advisory for existing data, required for new campaigns.

### P11-R5 — Metric integrity

- Scope: metric metadata wrapper, baseline normalization/rejection, impact-ratio decision, tests, doc correction if needed.
- Evidence: findings M-1, M-2, M-3 in `P11_A_SCIENTIFIC_METRIC_AUDIT.md`.
- Acceptance: metric version attached to results; comparisons reject version drift; baseline semantics unambiguous.
- Risk: numeric result schema changes; add metadata first.

### P11-R6 — Statistical protocol

- Scope: CI method policy, seed derivation, effect-size thresholds, campaign metadata.
- Evidence: findings M-5, M-6; `P11_A_RQ_HYPOTHESIS_AUDIT.md` §3.
- Acceptance: one declared CI method; pre-registered thresholds; no significance claims without justified assumptions.
- Risk: pre-registration requires owner/scientist decision before execution.

### P11-R7 — Benchmark input hashes and license gate

- Scope: capture runtime package benchmark hashes/metadata; license status gate; no dataset download.
- Evidence: `P11_A_EXTERNAL_BENCHMARK_VALIDATION_STRATEGY.md` §5.
- Acceptance: each run records benchmark/source hashes and license status; unclear licenses block public bundle generation.
- Risk: installed package files are external to repo; record metadata and hashes without committing data.

### P11-R8 — Research API

- Scope: run, comparison, and campaign endpoints as thin facade adapters.
- Evidence: `P11_A_RESEARCH_PLATFORM_ARCHITECTURE.md` §3–4.
- Acceptance: backward-compatible API contracts; 404/409/error cases tested.
- Risk: FastAPI schemas must remain typed and finite-number safe.

### P11-R9 — UI evidence views

- Scope: read-only run/provenance/comparison panels.
- Evidence: `P11_A_RESEARCH_ARCHITECTURE_AUDIT.md` frontend suitability note.
- Acceptance: no new tile provider; no map dependency change; accessible non-map alternative retained.
- Risk: UI should not present benchmark assets as real infrastructure.

### P11-R10 — Transport coupling feasibility

- Scope: decision spike only; no transport coupling implementation without approval.
- Evidence: RQ1 transport gap in `P11_A_RQ_HYPOTHESIS_AUDIT.md` Q-1.
- Acceptance: written decision with modeling assumptions, unit boundaries, and gating conditions.
- Risk: transport accessibility is not traffic microsimulation; do not overclaim.

### P11-R11 — External validation package

- Scope: T1/T2 bundle assembly only; T3/T4 remain gated.
- Evidence: `P11_A_EXTERNAL_BENCHMARK_VALIDATION_STRATEGY.md` §2, §4, §8.
- Acceptance: frozen revision, pinned versions, license decisions, tolerances, artifacts, and provenance in one bundle.
- Risk: no external/validation claim until independent evidence exists.

### P11-R12 — Release blockers

- Scope: dependency advisory, clean artefact bundle, CI verification, release authorization.
- Evidence: `PHASE10_RELEASE_READINESS_2026_11_24.md`, `project_status.md`.
- Acceptance: owner decision recorded; no public release claim while blockers remain.
- Risk: out of scientific scope but blocks publication and external reviewer reproducibility.

## 7. Stop gates

Stop and report before proceeding if:

- Phase 10 closure is treated as incomplete for the intended release action;
- owner/legal decisions remain unresolved for data that must be shared;
- a required identity field or artifact hash is missing from a run selected as evidence;
- a work package requires source changes while this audit-only work package is still in review;
- push to `origin/main` fails;
- proposed work would introduce an explicitly deferred technology (ML, live telemetry, microservices, SUMO, 3D, OT integration) without a phase-gate approval.

## 8. Recommended next work package

Start with **P11-R1: canonical run record** after review of this audit set. It is the prerequisite for artifact immutability, provenance unification, comparison preflight, metric-version enforcement, and external reproducibility. Do not start implementation in this work package.
