# Phase 8 reproducibility evidence (2026-11-24)

Branch: `main`. Artifacts described here are under the gitignored
`outputs/phase8/` directory; they are evidence, not repository source. This
document records repository-local reproducibility and provenance checks only.
It is **not** external validation, independent implementation comparison,
expert review, calibration, or a novelty/superiority claim.

## Bounded end-to-end rerun

Two fresh CLI invocations used the same scientific configuration and seed,
with different output directories:

```powershell
$env:PYTHONPATH = 'src'
python -m inframesh.experiments.power_water.cli --horizon-hours 4 --macro-step-minutes 60 --outage-hour 1 --repair-hour 3 --seed 42 --output outputs/phase8/bounded_smoke_a
python -m inframesh.experiments.power_water.cli --horizon-hours 4 --macro-step-minutes 60 --outage-hour 1 --repair-hour 3 --seed 42 --output outputs/phase8/bounded_smoke_b
```

Both commands exited 0 in 90.95 s and 91.63 s respectively. Their reports
contain identical `config`, `isolated`, `coupled`, `comparison`, and
`manifest_hashes` sections:

| Field | Value in both runs |
|---|---|
| Horizon / macro step | 4 h / 60 min |
| Outage / repair | 1 h / 3 h |
| Seed | 42 |
| Isolated water mean service / resilience | 1.0 / 1.0 |
| Coupled water mean service / resilience | 0.9999 / 0.9999 |
| Water resilience loss | 0.0001 |
| Additional water deficit | 0.8242 service-seconds |
| Isolated manifest hash | `8d9b20ad60a06d8b5136b4df968bca6f6959831876ebe7cc422ba8e970503f5c` |
| Coupled manifest hash | `11fad78f9a7cbfeb646d5e152be595e08c4a00d66e388899385dfbe084d20291` |

Each run wrote `experiment_report.json`, `provenance.json`,
`isolated_water_service_curve.json`, `coupled_water_service_curve.json`, and
the available `requirements.txt` snapshot. Both provenance records identify
`git_sha = 9bc02e50a897566cedafaa95d7c645d9e8629dc2`, which was the pushed
`HEAD` when these runs were executed. Each `rerun.command` now names the
effective bounded arguments and its own output directory instead of the
default 48 h command. The timestamps were `2026-11-24T14:10:16.887152+00:00`
and `2026-11-24T14:14:20.274655+00:00`.

The `config_hash` values differ between A and B
(`2bd74bfc…223547` and `743fadd0…6222ec`) because `output_dir` is part of
the hashed `ExperimentConfig`. They are traceability identifiers for the
exact run command, not proof that different output paths share one
scientific configuration. The equal simulation manifest hashes are the
relevant numerical identity evidence here. `working_tree_dirty` is `null`
because the Git status probe was unavailable at run time; this is a
documented Phase 6 limitation and is not presented as a clean release
artefact.

## Interpretation and limits

- This is a bounded numerical reproducibility check for one seeded
  configuration. The small 0.0001 resilience loss is specific to a 4 h
  horizon with repair at 3 h and must not be compared with the historical
  48 h baseline as a performance result.
- The two output files differ in `config_hash` and `generated_at_utc`, which
  are provenance metadata, and in the textual rerun command. All scientific
  metric sections and simulation manifest hashes are identical.
- No statistical significance, superiority, physical accuracy, calibrated
  city twin, SCADA/OT, expert review or external validation claim is
  supported by these runs.
- The test suite contract for effective rerun commands is covered by
  `tests/unit/test_experiment_provenance.py`; the fresh-process check uses a
  bounded 4 h configuration with an explicit, environment-configurable
  timeout to avoid the historical 120 s timeout failure.

## Verification commands

- `python -m pytest tests/unit/test_experiment_provenance.py -q` →
  **9 passed in 4.67s** at commit `b6317df`.
- `python -m pytest tests/unit/test_reproducibility_independent.py::test_fresh_process_reproducibility -q`
  → **1 passed in 83.67s** at commit `d387e17`.
- `ruff check src/inframesh/experiments/power_water/cli.py tests/unit/test_experiment_provenance.py`
  → **All checks passed!** at commit `9bc02e5`.
