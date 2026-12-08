# P11-A Proposed Research Platform Architecture

Date: 2026-12-08
Branch: `main`
Status: proposed design. No source code, schema, endpoint, or UI was added in this work package.

## 1. Design basis

This architecture closes the gaps identified in:

- `P11_A_RESEARCH_ARCHITECTURE_AUDIT.md` (fragmented orchestration surfaces);
- `P11_A_BENCHMARK_CAPABILITY_MATRIX.md` (missing unified experiment campaign support);
- `P11_A_EXPERIMENTAL_INTEGRITY_AUDIT.md` (no canonical run record, artifact registry, or comparison preflight);
- `P11_A_SCIENTIFIC_METRIC_AUDIT.md` (metric version and baseline enforcement gaps);
- `docs/governance/superplan.md` (modular monolith, one clock authority, deterministic baselines before stochastic complexity).

It is a target design for a future work package, not a claim about the current implementation.

## 2. Design principles

1. Keep a modular monolith. Do not introduce microservices, queues, Kubernetes, Redis, Kafka, or ML infrastructure.
2. Preserve the existing `SimulationCoordinator` as the only owner of simulation time and event ordering.
3. Keep domain solvers authoritative for their own physics; adapters remain the only solver boundary.
4. Treat every research run as evidence: identity, configuration, inputs, outputs, status, and hashes must be persisted together.
5. Separate simulation time from wall-clock time in every persisted record.
6. Fail closed on invalid units, unsupported coupling, DAG cycles, missing provenance, and comparison mismatch.
7. Support deterministic baselines first; stochastic campaigns are an explicit extension with declared seeds and CI policy.
8. Keep OSM geography, benchmark networks, and synthetic assets as distinct provenance layers.
9. No real SCADA/OT integration, control action, live telemetry, or exact critical-asset disclosure.
10. External validation remains gated by owner/legal decisions and independent evidence.

## 3. Current state and target state

### Current execution surfaces observed

| Surface | Entry point | Strength | Gap |
|---|---|---|---|
| CLI experiment runner | `python -m inframesh.experiments.power_water.cli` | Strong identity/provenance for power-water runs | Power-water focused; artifacts in gitignored `outputs/`; not a campaign registry |
| Scenario harness | `src/inframesh/scenarios/runner.py` | Isolated-vs-coupled comparison primitives | No full provenance bundle; in-memory scenario state |
| API simulation routes | `src/inframesh/api/routes/simulations.py` | Interactive access; manifest persistence | In-memory `_runs`/`_adapters`; no full `ExperimentIdentity`; `scenario_hash="api-run"` |
| Recovery policy harness | `experiments/power_water/policy_comparison.py` | Controlled four-policy schedule comparison | Schedule-level; not unified with all run types |

### Target state

All surfaces become thin clients of one in-process research execution layer. They may keep their existing public entry points, but they must emit the same canonical run record.

```text
Experience
  FastAPI routes  |  CLI commands  |  React read-only views
        \              |               /
         \             |              /
          v            v             v
+-----------------------------------------------+
| Research Execution Facade                     |
| - start_run(request) -> run_id                |
| - get_run(run_id) -> ExperimentRunRecord      |
| - compare_runs(request) -> ComparisonResult   |
| - list_campaigns() / list_campaign_runs()     |
+---------------------------+-------------------+
                            |
                            v
+-----------------------------------------------+
| Experiment Orchestrator (modular monolith)    |
| - canonical identity builder                  |
| - comparison preflight                        |
| - metric version binding                      |
| - artifact manifest writer                    |
| - delegates time to SimulationCoordinator     |
+-------------+----------------------+----------+
              |                      |
              v                      v
+----------------------+   +--------------------+
| Benchmark/Scenario   |   | Domain Adapters    |
| Catalog              |   | power | water | road|
| - IDs, versions      |   | solver-backed only |
| - license metadata   |   +--------------------+
| - input hashes       |
+----------------------+
              |
              v
+-----------------------------------------------+
| Evidence Store (SQLite prototype / Alembic)   |
| experiment_runs | artifacts | comparisons     |
| metric_definitions | benchmark_inputs         |
+-----------------------------------------------+
```

## 4. Proposed components

| Component | Responsibility | Built from current code | New capability required |
|---|---|---|---|
| Research Execution Facade | Single application-facing contract for starting runs, retrieving evidence, and comparing runs. | Existing API routes, experiment modules, CLI argument parser. | Canonical request/response models that all surfaces share. |
| Experiment Orchestrator | Builds identity, validates preconditions, invokes coordinator/harness, finalizes status and artifact hashes. | `experiments/identity.py`, `reproducibility.py`, `scenarios/*`, `simulation/coordinator.py`. | One execution path used by CLI, API, and scenario runs; run-scoped output enforcement. |
| Benchmark/Scenario Catalog | Stable IDs, source/version/license metadata, scenario definitions, input hashes. | `benchmark_registry.py`, `scenarios/scenario.py`, `P11_G_BENCHMARK_CATALOGUE.md`. | Per-run input hash capture; license gate; scenario versioning. |
| Comparison Preflight | Reject invalid comparisons before execution or analysis. | Identity fields and comparison rules in `P11_E_METRIC_DEFINITIONS.md` §7. | Executable validator with explicit tolerance and failure categories. |
| Metric Registry | Binds metric names to versions, definitions, units, and aggregation rules. | `METRIC_VERSION` in `identity.py`; `metrics/*`; `P11_E_METRIC_DEFINITIONS.md`. | Version attached to results and required in comparison preflight. |
| Evidence Store | Durable run records, artifact index, comparison records, campaign grouping. | SQLite/Alembic persistence, `RunManifest` fields, repository pattern. | New tables for canonical run records and artifacts; no blob storage for large solver files. |
| Result Analysis | Sensitivity, Monte Carlo, effect sizes, descriptive statistics. | `metrics/*`, `experiments/power_water/sensitivity.py`, `uncertainty.py`, `policy_comparison.py`. | One declared CI method and seed derivation policy; matched-run enforcement. |
| Experience Read Model | Read-only views of runs, provenance, comparisons, and limitations. | `frontend/src/components/*`, API schemas. | Experiment/comparison registry views; no new map/tile dependency. |

## 5. Canonical evidence model (proposed)

### `ExperimentRunRecord`

Conceptual fields; exact names and types are implementation decisions for a later work package.

| Group | Fields |
|---|---|
| Identity | `run_id`, `campaign_id`, `benchmark_id`, `scenario_id`, `policy_id`, `metric_version` |
| Controls | `config_hash`, `code_revision`, `working_tree_dirty`, `random_seed`, `horizon_seconds`, `macro_step_seconds`, `dependency_config_hash` |
| Inputs | `benchmark_version`, `input_dataset_hashes`, `scenario_hash`, `resource_constraints_hash`, `solver_versions`, `package_versions` |
| Execution | `execution_status`, `started_at_utc`, `completed_at_utc`, `failure_category`, `error_message` |
| Outputs | `metric_results`, `service_curve_refs`, `artifact_hashes`, `manifest_hash` |
| Provenance | `rerun_command`, `entry_point`, `provenance_schema_version`, `model_schema_version` |

### `ArtifactRecord`

`artifact_id`, `run_id`, `name`, `relative_path`, `sha256`, `size_bytes`, `artifact_type`, `producer_stage`, `immutable`, `created_at_utc`.

Large solver outputs remain on disk under run-scoped directories; the database stores references and checksums only.

### `ComparisonPreflightResult`

`eligible`, `compared_run_ids`, `matched_fields`, `mismatched_fields`, `tolerance_policy`, `rejection_reason`, `warnings`.

Required matched fields: benchmark, scenario, policy where applicable, horizon, macro-step, seed, config hash, dependency config, metric version, and successful terminal status.

## 6. Target execution flow

1. Client submits an experiment request through CLI, API, or a future UI action.
2. Orchestrator resolves benchmark/scenario/policy catalog entries and validates license/provenance status.
3. Orchestrator builds the canonical identity and writes a `running` run record before execution.
4. Comparison preflight checks all declared controls before any compared execution starts.
5. Orchestrator invokes existing adapters and `SimulationCoordinator`; no new clock is created.
6. Metrics are computed with a bound metric version and units.
7. Artifacts are written to `outputs/<campaign_id>/<run_id>/`; existing files are never overwritten.
8. Orchestrator finalizes status (`completed` or `failed`), hashes artifacts, and updates the evidence store.
9. Failure records retain last valid simulation time and observed interval; unobserved time is never treated as zero service.
10. Read models expose the run record, provenance, and comparison eligibility to API/UI clients.

## 7. Migration path from current code

| Step | Change | Compatibility approach |
|---|---|---|
| 1 | Introduce canonical `ExperimentRunRecord` model and persistence tables. | Additive; keep existing `RunManifest` fields and API responses intact. |
| 2 | Make `build_identity`/`build_provenance` the shared identity builder for CLI, API, and scenario paths. | Preserve historical provenance shape when identity is omitted. |
| 3 | Add artifact registry and run-scoped output enforcement. | Keep `outputs/` gitignored; add index records rather than moving existing artifacts. |
| 4 | Add comparison preflight validator. | Initially advisory, then required for campaign comparisons. |
| 5 | Bind `metric_version` to metric results and preflight. | Keep existing metric function signatures; add metadata wrapper first. |
| 6 | Unify API/CLI execution through the orchestrator. | Keep existing routes as thin adapters; remove in-memory run contamination without breaking response schemas. |
| 7 | Add read-only UI views for run evidence and comparison eligibility. | Reuse existing API schemas and components where possible. |
| 8 | Consider transport coupling only after a separate feasibility spike. | No transport coupling is implied by this architecture. |

## 8. Explicit non-goals

- No microservices, distributed queues, Kafka, Kubernetes, Redis, or remote job workers.
- No ML, surrogate models, live telemetry, or online learning.
- No SUMO, traffic microsimulation, 3D rendering, or MapLibre tile scraping.
- No real utility dataset integration, SCADA/OT access, control actions, or sensitive topology disclosure.
- No new domain solver; pandapower, WNTR/EPANET, and NetworkX remain authoritative in their domains.
- No cyclic dependency coupling in MVP; the DAG constraint remains.
- No external validation or publication claim from this architecture document.

## 9. Risks and trade-offs

| Risk | Mitigation |
|---|---|
| Unifying three execution surfaces could break existing API/CLI compatibility. | Introduce additive contracts first; keep routes and CLI flags stable; migrate one surface at a time with targeted tests. |
| SQLite is a prototype backend. | Keep persistence behind the repository pattern; schema changes via Alembic only. |
| Artifact registry adds bookkeeping overhead. | Store references and hashes only; never commit large generated outputs. |
| Metric version binding may alter result schemas. | Add metadata first and preserve existing numeric fields. |
| Owner/legal decisions remain unresolved. | Treat license status as a gate; do not publish or redistribute benchmark data. |
| External review may require capabilities not yet designed. | Keep the evidence store exportable as a review bundle; no reviewer access claim until approved. |

## 10. Acceptance criteria for a future implementation work package

1. CLI, API, and scenario runs emit the same `ExperimentRunRecord` fields for equivalent experiments.
2. Every completed run has terminal status, artifact hashes, code revision, config hash, seed, horizon, and metric version.
3. A comparison request with mismatched benchmark/scenario/policy/horizon/seed/metric version is rejected with a machine-readable reason.
4. Reusing an output directory with existing artifacts fails rather than overwriting evidence.
5. Failed and infeasible runs are preserved with observed intervals and never averaged as zero service.
6. Existing API response shapes and CLI commands remain backward compatible unless explicitly versioned.
7. Targeted tests cover identity parity, artifact immutability, comparison rejection, metric-version binding, and restart persistence.
8. No new service, ML component, live telemetry, or external dataset is introduced without a separate approved gate.
