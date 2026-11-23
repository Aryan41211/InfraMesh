# InfraMesh — Phase 6–10 Execution Plan (Dependencies, Work Packages, Stop Conditions)

## 1. Dependency graph (Mermaid)

```mermaid
flowchart TD
  subgraph Gate[Phase 5 Completion Gate]
    P5G1[P5-G1: Resolve src/infraMesh vs src/inframesh duplication]
    P5G2[P5-G2: Checkpoint/recovery persistence scope decision + minimal work]
    P5G3[P5-G3: API contracts audit + transaction integrity spot checks]
  end

  P5G1 --> P5G2
  P5G2 --> P5G3

  P6[P6 Metrics and Benchmark Validation]
  P7[P7 Frontend and Digital Twin Experience]
  P8[P8 Research Validation and Experimental Evaluation]
  P9[P9 Hardening Security and Performance]
  P10[P10 Release Documentation and Readiness]

  P5G3 --> P6
  P5G2 --> P6

  P6 --> P7
  P5G3 --> P7

  P6 --> P8
  P7 --> P8

  P6 --> P9
  P7 --> P9
  P8 --> P9

  P8 --> P10
  P9 --> P10
  P6 --> P10
  P7 --> P10
```

**Notes:**
- P9 security/docs audits may start in parallel with late P6 only if file sets are disjoint (document the exception). Default is sequential after P7 churn where practical.
- P8 drafting may proceed in parallel with P7 only after P6 metric contract and experiment provenance fields are frozen (record freeze point in commit messages or docs).

## 2. Work packages

### P5-G (gate) — do first
- **P5-G1** (P0, Medium–High risk)
  - Objective: eliminate duplicate `src/infraMesh/` tree risk or formally sync with `src/inframesh/`.
  - Scope: inspect duplicates; merge unique fixes; remove or relocate duplicates; update imports.
  - Exclude: unrelated feature work.
  - Prereqs: none beyond repo access.
  - Tests: targeted pytest for touched recovery/simulation modules; full backend suite if broad.
  - Acceptance: single canonical tree for recovery/simulation code paths used at runtime; tests green for touched areas.
  - Stop if: merge requires ambiguous product decisions — document and ask owner.

- **P5-G2** (P0, Medium)
  - Objective: define minimum viable persisted recovery checkpoint scope for near-term needs or explicitly defer.
  - Scope: docs + minimal code/tests only if decided in-scope.
  - Prereqs: P5-G1 helpful but not strictly required if changes isolated.
  - Tests: extend checkpoint tests if adding validation; otherwise doc review.
  - Acceptance: written decision in `CHECKPOINT_INVENTORY_5C2.md` (or successor note) plus any implemented guards.

- **P5-G3** (P0/P1, Medium)
  - Objective: audit `simulations` and `recovery` API contracts; spot-check transaction integrity on key write paths.
  - Scope: `src/inframesh/api/routes/*`, schemas, persistence session usage patterns.
  - Prereqs: P5-G1 reduces confusion.
  - Tests: API unit/integration tests; DB tests with temp DBs.
  - Acceptance: contracts documented or tightened with passing tests; no known transaction leaks in audited paths (document any deferred findings).

### P6
- **P6-A** Metric inventory and contract (P0) — produce `PHASE_6_10_TECHNICAL_SPECIFICATIONS.md` updates as needed + code consistency fixes.
- **P6-B** Cross-domain aggregation rules (P1) — document first; implement only if cleanly supported.
- **P6-C** Experiment provenance (P1) — runners emit config hash/seed/git SHA/timestamp per contract.
- **P6-D** Sensitivity/perf methodology (P2) — docs + minimal validated hooks.

Each P6 subpackage: list exact files, run focused tests, stop on semantic disagreements (record open questions).

### P7
- **P7-A** API client/types alignment (P0)
- **P7-B** Map/assets/scenarios/simulation UI correctness (P0/P1)
- **P7-C** Recovery/metrics/conditions semantics (repair vs verified restoration) (P1)
- **P7-D** Accessibility/responsive pass vs existing audit docs (P2)

Frontend tests + `tsc --noEmit` + build required for touched scope.

### P8
- **P8-A** Research Q registry + `docs/research/*` updates (P1)
- **P8-B** Provenance-backed experiment runs (documented commands) (P1)
- **P8-C** Analysis + negative results (P1)

### P9
- **P9-A** Security audit + confirmed fixes + docs (P1)
- **P9-B** Dependency audits + justified CI tweaks (P1/P2)
- **P9-C** Runtime safety (timeouts, cleanup, logging) (P1)

### P10
- **P10-A** Install/migration/startup verification + doc fixes (P0/P1)
- **P10-B** Verification matrix execution + readiness table (P0/P1)
- **P10-C** Release notes + final sync (P1)

## 3. Parallelization opportunities (limited)
- P9-A (docs-heavy security review) may run in parallel with P6-D only if no overlapping source files edited — requires explicit file-list coordination.
- P8-A (docs) may draft while P7 implementation is in progress only if P6 metric names/contracts are frozen; do not publish final research claims until artifacts exist.
- Default recommendation: **sequential** per phase order to reduce merge/conflict risk.

## 4. Stop conditions (global)
Stop and report (do not guess) if:
- A required change implies a schema/migration not yet approved.
- A duplicate-tree resolution requires deleting files that appear referenced outside expected paths without a safe migration plan.
- Tests reveal a regression in authoritative simulation time ordering or determinism guarantees.
- Any step would require violating “no secrets committed”, “no prod DB writes”, or the one-file doc commit workflow rules stated by the user.

## 5. Expected deliverables per phase (summary)
- **P5-G:** gate decision docs + minimal code/tests as approved.
- **P6:** metric contract finalized, code/tests aligned, provenance approach documented.
- **P7:** UI honest and contract-aligned, tests/build green for scope.
- **P8:** RQ docs + reproducible artifacts references + analysis with limitations.
- **P9:** security/dependency/runtime improvements with evidence; CI changes justified.
- **P10:** readiness table + verified install/release docs.

## 6. Execution discipline (mandatory for any implementation work later)
- One logical change set per commit when doing code; for docs use the prescribed one-file commit+push pattern when publishing roadmap docs (as done in this audit set).
- Never `git add .` / `git add -A`.
- Verify `git fetch origin` and `HEAD == origin/main` after pushes when on `main`.
- Preserve untracked/local-only artifacts.
