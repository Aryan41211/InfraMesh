# P11-A Experimental Integrity Audit

Date: 2026-12-08  
Branch: `main`  
Scope: comparability/reproducibility audit (source + tests/docs evidence). No runtime experiments executed.

## 1. Comparability contract (required fields)

| Required field | Current capture/preservation | Evidence | Status | Integrity risk |
|---|---|---|---|---|
| Initial network state | Rebuilt from code/benchmark setup each run; no serialized initial-state snapshot artifact | `experiments/power_water/generic_runner.py` builds fresh power/water networks per `_run_mode`; `generic_fixtures.py` setup/build functions | PARTIAL | Different code/data/package versions can change "same" setup without an explicit initial-state hash |
| Scenario identity | Present in experiment scenarios and ExperimentIdentity; not universal in API runs | `experiments/power_water/scenarios.py` sets `scenario_id`; `experiments/identity.py` includes `scenario_id`; API run manifest uses fixed/limited scenario fields (`api/routes/simulations.py` uses `scenario_hash="api-run"`) | PARTIAL | API/UI runs are not comparable by scenario identity |
| Failure configuration | In `ExperimentConfig`/scenario functions/event parameters | `experiments/power_water/config.py` outage/repair fields; scenario runners schedule explicit events; `scenarios/scenario.py` stores events | PARTIAL | No canonical failure-config hash stored in manifest DB rows |
| Dependency configuration | In code/config/setup and pump coupling construction; manifest stores coupling definitions for coordinator runs | `coupling/pump_power.py`; `generic_fixtures.py` mappings; `simulation/run_manifest.py` `coupling_definitions`; API deps registered in-memory | PARTIAL | No persisted dependency-graph hash across all execution paths |
| Recovery policy | Captured in policy comparison/scenario identity; not in generic run manifest | `recovery/policy.py`; `policy_comparison.py` identity includes `policy_id`; scenario recovery sets `policy_id` | PARTIAL | Recovery policy omitted from standard simulation run manifest/API run records |
| Resource constraints | In scheduler/policy comparison inputs; not in run manifest schema | `recovery/repair_resource.py`, `scheduler.py`; `policy_comparison.py` hashes tasks/resources/config | PARTIAL | Resource constraints can differ without manifest-level visibility |
| Simulation horizon | Present in config, identity, manifest, API request | `config.py` `horizon_seconds`; `identity.py`; `run_manifest.py`; `api/routes/simulations.py` | IMPLEMENTED | Low (but must be paired with step/seed/config hash) |
| Random seed | Present in config/identity/manifest/API/scenario models | `config.py`, `identity.py`, `run_manifest.py`, `api/schemas.py`, `scenarios/scenario.py` | IMPLEMENTED | Seed alone is insufficient without full config/code/input capture |
| Metric definitions/version | Metric version constant exists in identity module | `experiments/identity.py` `METRIC_VERSION = "1.0"`; docs in `P11_E_METRIC_DEFINITIONS.md` | PARTIAL | Not attached to API run manifests or all metric outputs |
| Code revision | Captured in provenance/identity for experiment paths | `experiments/reproducibility.py` `current_git_sha()`; `identity.py` `code_revision`; dirty flag recorded | PARTIAL | Not stored in DB run manifest; historical null dirty flag caveat already documented |
| Configuration hash | Present in experiment identity/provenance and coordinator manifest (`configuration_hash`) | `reproducibility._stable_hash`; `identity.config_hash`; `simulation/coordinator.py` uses `model_hash(self.config.__dict__)` as `configuration_hash` | PARTIAL | Different hash domains/names (`config_hash` vs `configuration_hash`) and not universal across all run types |
| Input artifact identity | Partial: benchmark IDs and some source hashes supported; not enforced | `benchmark_registry.py` IDs/provenance; `reproducibility.build_provenance(... source_dataset_hashes={})` default empty | PARTIAL | Runs may omit actual input dataset/artifact hashes |
| Execution status | Present in ExperimentIdentity; API/manifest statuses exist but different enums | `identity.py` running/completed/failed; `run_manifest.py`/API status strings; coordinator status enum | PARTIAL | Status semantics not normalized across systems |
| Output artifact identity | `compute_artifact_hashes()` exists; used in scenarios/policy comparison after write | `identity.py` `compute_artifact_hashes/compute_file_hash`; `scenarios.py`/`policy_comparison.py` record hashes | PARTIAL | Not used by all experiment runners/API; no immutable artifact registry |

## 2. Fair-comparison risks (evidence-backed)

| Risk | Evidence | Impact | Severity |
|---|---|---|---|
| Hidden config differences across execution surfaces | CLI/experiments use `ExperimentConfig`/identity; API uses request params and hardcodes `scenario_hash="api-run"` (`api/routes/simulations.py`) | Runs from API vs CLI may look similar but be non-comparable | High |
| Mutable shared in-memory state in API | `_runs` and `_adapters` globals in `api/routes/simulations.py`; adapter registration mutates process state | Cross-run contamination/order dependence in long-lived process | High |
| Nondeterministic/ambiguous time handling boundaries | Coordinator clock normalizes to integer microseconds (`simulation/clock.py`) but inputs accepted as floats/strings in some paths; wall-clock timestamps stored as provenance metadata | Numeric rounding or mixed time units can create false differences if not logged canonically | Medium |
| Uncontrolled randomness possible in extensions | Monte Carlo uses explicit seeds (`metrics/monte_carlo.py`, `experiments/power_water/uncertainty.py`), but API/other components accept seeds optionally; no global "seed required" policy | Stochastic runs can be non-reproducible when seed omitted | Medium |
| Nondeterministic iteration/order risk in serialized structures | Some ordering is explicit (`sorted`, heapq deterministic tie-breakers) but manifest/config hashes depend on dict contents supplied by callers; Python dict order preserves insertion order only | Different construction order may change hashes/artifacts if canonicalization not enforced at boundary | Medium |
| Historical result overwriting | Scenarios/policy comparison write fixed filenames in selected output dir (`scenario_report.json`, `provenance.json`) | Reusing output dir overwrites prior evidence unless caller isolates dirs | High |
| Metric version drift not enforced | `METRIC_VERSION` exists (`identity.py`) but metric functions do not carry version and API metric endpoints compute directly | Old and new metric semantics could be compared unknowingly | High |
| Comparing incompatible simulation runs | No schema validates that compared runs share benchmark/scenario/horizon/seed/policy/config hash/metric version | Invalid scientific comparisons possible | High |
| Incomplete persistence of provenance | DB `SimulationRun` stores manifest fields but no `experiment_identity`, artifact hashes, or provenance JSON (`persistence/models.py`) | Restart-safe run history lacks full scientific provenance | High |
| Dirty working tree / code drift | `reproducibility.working_tree_dirty()` records state; historical dirty-flag issue documented in Phase 8/10 records | Results may be non-reproducible to source checkout | Medium |

## 3. Specific reproducibility gaps

1. **No single canonical run record schema** used by API, ScenarioRunner, and power-water experiment runners.
2. **No artifact manifest table** (artifact name, path/URI, SHA-256, size, producer run ID, immutable flag).
3. **No "comparison preflight" validator** that rejects comparisons when required identity fields differ.
4. **No enforced output immutability policy** (run-scoped directories or content-addressed artifacts required).
5. **Configuration hash domains differ** (`model_hash(config.__dict__)` in coordinator vs `_stable_hash({config, inputs})` in reproducibility) without a documented mapping.
6. **Input datasets are mostly runtime package benchmarks** (IEEE/WNTR) with license/provenance metadata, but no per-run dataset checksum capture.
7. **API run path lacks experiment identity** (benchmark/scenario/policy/metric_version/artifact hashes absent).

## 4. Minimum controls needed before controlled experiments

- Define a canonical `ExperimentRunRecord` (identity + config + inputs + outputs + status + hashes) and persist it for every execution path.
- Require run-scoped output directories (`outputs/<experiment_id>/<run_id>/`) and forbid overwrite.
- Store SHA-256 for all produced artifacts and selected input datasets/config files.
- Add a comparison validator that checks benchmark/scenario/policy/horizon/seed/config hash/metric version compatibility.
- Normalize status enums and timestamp semantics (simulation seconds vs wall-clock UTC).
- Record code revision + dirty flag + package versions in every run record (not only CLI experiment path).
- Make seed/config explicit and mandatory for experiment-mode runs.

## 5. Audit conclusion

InfraMesh has **building blocks** for reproducibility (deterministic coordinator, explicit config/seed in many paths, provenance/identity helpers), but **experimental integrity is not yet system-wide**. The current platform is suitable for controlled local power-water experiments when run through disciplined experiment scripts, but not yet for a general, auditable, multi-run research campaign without a unified provenance/registry layer.
