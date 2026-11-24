# Phase 6 completion record (2026-11-24)

Branch: `main`. Each file below was committed and pushed separately; after
every push `HEAD == origin/main` was verified with `git rev-parse HEAD origin/main`.

## Honest classification

**Phase 6: COMPLETE WITH DOCUMENTED LIMITATIONS.**

Phase 6 A–D foundations are in place: metric definitions are documented with
units, inputs, aggregation and edge cases; recovery semantics remain aligned
with 5C-3; experiment artefacts now carry a deterministic provenance schema;
and existing sensitivity/robustness hooks were re-verified. No new scientific
validation, calibration or performance claim was introduced.

## Files changed and commits

- `1900e4e` `feat(experiments): add shared provenance metadata builder`
- `63ee63f` `feat(experiments): write provenance with experiment artefacts`
- `247d98e` `test(experiments): cover provenance artefact contracts`
- `9c05ee3` `test(metrics): cover recovery censoring edge cases`
- `f1a5bd1` `docs(architecture): define metrics and provenance contract`
- `6624725` `docs(roadmap): point to verified metric contracts`

Final verified state after these changes:
`HEAD == origin/main == 662472589fe6842da4c3ab46f29a30b45a43915d`.

## Exact test evidence

All commands ran from the repository root.

- `python -m pytest tests/unit/test_experiment_provenance.py -q` → **7 passed in 4.20s**.
- `python -m pytest tests/unit/test_recovery_metrics.py -q` → **10 passed in 0.31s**.
- `python -m pytest tests/unit/test_metrics.py tests/unit/test_resilience_metrics_independent.py tests/unit/test_recovery_metrics.py tests/unit/test_experiment_provenance.py -q` → **67 passed in 4.82s**.
- `python -m pytest tests/unit/test_robustness.py tests/unit/test_dependency_sensitivity_independent.py -q` → **48 passed in 4.01s**.
- `python -m ruff check` on all changed Python files → **All checks passed!**

## Acceptance criteria

- Written metric contract: `docs/architecture/METRICS_AND_EXPERIMENT_CONTRACT.md`.
- Stale-name sweep: no `time_to_restore`, `restoration_time` or `restored_at`
  in `src/inframesh` or `frontend/src`.
- Edge cases: added recovery tests for all-unverified horizons, mixed
  verified/unverified downtime, post-horizon restoration and invalid timelines.
- Experiment provenance: `git_sha` (nullable), config hash, UTC timestamp,
  rerun command, runtime/package versions and declared input bundle are now
  embedded in both experiment reports and standalone `provenance.json`.
- No calibrated real-city validation, external validation or novelty claim was
  introduced.

## Limitations carried forward

- `git_sha` is `null` when Git is unavailable and `working_tree_dirty` is
  recorded honestly; a dirty checkout is not presented as a reproducible
  release.
- Numerical reproducibility remains the documented bar (tolerance `1e-4`),
  not bitwise identity.
- `source_dataset_hashes` is empty because the current experiment consumes no
  external dataset. Benchmark provenance remains synthetic/benchmark-level.
- No performance optimisation or performance claim was made; existing
  sensitivity and robustness hooks were only re-verified.
- The historical reproducibility suite can be slow; its broader run is
  tracked separately from this focused phase gate.

## Next phase

Phase 7 frontend work may proceed against the stable API contracts recorded in
Phase 5 and the metric labels defined here. Repair completion and verified
service restoration must remain distinct in any UI changes.
