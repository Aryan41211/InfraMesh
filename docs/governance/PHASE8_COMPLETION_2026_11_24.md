# Phase 8 completion record (2026-11-24)

Branch: `main`. Each file below was validated, committed and pushed
separately; after every push `HEAD == origin/main` was verified with
`git rev-parse HEAD origin/main`. No branch, tag, release or deployment was
created.

## Honest classification

**Phase 8: COMPLETE WITH DOCUMENTED LIMITATIONS for local engineering
evidence only.**

The local research-engineering scope is complete: the research-question
registry exists, CLI artefacts now record the effective rerun command, two
fresh bounded end-to-end runs produced identical scientific sections and
manifest hashes, and the fresh-process reproducibility check passes with a
bounded configuration and explicit timeout. This is **numerical
reproducibility verification**, not external validation. External validation,
independent implementation comparison, Prompt 3 comparability rerun,
peer-reviewed novelty/superiority, and a clean-release artefact bundle remain
**NOT EVIDENCED**.

## Completed work

### Research registry and provenance discipline

- Added `docs/research/RQ_REGISTRY.md` with variables, controls, metrics,
  repeat/statistics labels, status and limitations for existing P3 and P1
  questions.
- Corrected the documented standard reproduction command and its provenance
  reference.
- Added a failing contract test requiring the CLI rerun command to use the
  effective parsed arguments.
- Implemented `_build_rerun_command(args)` and passed it into
  `build_provenance()`, so bounded/custom runs no longer advertise the
  default 48 h command.
- Added a test that the experiment report exposes the effective seed,
  manifest hashes and standalone provenance identity.
- Bounded the fresh-process reproducibility test to a 4 h configuration with
  an environment-configurable timeout, replacing the historical 120 s
  timeout failure with a practical local check.
- Removed two redundant f-string prefixes found by `ruff`.

### Bounded end-to-end evidence

Two fresh CLI invocations used the same scientific configuration and seed,
with different output directories. Both exited 0 in 90.95 s and 91.63 s.
Their `config`, `isolated`, `coupled`, `comparison` and `manifest_hashes`
sections were identical. The isolated and coupled water manifest hashes were
`8d9b20ad…503f5c` and `11fad78f…d20291` respectively.

The standard 48 h baseline was also rerun with current code and exited 0 in
1039.26 s. It reproduced the historical metrics: isolated/coupled water
resilience `1.0`/`0.6656`, resilience loss `0.3344`, additional deficit
`57788.7454` service-seconds and coupled T90 `111240.0` simulation seconds.
Those values are local numerical reproducibility evidence only. Full values,
commands, provenance hashes and interpretation are in
`docs/research/PHASE8_REPRODUCIBILITY_2026_11_24.md`.

### Documentation alignment

- Research evidence classification was recorded in `RQ_REGISTRY.md`.
- The metrics/experiment contract now states that the standard CLI rerun
  command reflects effective arguments and points to the Phase 8 evidence.

## Files changed and commits

Phase 8 groundwork, made before the Phase 7 completion record:

- `b50625a` `docs(research): consolidate research question registry`
- `b2db544` `docs(research): correct reproduction command and provenance reference`

Phase 8 implementation and evidence after the Phase 7 gate:

- `481607c` `test(experiments): require effective CLI rerun command`
- `9bc02e5` `fix(experiments): record effective CLI rerun command`
- `b6317df` `test(experiments): cover manifest report artifact contract`
- `d387e17` `test(experiments): bound fresh-process reproducibility case`
- `c0d2ba5` `docs(research): record phase 8 reproducibility evidence`
- `13e76c6` `style(tests): remove redundant f-string prefixes`
- `21e171c` `docs(research): classify phase 8 local evidence`
- `4b6179a` `docs(architecture): align provenance verification evidence`

Evidence additions made after the initial completion record was created:

- `706fe2e` `docs(research): record full baseline rerun`
- `bd289e4` `docs(research): record baseline rerun outcome`
- `3d5c614` `docs(governance): include full baseline evidence`
- `02af50d` `test(provenance): cover clean-tree Git probe`
- `3be35f5` `fix(provenance): report clean Git checkouts correctly`
- `cf82c98` `docs(research): trace historical dirty-flag gap`

Immediately before this completion record:
`HEAD == origin/main == 4b6179a8d57df8a7e99a590b4d4840ba076f0f2d`.

## Exact test and run evidence

All commands ran from the repository root unless noted.

- Red test at `481607c`:
  `python -m pytest tests/unit/test_experiment_provenance.py -q` →
  **1 failed, 7 passed in 5.13s** because provenance still emitted the
  default 48 h command.
- After the implementation at `9bc02e5`, the same command →
  **8 passed in 5.39s**.
- After the report-contract test at `b6317df`, the same command →
  **9 passed in 4.67s**.
- `python -m pytest tests/unit/test_reproducibility_independent.py::test_fresh_process_reproducibility -q`
  at `d387e17` → **1 passed in 83.67s**.
- `python -m pytest tests/unit/test_experiment_provenance.py tests/unit/test_experiment_config.py tests/unit/test_robustness.py tests/unit/test_phase3_experiments.py tests/unit/test_recovery_metrics.py -q`
  → **77 passed in 4.65s**.
- `ruff check src/inframesh/experiments/power_water/cli.py tests/unit/test_experiment_provenance.py`
  → **All checks passed!**
- `ruff check tests/unit/test_reproducibility_independent.py tests/unit/test_experiment_provenance.py src/inframesh/experiments/power_water/cli.py`
  initially found **2 F541 errors** in the older baseline-print lines; after
  the isolated style commit it → **All checks passed!**
- Bounded run A:
  `PYTHONPATH=src python -m inframesh.experiments.power_water.cli --horizon-hours 4 --macro-step-minutes 60 --outage-hour 1 --repair-hour 3 --seed 42 --output outputs/phase8/bounded_smoke_a`
  → **exit 0, 90.95 s**.
- Bounded run B: same command with `bounded_smoke_b` → **exit 0, 91.63 s**.
- Both bounded runs produced identical scientific sections and manifest
  hashes; their `rerun.command` values name the effective bounded arguments
  and their own output directories.
- Standard 48 h baseline CLI command:
  `PYTHONPATH=src python -m inframesh.experiments.power_water.cli --horizon-hours 48 --macro-step-minutes 60 --outage-hour 6 --repair-hour 30 --seed 42 --output outputs/phase8/full_baseline_2026_11_24`
  → **exit 0 in 1039.26 s** at commit `4b6179a`.
- Full baseline report/provenance SHA-256:
  `d64c0e10c270a84732da5813e99073ae33d493837ce8dd56bcca9ae20ffb059c` and
  `dbe7854f46143f55108d734f2b7f3da165e60d662821b4856fcdb023d39c17b2`.

## Acceptance criteria reviewed

- Each research question is registered with classification, variables,
  controls, metrics, repeats/statistics and limitations: **satisfied** in
  `docs/research/RQ_REGISTRY.md`.
- At least one documented end-to-end experiment produces artefacts with
  seed, config hash, git SHA and rerun command: **satisfied** by the two
  bounded CLI runs; the artefacts are under gitignored `outputs/phase8/`.
- Existing runners were reused; no parallel experiment framework was added:
  **satisfied**.
- Negative/null results are not hidden: **satisfied** by preserving the
  bounded 4 h result separately from the historical 48 h baseline.
- No unsupported novelty or superiority statements: **satisfied**.
- Verification is kept distinct from external validation: **satisfied**.

## Limitations and issues carried forward

- The five unmet evidence items in `RQ_REGISTRY.md` remain blockers for any
  strong research-validation claim: external validation, independent
  implementation comparison, Prompt 3 comparability rerun with current code
  and frozen provenance, peer-reviewed novelty/superiority, and a
  clean-release artefact bundle with matching git SHA/config hash/standalone
  provenance.
- `working_tree_dirty` was `null` in the Phase 8 artefacts. Phase 9 traced
  this to `_git()` treating successful empty `git status` output as a failed
  probe and fixed it in `3be35f5`; historical artefacts were not rewritten,
  and a dirty/unknown checkout is not presented as a reproducible release.
- The `config_hash` differs between bounded runs because `output_dir` is part
  of the hashed configuration. Equality of scientific sections and simulation
  manifest hashes, not equality of `config_hash`, is the numerical identity
  evidence here.
- Numerical reproducibility uses the documented `1e-4` tolerance; no bitwise
  identity claim is made.
- The fresh-process check uses a bounded 4 h configuration. The standard 48 h
  baseline was rerun separately; neither check is external validation.
- No calibrated city twin, physical accuracy claim, SCADA/OT integration,
  expert review, publication claim or production-readiness claim was
  introduced.

## Next phase

Phase 9 hardening/security/performance may proceed against the frozen Phase
5–8 contracts. It must evidence findings before fixes, keep security claims
scope-limited, measure before optimisation, and carry the unresolved research
evidence and release limitations into Phase 10.
