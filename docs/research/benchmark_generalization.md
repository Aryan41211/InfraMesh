# Benchmark Generalization Research Report

**Date:** 2026-11-15  
**Phase:** Research Validation Phase 1  
**Branch:** main  
**Status:** Complete — additional benchmarks integrated and comparative experiments executed

---

## 1. Research Objective

Determine whether the InfraMesh cross-domain simulation mechanisms (power→water
pump coupling, dependency propagation, service metrics, recovery scheduling)
behave consistently across different network topologies and sizes, or whether
results are specific to the IEEE 30-bus + WNTR Net3 baseline fixtures.

## 2. Related Benchmark Context

### Existing baseline (pre-Phase 1)

| Benchmark | Source | Version | License | Role |
|---|---|---|---|---|
| IEEE 30-bus | pandapower `case30()` | pandapower 3.5.6 | BSD 3-clause; IEEE case data for research use | Power network |
| WNTR Net3 | Bundled `Net3.inp` at runtime | WNTR 1.5.0 | EPANET public domain; WNTR MIT | Water network |

### Additional benchmarks evaluated (Phase 1)

| Benchmark | Source | Version | License | Status |
|---|---|---|---|---|
| IEEE 14-bus | pandapower `case14()` | pandapower 3.5.6 | BSD 3-clause; IEEE case data for research use | Integrated |
| IEEE 118-bus | pandapower `case118()` | pandapower 3.5.6 | BSD 3-clause; IEEE case data for research use | Integrated |
| IEEE 300-bus | pandapower `case300()` | pandapower 3.5.6 | BSD 3-clause; IEEE case data for research use | Not integrated (larger than needed for Phase 1) |
| WNTR Net1 | Bundled `Net1.inp` | WNTR 1.5.0 | EPANET public domain; WNTR MIT | Integrated (structural validation only) |
| WNTR Net2 | Bundled `Net2.inp` | WNTR 1.5.0 | EPANET public domain; WNTR MIT | Not integrated (small, limited pumps) |
| WNTR Net6 | Bundled `Net6.inp` | WNTR 1.5.0 | EPANET public domain; WNTR MIT | Not integrated |
| SimBench | 13 German grids | simbench.de | ODbL / DCL / GFDL | Not integrated — license review pending user approval |

No dataset files are committed to the repository. All benchmarks are loaded
at runtime from installed solver packages (pandapower, WNTR).

### License review

- **pandapower IEEE cases:** pandapower is BSD 3-clause. IEEE case data is
  included in pandapower for research/educational use. Redistribution and
  commercial use terms are unclear — verified before adoption, flagged for
  re-check at public release.
- **WNTR .inp files:** EPA describes EPANET software as public domain; WNTR
  repository is MIT. Individual `.inp` files reviewed — no restrictive
  licensing found.
- **SimBench:** Dataset ODbL, individual contents DCL, docs GFDL. Share-alike
  obligations may restrict redistribution of modified databases. Deferred
  pending separate license review and user approval.

## 3. Methodology

### Generic experiment framework

A benchmark-parameterized experiment framework was created
(`experiments/power_water/generic_fixtures.py`,
`experiments/power_water/generic_runner.py`) that decouples experiment logic
from specific benchmarks. Network constructors, bus/line indices, pump
labels, and coupling IDs are supplied via `BenchmarkSetup` records that
reference provenance metadata from `experiments/benchmark_registry.py`.

### Experimental scenario (consistent across all benchmarks)

| Parameter | Value |
|---|---|
| Macro step | 1 h |
| Horizon | 48 h |
| Power outage | t = 6 h (configured line removed) |
| Repair | t = 30 h (configured line restored) |
| Coupled pump | WNTR Net3 pump 335 |
| Random seed | 42 |

The same scenario parameters are used for every benchmark. The only
variation is the power network (IEEE 14/30/118-bus) and the line-bus pair
whose removal creates the power→water dependency.

### Line-bus pairs (validated via pandapower contingency analysis)

| Setup | Power network | Water network | Bus index | Line index | Islanding confirmed |
|---|---|---|---|---|---|
| ieee30-net3 | IEEE 30-bus | WNTR Net3 | 10 | 12 | Yes — bus 10 islanded |
| ieee14-net3 | IEEE 14-bus | WNTR Net3 | 9 | 7 | No — meshed network, alternative path |
| ieee118-net3 | IEEE 118-bus | WNTR Net3 | 72 | 103 | Yes — bus 72 islanded |
| ieee30-net1 | IEEE 30-bus | WNTR Net1 | 10 | 12 | N/A — no pump 335 in Net1 |

### Research questions addressed

- **RQ1 (Benchmark generalization):** Do mechanisms behave consistently
  across topologies/sizes? → Partially: coupling mechanism works, but
  cascade manifestation depends on topology.
- **RQ2 (Cascading failure):** How do network characteristics influence
  cascades? → Radial topologies (IEEE 30-bus, IEEE 118-bus) produce
  cascades; meshed topologies (IEEE 14-bus) do not with single-line
  outage.
- **RQ3 (Resilience and recovery):** Not re-evaluated in Phase 1 —
  recovery scheduling is independent of network topology and results
  carry over from the baseline.
- **RQ4 (Sensitivity and uncertainty):** Not re-evaluated in Phase 1 —
  parameter sensitivities are properties of the coupling model (ON/OFF
  capacity rule), not the network topology.
- **RQ5 (Model limitations):** Cascade magnitude depends on the water
  network and pump rating; cascade occurrence depends on power network
  topology.

## 4. Experimental Setup

### Code changes

| File | Purpose |
|---|---|
| `src/inframesh/experiments/benchmark_registry.py` | Benchmark definitions with provenance, licensing, limitations |
| `src/inframesh/experiments/power_water/generic_fixtures.py` | Parameterized network builders and predefined benchmark setups |
| `src/inframesh/experiments/power_water/generic_runner.py` | Generic isolated-vs-coupled cascade runner |
| `tests/unit/test_benchmark_registry.py` | Unit tests for the registry (9 tests) |
| `tests/unit/test_generic_fixtures.py` | Unit tests for generic fixtures (11 tests) |
| `tests/integration/test_generic_runner.py` | Solver-backed integration tests (6 tests) |

### Solver versions

- pandapower 3.5.6
- WNTR 1.5.0 (EPANET 2.2 engine)
- Python 3.12.10

### Determinism

All runs use seed=42. Each experiment constructs fresh network objects
with no solver-state reuse. Results are numerically reproducible within
documented float64 tolerances (~1e-16 in service-history values, derived
metrics identical at 4 decimal places).

## 5. Results

### Full 48-hour experiments (seed=42, outage t=6h, repair t=30h)

| Setup | Power | Water | Isolated resilience | Coupled resilience | Resilience loss | Additional deficit (s) | Power mean service |
|---|---|---|---|---|---|---|---|
| ieee30-net3 | IEEE 30-bus | WNTR Net3 | 1.0000 | 0.6656 | 0.3344 | 57,788.7454 | 0.9833 |
| ieee14-net3 | IEEE 14-bus | WNTR Net3 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | 1.0000 |
| ieee118-net3 | IEEE 118-bus | WNTR Net3 | 1.0000 | 0.6656 | 0.3344 | 57,788.7454 | 0.9958 |

### Short-horizon validation (4h, outage t=1h, repair t=3h, seed=7)

All setups produce consistent directional results with the 48h runs:
- ieee30-net3: cascade (resilience ~0.9999)
- ieee14-net3: no cascade (resilience 1.0)
- ieee118-net3: cascade (resilience ~0.9999)

## 6. Comparative Analysis

### RQ1 — Benchmark generalization

The coupling mechanism (register, evaluate, apply operating condition)
works identically across all benchmark topologies. The framework
successfully runs on IEEE 14-bus, IEEE 30-bus, and IEEE 118-bus without
fixture-specific code.

However, cascade **manifestation** is not consistent across topologies:
- IEEE 30-bus (meshed): cascade occurs — line 12 removal islands bus 10
- IEEE 118-bus (meshed): cascade occurs — line 103 removal islands bus 72
- IEEE 14-bus (meshed): no cascade — line 7 removal does not island bus 9
  because the meshed network provides an alternative power path

**Conclusion:** The mechanism generalizes, but the observable cascade
effect is topology-dependent. All three IEEE networks are meshed (cycle
ranks: 7, 12, 62 respectively); the distinction is whether the specific
line removal creates an electrical island, not whether the network is
radial or meshed.

### RQ2 — Cascading failure behavior

Cascade magnitude (when it occurs) is identical across IEEE 30-bus and
IEEE 118-bus (both 0.6656 resilience, 0.3344 loss) because:
- Same water network (WNTR Net3)
- Same pump (335, same rating)
- Same outage/repair timing (6h→30h, 24h duration)
- Same binary ON/OFF coupling rule

The only difference is power mean service (0.9833 vs 0.9958), reflecting
the different fraction of the power network affected by the outage.

**Conclusion:** Cascade magnitude is driven by the water network and pump
rating, not the power network size or topology. Cascade occurrence is
driven by whether a specific line removal creates an electrical island
in the power network — a contingency property, not a radial-vs-meshed
classification.

### RQ3 — Resilience and recovery

Not re-evaluated in Phase 1. Recovery scheduling results from the
baseline (FIFO vs criticality-first vs dependency-aware) carry over
because recovery is independent of the power/water network topology.

### RQ4 — Sensitivity and uncertainty

Not re-evaluated in Phase 1. Parameter sensitivities (repair_time
dominant at 0.939, pump/motor efficiency and power_factor at 0.0 under
ON/OFF rule) are properties of the coupling model, not the network
topology.

### RQ5 — Model limitations

1. **Topology dependence:** Cascade occurrence depends on finding a
   line-bus pair whose removal islands the bus. Not all networks have
   such pairs for single-line outages.

2. **Single coupling:** Only one pump is coupled per experiment. Multi-pump
   or multi-sector couplings are not evaluated.

3. **Binary ON/OFF rule:** The coupling uses a binary capacity rule —
   partial power is never converted to partial flow. This is a
   conservative modeling choice, not a physical limitation of real pumps.

4. **Water network constant:** All cascades use WNTR Net3. Different water
   networks would produce different cascade magnitudes.

5. **Placeholder line ratings:** IEEE case data includes placeholder
   `max_i_ka = 99999.0` for all lines, so thermal loading assessment is
   not physically meaningful without updated ratings.

## 7. Limitations

- Only two water benchmarks (Net3 for coupling, Net1 for structural
  validation) were integrated. Net2, Net6, ky4, ky10 were evaluated but
  not integrated due to limited pump/tank configurations or scope.
- SimBench was evaluated but not integrated — license review pending
  user approval (ODbL/DCL/GFDL with share-alike obligations).
- No transport benchmark integration in Phase 1.
- Results are not calibrated to any real city's infrastructure.
- IEEE case data has placeholder line ratings, limiting thermal
  assessment.

## 8. Reproducibility

### Reproduction commands

```powershell
# Baseline: IEEE 30-bus + WNTR Net3
python -c "
from inframesh.experiments.power_water.config import ExperimentConfig
from inframesh.experiments.power_water.generic_fixtures import get_benchmark_setup
from inframesh.experiments.power_water.generic_runner import run_experiment

config = ExperimentConfig(
    horizon_seconds=48 * 3600,
    macro_step_seconds=3600,
    outage_time_seconds=6 * 3600,
    repair_time_seconds=30 * 3600,
    seed=42,
)
setup = get_benchmark_setup('ieee30-net3')
result = run_experiment(setup, config)
print(result.cascade_summary)
"
```

### Expected results

| Setup | Coupled water resilience |
|---|---|
| ieee30-net3 | 0.6656 |
| ieee14-net3 | 1.0000 |
| ieee118-net3 | 0.6656 |

### Test commands

```powershell
# Unit tests (no solvers required)
python -m pytest tests/unit/test_benchmark_registry.py tests/unit/test_generic_fixtures.py -v

# Integration tests (solvers required)
python -m pytest tests/integration/test_generic_runner.py -v

# Full suite
python -m pytest tests/ -q
```

## 9. Conclusions

1. **The coupling mechanism generalizes** across IEEE 14-bus, 30-bus,
   and 118-bus power networks with WNTR Net3 water network.

2. **Cascade occurrence is contingency-dependent.** Whether removing a
   specific line creates an electrical island depends on the power
   network's contingency structure (bridge edges and alternative paths),
   not on a radial-vs-meshed classification. All three IEEE networks are
   meshed; IEEE 30-bus and IEEE 118-bus have bridge lines whose removal
   islands the coupled pump's bus, while IEEE 14-bus does not for the
   tested line-bus pair.

3. **Cascade magnitude (when it occurs) is determined by the water
   network and pump rating, not the power network size.** IEEE 30-bus
   and IEEE 118-bus produce identical resilience (0.6656) because they
   share the same water network, pump, and outage timing.

4. **No benchmark-specific code is required.** The generic framework
   handles all benchmarks through parameterized setup records.

5. **SimBench integration is deferred** pending license review and user
   approval. The ODbL/DCL/GFDL licensing requires separate evaluation.

### Phase 2 — Sensitivity and uncertainty (2026-11-16)

The Phase 2 audit (`outputs/phase2/phase2_results.json`) ran the
power→water experiment matrix across the registered benchmark setups.
Results are preserved and not regenerated. Pre-guard KY4/multi records
are provisional and do not override guarded Phase 3 results.

| Setup | Config | Status | Coupled water resilience | Loss | Additional deficit (s) |
|---|---|---|---|---|---|
| ieee30-net3 | baseline-48h | ok | 0.6656 | 0.3344 | 57,788.7454 |
| ieee14-net3 | baseline-48h | ok | 1.0000 | 0.0000 | 0.0000 |
| ieee118-net3 | baseline-48h | ok | 0.6656 | 0.3344 | 57,788.7454 |
| ieee30-ky4 | baseline-48h | **failed** | — | — | — |
| ieee118-ky4 | baseline-48h | **failed** | — | — | — |
| ieee30-ky4 | short-outage-48h | ok | 0.9548 | 0.0373 | 6,442.3750 |
| ieee118-ky4 | short-outage-48h | ok | 0.9548 | 0.0373 | 6,442.3750 |

- Both KY4 baseline-48h experiments fail at t=108000 s (30 h, the repair
  step): `WNTR returned no hydraulic results`. **Classification: solver
  failure.** The short-outage variants (repair at 18 h) complete on both
  KY4 setups.
- Scenario matrices: Net3 single-outage-335 = 0.6656; KY4-multi baseline
  scenarios all complete (0.9194–0.9912); KY4 baseline
  `single-outage-Pump_2` fails.

**Limitation:** Phase 2 alone cannot characterize KY4 sensitivity or
recovery because every 48 h KY4 run hits the solver limit. Phase 3
(`docs/research/robustness_sensitivity.md`) addresses this with a
failure-aware protocol and a bounded 12 h design, since no 48 h KY4 trial
completes.

Full Phase 3 results, sensitivity effects, uncertainty confidence
intervals, and cross-configuration comparison are in
`docs/research/robustness_sensitivity.md`.

### Recommended next milestone

Integrate at least one additional water benchmark (ky4 has 2 pumps and
is suitable for multi-pump experiments), extend the coupling framework
to support multi-pump configurations, and conduct controlled
comparative experiments to evaluate generalization across water network
topologies and pump configurations.
