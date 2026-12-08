# P11-A Benchmark Capability Matrix

Date: 2026-12-08  
Branch: `main`  
Basis: source tracing in `src/inframesh/` + existing tests/docs. No new code/tests executed during this audit.

## Classification legend

- **IMPLEMENTED AND VERIFIED** = code path exists and is backed by direct tests or a clearly cited recorded run in current governance docs.
- **IMPLEMENTED BUT INSUFFICIENTLY VERIFIED** = code path exists, but verification is partial, stale-only, environment-limited, or missing the specific comparison/reproducibility proof requested.
- **PARTIALLY IMPLEMENTED** = building blocks exist, but the requested capability is not an end-to-end supported workflow.
- **NOT IMPLEMENTED** = no supported workflow found.
- **NOT APPLICABLE** = outside current system scope.

## Capability matrix

| Capability | Classification | Evidence (source/tests/docs) | Notes / gap |
|---|---|---|---|
| Repeatable baseline simulations (same config -> comparable outputs) | IMPLEMENTED BUT INSUFFICIENTLY VERIFIED | `experiments/power_water/config.py` deterministic `ExperimentConfig` (seed default 42); `runner.py`/`generic_runner.py` build fresh networks per run; `reproducibility.build_provenance()` captures git SHA/config hash/rerun command; `tests/unit/test_experiment_provenance.py`, `tests/integration/test_power_water_reproducibility.py`; Phase 8 record reports bounded reruns with identical metrics/manifest hashes | Reproducibility is documented within 1e-4 tolerance for some paths and not as a clean release artefact bundle; no API-level experiment replay contract. |
| Single-domain disruptions (power-only or water-only) | IMPLEMENTED AND VERIFIED | `experiments/power_water/scenarios.py` `run_single_domain_power_scenario()` (line outage, no coupling) and `run_single_domain_water_scenario()` (pump disruption/repair events, no coupling); uses coordinator event scheduling and generic runner | Focused on power/water domains; transport single-domain disruption is not represented as the same scenario harness. |
| Cross-domain disruptions (power -> water) | IMPLEMENTED AND VERIFIED | `experiments/power_water/runner.py`, `generic_runner.py` coupled mode; `coupling/pump_power.py` ON/OFF pump-power coupling; `SimulationCoordinator.register_pump_coupling()`; `tests/integration/test_power_water_integration.py`, `test_power_water_interaction.py`, `test_generic_runner.py` | Coupling is binary/ON-OFF capacity rule; not a general multi-domain coupling framework. |
| Multi-asset failures | PARTIALLY IMPLEMENTED | `scenarios.py.run_multi_asset_scenario()` schedules line outage plus extra disruptions; `multi_pump.py` supports multiple pump outages/sequential matrix; `tests/integration/test_multi_pump_outages.py` | No general scenario schema for arbitrary N-asset failures across all domains; API scenario runner has no first-class multi-asset benchmark catalog. |
| Cascading failure experiments | IMPLEMENTED AND VERIFIED | `scenarios.py.run_cascading_failure_scenario()` (primary line outage + delayed secondary water disruption); coupled runner records service history and metrics; `tests/integration/test_power_water_integration.py`, `test_power_water_physical_verification.py` | Cascade evidence is power-water benchmark specific; DAG evaluator supports dependency propagation but no general cascade experiment suite. |
| Resource-constrained recovery | IMPLEMENTED AND VERIFIED | `recovery/repair_task.py`, `repair_resource.py`, `scheduler.py` (crews/resources/depot distances/skill field), `scenarios.scheduling.schedule_repair_schedules()`; tests `tests/unit/test_recovery_*.py`, `test_repair_*.py`, `tests/integration/test_recovery_execution_integration.py` | Scheduler does not match `required_skill` to resource skill (documented limitation); constraints are schedule-level, not dynamic field-crew simulation. |
| Recovery policy comparisons | IMPLEMENTED AND VERIFIED | `recovery/policy.py` FIFO/ShortestDuration/CriticalityFirst/DependencyAware; `experiments/power_water/policy_comparison.py` controlled comparison with identical config/task/resource copies and effect sizes; API `/api/v1/recovery/compare` (`routes/recovery.py`); tests `tests/unit/test_policy_comparison.py`, `test_recovery_policy_determinism.py` | Policy comparison harness is mostly schedule-metric based; end-to-end coupled simulation comparison exists only in limited scenario form (`run_recovery_enabled_scenario`). |
| Parameter sensitivity experiments | IMPLEMENTED AND VERIFIED | OAT/sensitivity/interaction/uncertainty: `experiments/power_water/sensitivity.py`, `sensitivity_matrix.py`, `robustness.py`, `uncertainty.py`, `interaction.py`; tests `tests/unit/test_sensitivity_matrix.py`, `test_robustness.py`, `test_resilience_metrics_independent.py` (metric side), integration sensitivity/uncertainty tests | Some studies are power-water specific and computationally expensive (marked/treated as slow in practice); no unified experiment registry for all sensitivity runs. |
| Deterministic reruns | IMPLEMENTED BUT INSUFFICIENTLY VERIFIED | Deterministic queue/clock (`simulation/event_queue.py`, `clock.py`), fixed seeds/configs in experiments; provenance records seed/config hash/git SHA (`experiments/identity.py`, `reproducibility.py`); restart persistence tests exist | Determinism is not proven across environments/solvers/float edge cases; manifest hash can vary at float epsilon (documented in phase11 reproducibility report); API-run determinism metadata is weaker than experiment-run metadata. |
| Controlled initial state capture | PARTIALLY IMPLEMENTED | Fresh network construction in runners (`generic_runner.py` builds networks per run), scenario/config dataclasses, run manifest stores scenario/config versions/hashes/seed (`simulation/run_manifest.py`) | No canonical serialized "initial network state snapshot" artifact for all runs; API adapters are in-memory registered objects. |
| Experiment identity/provenance for every run type | PARTIALLY IMPLEMENTED | Strongest in `experiments/identity.py` + `reproducibility.py`; scenarios/policy comparison embed identity/provenance | API simulation routes (`api/routes/simulations.py`) persist manifest but not ExperimentIdentity/metric version/artifact hashes; ScenarioRunner returns ScenarioRun without provenance bundle. |
| Result persistence & experiment history | PARTIALLY IMPLEMENTED | SQLite models/repo (`persistence/models.py`, `repository.py`) persist runs/scenarios/assets/adapters; API list/get run endpoints | No experiment table, no artifact index/checksums, no comparison records, no policy/sensitivity campaign history; in-memory run/adapter registries remain. |
| UI/API exposure for benchmark experiments | PARTIALLY IMPLEMENTED | API has metrics/recovery/scenario/simulation endpoints; frontend has ScenarioBuilder/SimulationView/MetricsView/ConditionObservability | No endpoints/UI for benchmark catalog execution, experiment identity inspection, or controlled comparison campaigns. |
| Cross-domain transport-power/water cascade experiments | NOT IMPLEMENTED | Transport adapter exists (`adapters/transport/*`), but no coupling/evaluator wiring into power/water experiment runners or scenario harness | Transport is currently accessibility-only and not part of cascade experiment workflows. |
| External benchmark dataset ingestion (real/standard files as managed inputs) | PARTIALLY IMPLEMENTED | `benchmark_registry.py` references solver-bundled IEEE/WNTR cases loaded at runtime; no dataset files committed | No managed input artifact ingestion/versioned external dataset pipeline; external validation datasets not integrated. |

## Key gaps blocking "research-grade benchmark infrastructure"

1. **No unified experiment execution record** across CLI/API/UI (identity exists but is not universal).
2. **No artifact registry** (paths/checksums/immutability policy) for run inputs/outputs.
3. **Orchestration fragmentation** (ScenarioRunner vs API routes vs experiment runners) creates comparability risk.
4. **Transport domain not integrated** into cross-domain experiment workflows.
5. **Recovery comparison not fully coupled** to simulation outcomes in a general controlled harness.
6. **Determinism claims exceed current evidence** (environment/solver/float tolerance boundaries not fully encoded as gate checks).
