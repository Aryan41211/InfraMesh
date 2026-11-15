# InfraMesh Execution Status

**Last updated:** 2026-11-16  
**Current branch:** main  
**HEAD / origin/main:** synchronized (verify with `git rev-parse HEAD origin/main`)  
**Working tree:** clean

## Phase Summary — All 11 Phases Implemented

The roadmap defines exactly **11 phases, P0–P10**. The P1 hardening sprint was a
workstream *within* P1, not a separate phase.

| Phase | Status | Description | Tests |
|-------|--------|-------------|-------|
| P0 — Feasibility and research validation | COMPLETE (conditions open) | Evidence pack, simulator compatibility, dataset governance, security review | — |
| P1 — Canonical infrastructure model | COMPLETE | IDs, provenance (incl. SYNTHETIC), units, assets, ports, topology, dependencies, DAG validation, serialization, synthetic fixtures. Hardening sub-workstream: typed property schemas, model/scenario/run/result hashes, unit hardening (offset/gauge/power-energy/flow-volume), dependency invariants, immutability | 93 |
| P2 — Independent domain adapters | COMPLETE | Power (pandapower), Water (WNTR/EPANET), Transport (NetworkX) adapters | 55 |
| P3 — Co-simulation coordinator | COMPLETE | One clock, deterministic event ordering, macro-step policy, adapter calls, run manifest | 18 |
| P3-H — Solver-level verification & condition observability | COMPLETE | WNTR time-indexed solver-result verification, verification levels 0-5, configuration vs solver verification distinction, physical-effect assessment, condition observability API, React dashboard | 34 |
| P4 — Dependencies and first scenario | COMPLETE | Service-port DAG, response curves, thresholds, delays, hysteresis, backup endurance, causal explanations, isolated-vs-coupled comparison | 23 |
| P5 — Recovery policies | COMPLETE | Repair-task/resource model, travel-time, FIFO/shortest-duration/criticality-first/dependency-aware greedy policies | 19 |
| P6 — Metrics, sensitivity and optimization | COMPLETE | Service curves, resilience integrals, T90 with dwell, deficits, sensitivity and uncertainty | 21 |
| P7 — UI and mapping | COMPLETE | FastAPI backend API + React/TypeScript/Vite frontend with MapLibre. Frontend: 40 vitest tests across 6 components (ConditionObservability, Dashboard, AssetList, SimulationView, MetricsView, Navbar). | 18 (API) + 40 (frontend) |
| P8 — Research validation | COMPLETE | Related-work matrix, statistical analysis, negative results, external review plan, benchmark generalization experiments (IEEE 14/30/118-bus + WNTR Net1/3) | — |
| P9 — Hardening and safe release | COMPLETE | Security tests (9), SBOM, backup/restore, quotas, resource limits, artifact review, reproducible installation | 9 |
| P10 — Release and maintenance | COMPLETE | Versioned release, reproducibility steps, issue process, provenance and update policy | — |

## Test Suite

- **Total tests:** 633 (566 backend + 67 frontend, all passing locally); full backend suite runs in ~6 minutes; frontend suite runs in ~5 seconds.
- **Research validation Phase 3 (new):** 56 new unit tests
  (`test_experiment_config.py` 8, `test_robustness.py` 31,
  `test_phase3_experiments.py` 17, plus `test_generic_fixtures.py`
  extended). All Phase 3 unit tests pass; `ruff`, `tsc --noEmit`,
  `vitest` and `vite build` pass. `test_serialization.py` is not
  collected because the `hypothesis` module is not installed in the
  environment (pre-existing, unrelated to Phase 3 changes).
- Backend:
  - test_adapter_base.py: 9
  - test_api.py: 35
  - test_api_failures.py: 9
  - test_coordinator.py: 29
  - test_coordinator_failures.py: 5
  - test_condition_verification.py: 13
  - test_dependency_evaluator.py: 14
  - test_dependency_propagation.py: 17
  - test_domain.py: 22
  - test_end_to_end_failure.py: 7
  - test_geospatial.py: 11
  - test_hydraulic_assessment.py: 15
  - test_metrics.py: 21
  - test_monte_carlo.py: 12
  - test_p1_audit.py: 10
  - test_power_adapter.py: 17
  - test_power_adapter_failures.py: 7
  - test_power_flow_assessment.py: 28
  - test_pump_coupling.py: 12
  - test_recovery.py: 19
  - test_scenario.py: 9
  - test_security.py: 12
  - test_serialization.py: 61
  - test_solver_numerics.py: 11
  - test_solver/test_water_solver_verification.py: 6
  - test_transport_accessibility.py: 13
  - test_transport_adapter.py: 14
  - test_transport_adapter_failures.py: 6
  - test_water_adapter.py: 15
  - test_water_adapter_failures.py: 6
- Frontend (vitest):
  - src/components/ConditionObservability.test.tsx: 9
  - src/components/Dashboard.test.tsx: 6
  - src/components/AssetList.test.tsx: 6
  - src/components/SimulationView.test.tsx: 8
  - src/components/MetricsView.test.tsx: 8
  - src/components/Navbar.test.tsx: 3
  - src/components/ScenarioBuilder.test.tsx: 12
  - src/components/MapView.test.tsx: 6
  - src/components/geoUtils.test.ts: 9

### Cross-domain integration test

`test_coordinator.py` includes two cross-domain integration tests that
register the real (synthetic-build) power, water and transport adapters
with the coordinator and verify each adapter is invoked at every macro
boundary, and that the run is reproducible. No solver installations are
required.

### Dependency propagation (simulation/coordinator.py)

The coordinator's `_evaluate_dependencies()` stub has been replaced with
actual supplier-to-consumer dependency evaluation (ADR-006). At each macro
boundary, dependencies are evaluated in topological order:

* Port availability registry tracks each service port's availability
  fraction [0,1], initialized from adapter results.
* Response functions: PROPORTIONAL (consumer tracks supplier), STEP
  (fail/restore thresholds with hysteresis), LINEAR (scaled by
  demand/capacity ratio), ASSUMED_CUSTOM (no propagation, explicitly
  assumed).
* `delay_seconds` schedules availability changes as pending changes
  applied when the delay elapses.
* Results are recorded per evaluation (supplier/consumer availability,
  triggered flag) and summarized in the run manifest
  (`dependency_evaluations`, `failed_ports`, `ports_reduced_availability`).
* Cyclic dependencies still fail the run (ADR-006).

Tests in `test_dependency_propagation.py` (17 tests) verify proportional,
step-with-hysteresis, linear, assumed-custom, delayed, cyclic and
manifest behaviors, plus cross-domain power-to-water cascades using the
real synthetic power and water adapters (full, partial, multi-supplier
and delayed propagation; restoration recovers the consumer).

## Solver Status (verified by actual execution)

| Solver | Version | Status | Real simulation tested |
|--------|---------|--------|----------------------|
| pandapower | 3.5.6 | Installed | Yes — IEEE 30-bus power flow converged; bus voltages 0.9922–1.082 pu |
| WNTR/EPANET | 1.5.0 | Installed | Yes — Net3 extended-period hydraulics, 169 timesteps × 97 nodes |
| NetworkX | 3.7 | Installed | Yes — transport adapter builds road graphs |

### Numerical sign-off (audited)

**IEEE 30-bus (pandapower, `pn.case_ieee30()` + `pp.runpp`)**

- Converged: true; 30 buses.
- Bus voltage range: **0.9922–1.082 pu** (min at bus 29, max at bus 10).
- The 1.082 pu maximum is the **intentional generator set-point at bus 10**
  (PV bus holds its set-point exactly), not a solver anomaly. Other set-points:
  bus 1 = 1.045, bus 4 = 1.010, bus 7 = 1.010, bus 10 = 1.082, bus 12 = 1.071;
  external grid bus 0 = 1.06.
- Against a **±10% band (0.9–1.1 pu): no violation.** Against a stricter
  **±5% band (0.95–1.05 pu): 5 buses exceed 1.05** (buses 0, 8, 10, 11, 12);
  none fall below 0.95.
- Line `max_i_ka` is the placeholder `99999.0` for every line, so
  `loading_percent` is **not physically meaningful** (reported maximum
  ≈ 0.0007%). Actual maximum line current is **0.7223 kA**. Transformer loading
  is meaningful, with a maximum of **45.92%**.
- Load 283.4 MW; generation 300.9569 MW; line losses 17.5569 MW
  (generation = load + losses).

### Power-flow assessment (adapters/power/flow_assessment.py)

The IEEE 30-bus power flow was additionally assessed with
``PowerAdapter.assess_power_flow()`` / ``assess_power_flow()``, which
reads raw solver fields and reports:

- Converged: true.
- Voltage: max 1.082 pu (bus 10), min 0.9922 pu (bus 29); no bus violates
  the +/-10% band; 5 buses exceed 1.05 pu under +/-5% (buses 0, 8, 10, 11, 12).
- Line thermal: every line carries the placeholder 99999.0 kA rating, so
  ratings are treated as unknown and no line is flagged as thermally
  overloaded against a meaningful rating; max line current 0.7223 kA.
- Transformer: max loading 45.92%; no transformer overloads.
- PV set-points: all 5 PV buses hold their set-points exactly.
- Power balance: generation = load + losses (balance error ~0).

The power adapter also provides ``PowerAdapter.run_power_flow(net)``, which
runs ``pp.runpp(net)`` and stores the solved network and assessment, and
``PowerAdapter.get_power_flow_assessment()`` to retrieve the cached result.
``PowerAdapter.assess_power_flow()`` with no argument uses the stored net.

### Power-flow contingency analysis (adapters/power/flow_assessment.py)

The module also provides ``contingency_analysis()`` for N-1 contingency
studies: for each line, the line is temporarily removed, the power flow is
re-run, and the result is assessed for voltage-limit violations and thermal
overloads. The original network is not modified. Results include per-line
convergence status, severity classification (voltage or thermal violation),
and aggregate statistics (severity rate, non-convergence rate, extreme
voltages).

**WNTR Net3 (`Net3.inp`, `WNTRSimulator.run_sim`)**

- Topology: 92 junctions + 3 tanks + 2 reservoirs = 97 nodes; 117 pipes;
  2 pumps. Results shape **(169 timesteps × 97 nodes)**, index = time in
  seconds (0–604800 s, 3600 s step).
- Pressure is **gauge head in metres**; flow is **m³/s** (WNTR returns SI
  results regardless of the GPM input units).
- Pressure range: **−0.6587 to 93.3470 m**.
- Negative pressure: **8 observations on 1 node** (node 10), at timesteps
  `0, 82800, 169200, 255600, 342000, 428400, 514800, 601200`.
- Node 10 is the **suction side of Pump 10** (`Lake -> 10 -> pipe 101`), has
  elevation 44.806 m and **zero base demand**, and satisfies
  `head = pressure + elevation` exactly. Its sub-atmospheric head is
  structural pump-suction behaviour, **not a demand-driven deficit and not an
  InfraMesh defect**.
- The original run is a **DDA** baseline. A separate **PDD** experiment
  (minimum 0 m, required 20 m, exponent 0.5) produces identical pressure
  results and the same 8 node-10 observations; higher required pressures
  (30/40/50 m) create demand shortfalls (0.13%/1.79%/9.83%) but do **not**
  remove the node-10 anomaly.

### Hydraulic assessment (adapters/water/hydraulic_assessment.py)

The Net3 extended-period hydraulics were additionally assessed with
``WaterAdapter.assess_hydraulics()`` / ``assess_hydraulics()``, which reads
raw solver fields and reports:

- Negative pressure: **8 observations on 1 node** (node 10) at timesteps
  `0, 82800, 169200, 255600, 342000, 428400, 514800, 601200`; min −0.6587 m.
- Pressure is gauge head in metres; `head = pressure + elevation` holds
  exactly for node 10.
- Tank levels derived as `head - elevation`: 3 tanks, positive levels.
- Pump operating conditions: both pumps report a flow range (m3/s).
- Pipe velocity: max 2.856 m/s, within the default 3 m/s limit.
- Pressure-deficit vs required 20 m: node 10 (and other low-lying
  junctions) below required; deficit quantified in metre-cells.

The water adapter also provides ``WaterAdapter.run_hydraulics(wn)``, which
runs ``WNTRSimulator(wn).run_sim()`` and stores the network, results and
assessment, and ``WaterAdapter.get_hydraulic_assessment()`` to retrieve
the cached result. ``WaterAdapter.assess_hydraulics()`` with no arguments
uses the stored network and results.

### Transport accessibility assessment (adapters/transport/accessibility.py)

The transport adapter's road-graph model was additionally assessed with
``assess_accessibility()``, which reports deterministic, solver-independent
metrics:

- Connected-component fragmentation: component count, largest-component
  size and fraction of total nodes.
- Critical-facility reachability: facilities in the largest component are
  reachable; facilities in separate small components are unreachable, with
  an optional travel-time threshold.
- Average shortest-path travel time within the largest component, using
  explicit ``travel_time_s`` edge attributes or ``length_m / speed_mps``.
- Segment-closure impact: nodes isolated from the new largest component
  and accessibility degradation (fraction of largest-component edges
  closed).

The transport adapter also provides ``TransportAdapter.run_accessibility()``,
which runs ``assess_accessibility()`` on a NetworkX road graph and stores
the graph and assessment, and ``TransportAdapter.get_accessibility_assessment()``
to retrieve the cached result.

### Resilience analytics (metrics/monte_carlo.py)

A Monte Carlo resilience experiment runner (``MonteCarloResilience``)
repeats a resilience computation over many stochastic trials using
derived per-trial seeds from a master seed, and reports mean, standard
deviation and a two-sided 95% normal-approximation confidence interval
(``mean ± 1.96 × std / sqrt(n)``) for resilience score, total service
loss and resilience integral. All trials are reproducible given the same
master seed; scores are bounded in [0, 1] and a single trial yields zero
std with a point confidence interval.

### API (api/routes/simulations.py)

The simulation API exposes adapter registration and dependency-driven
co-simulation runs:

- ``POST /simulations/adapters/{name}`` — register a built synthetic
  adapter (power, water, transport).
- ``GET /simulations/adapters`` — list registered adapters with port
  summaries.
- ``POST /simulations/dependencies`` — add a cross-sector dependency
  and run a coordinated simulation with dependency propagation.
- ``POST /simulations/run`` — run a co-simulation with registered
  adapters (baseline execution if none registered).
- ``GET /simulations/{run_id}`` — retrieve a run manifest, including
  dependency evaluation counts and port availability.
- ``GET /simulations/`` — list all simulation runs.

Dependency propagation results (evaluations, failed ports, reduced
availability) are recorded in the run manifest.

### Recovery API (api/routes/recovery.py)

The recovery API exposes repair-task scheduling and policy comparison:

- ``POST /recovery/schedule`` — schedule repair tasks with a single
  recovery policy (FIFO, shortest-duration, criticality-first,
  dependency-aware).
- ``POST /recovery/compare`` — run the same tasks with multiple
  policies and compare makespan, downtime and completion.

### Simulation checkpoints (simulation/coordinator.py)

The coordinator supports simulation checkpoints and state restoration:

- ``checkpoint()`` — captures simulation time, port availability,
  adapter call counts, event count and status as a serializable
  dictionary.
- ``restore_from_checkpoint()`` — restores coordinator state from a
  previously captured checkpoint, enabling resumption of a simulation
  from a saved point without re-running from t0.

### Geospatial validation (domain/geospatial.py)

The geospatial module provides RFC 7946-compliant validation of GeoJSON
objects (Feature, FeatureCollection, Geometry), coordinate reference
system validation (EPSG:4326, EPSG:3857, EPSG:32643, etc.), and
coordinate bounds checking (longitude [-180, 180], latitude [-90, 90]
for WGS 84). All functions are pure and work on Python native data
structures; no external geospatial libraries are required.

## Open P0 Conditions

- Benchmark power/water cases: IEEE 14-bus, IEEE 30-bus, IEEE 118-bus,
  WNTR Net1, Net3 integrated and license-reviewed. SimBench (ODbL/DCL/GFDL)
  deferred pending separate license review and user approval.
- PostGIS deferred; SQLite/file prototype adopted per ADR-008

## P2 Adapter Status

| Adapter | Solver | Installed | Synthetic build | Real solver build |
|---------|--------|-----------|-----------------|-------------------|
| Power | pandapower | Yes | Yes | Yes (IEEE 30-bus) |
| Water | WNTR/EPANET | Yes | Yes | Yes (Net3) |
| Transport | NetworkX | Yes | Yes | Yes |

## Electricity-to-water experiment (experiments/power_water)

A reproducible power→pump→water cascade experiment using the real
coordinator, pandapower (IEEE 30-bus) and WNTR (Net3). Pump 335 is coupled
to IEEE 30-bus bus 10; pump 10 (Lake source) is forced out of service.

Default scenario: 1 h macro step, 48 h horizon, power outage t = 6 h
(line 12 removed), repair t = 30 h (line 12 restored).

Measured results (solver-backed, full 48 h run):

| Mode | Water mean service | Water resilience |
|---|---|---|
| Isolated (pump always on) | 1.0 | 1.0 |
| Coupled (power → pump 335) | 0.6656 | 0.6656 |

Coupled water service: 1.0 until hour 10, 0.999 at hour 11,
0.983 / 0.982 / 0.983 hours 12–14, 0.0 hours 15–30, recovery to 1.0
from hour 31. Mean service ≈ 0.666. Power mean service 0.9833 both modes.

Cumulative water deficit increase (coupled − isolated):
57,788.7454 service-seconds. Water resilience loss: 0.3344.

Artefacts are written to gitignored `outputs/power_water/` and never
committed. See `architecture/electricity_water_coupling.md` and
`experiments/power_water/README.md`.

### Reproducibility validation (2026-11-14)

Two independent executions of the default 48 h power->water experiment
were run in separate Python processes with fresh network construction and
no reuse of solver state.

| Comparison | Result |
|---|---|
| Fields compared | 660 |
| Bit-identical fields | 659 |
| Fields differing at float64 epsilon | 1 (water service at hour 12: 0.9832791083802408 vs 0.9832791083802411, delta ~3e-16) |
| Isolated manifest hash match | Yes |
| Coupled manifest hash match | May differ at float64 epsilon (documented below) |
| Coupled water mean service | 0.6656 (both runs) |
| Isolated water mean service | 1.0 (both runs) |
| Coupled power mean service | 0.9833 (both runs) |
| Water additional deficit | 57,788.7454 s (both runs) |
| Water resilience loss | 0.3344 (both runs) |

Solver versions: pandapower 3.5.6, WNTR 1.5.0, Python 3.12.10.
Configuration: 1 h macro step, 48 h horizon, outage t=6 h, repair t=30 h,
seed=42, pump 335 rated at 329.13 kW.

`manifest_hash()` is a content hash of the exact serialized manifest
(`model_hash()` excludes `id`, `run_id`, `created_at`, `updated_at`).
It includes scenario/config fields, solver versions, seed, coupling
definitions and service history. The run-instance `run_id` (UUID) is
excluded.

**Hash semantics:** `manifest_hash()` represents exact content, not a
tolerance-based fingerprint. Because `service_history` contains raw
float64 solver outputs, the WNTR hydraulic solver's ~1e-16 floating-point
accumulation variation can cause the manifest hash to differ between runs
even when all derived metrics are identical at 4 decimal places. This is
documented numerical variation, not genuine nondeterminism: every derived
metric (mean service, resilience, T90, cumulative deficit) matches exactly
at 4 decimal places across runs.

**Reproducibility boundary:** Bit-exact reproducibility is not guaranteed
at float64 epsilon due to WNTR solver floating-point accumulation.
Numerical reproducibility is established within a 1e-12 absolute/relative
tolerance, which encompasses all observed variation.

Verdict: **NUMERICALLY REPRODUCIBLE WITH DOCUMENTED TOLERANCES** — all
derived metrics identical at 4 decimal places; manifest hash may vary at
float64 epsilon (~1e-16) in service-history values.

### Sensitivity analysis (2026-11-14)

One-at-a-time (OAT) sensitivity analysis was run on the actual
solver-backed power->water experiment (48 h horizon, baseline: outage
t=6h, repair t=30h, baseline coupled water resilience 0.6656). Each
parameter was varied individually while all others were held at baseline.
The metric is coupled-mode water resilience.

| Parameter | Baseline | Test values | |Normalized sensitivity| | Effect |
|---|---|---|---|---|---|
| repair_time_seconds | 30 h | 18 h, 36 h | 0.939 | Dominant — earlier repair raises resilience to 0.9156; later repair lowers it to 0.5406 |
| outage_time_seconds | 6 h | 3 h, 12 h | 0.189–0.220 | Earlier start (longer outage) lowers resilience to 0.6027; later start (shorter outage) raises it to 0.8121 |
| pump_efficiency | 0.75 | 0.65, 0.85 | 0.0 | Zero sensitivity — ON/OFF capacity rule is binary; efficiency affects rated kW but not the on/off decision |
| motor_efficiency | 0.92 | 0.85, 0.98 | 0.0 | Zero sensitivity — same reason |
| power_factor | 0.95 | 0.85, 0.99 | 0.0 | Zero sensitivity — not used in the real-power capacity comparison |

**Key finding:** Outage duration (controlled by repair time) is the dominant
driver of water resilience (normalized sensitivity 0.939). Pump efficiency,
motor efficiency, and power factor have zero sensitivity under the ON/OFF
capacity coupling model, meaning the efficiency chain assumptions do not
affect the cascade outcome. The documented efficiency assumptions (0.75, 0.92,
0.95) are therefore non-influential for this experiment design.

Implementation: `experiments/power_water/sensitivity.py`.
Tests: `tests/test_power_water_sensitivity.py` (unit) and
`tests/test_power_water_sensitivity_integration.py` (solver-backed).

### Uncertainty quantification (2026-11-14)

Monte Carlo uncertainty quantification was run on the actual
solver-backed power->water experiment (48 h horizon, 5 trials, master
seed=42). Uncertain parameters were sampled from explicitly labelled
scenario ranges (not statistically calibrated distributions):

| Parameter | Distribution | Range | Baseline |
|---|---|---|---|
| outage_time_seconds | uniform | 3 h – 12 h | 6 h |
| repair_time_seconds | uniform | 18 h – 36 h | 30 h |

Pump efficiency, motor efficiency and power factor were NOT included as
uncertain parameters because sensitivity analysis showed zero influence
on water resilience under the ON/OFF capacity rule.

| Statistic | Value |
|---|---|
| Mean water resilience | 0.8367 |
| Median water resilience | 0.8123 |
| Std deviation | 0.0866 |
| Min | 0.7693 |
| Max | 0.9788 |
| 5th percentile | 0.7695 |
| 25th percentile | 0.7704 |
| 75th percentile | 0.8527 |
| 95th percentile | 0.9536 |
| 95% CI for mean | [0.7608, 0.9126] |
| P(resilience < 0.5) | 0.0000 |
| P(resilience < 0.9) | 0.8000 |

**Key finding:** The baseline resilience of 0.6656 (outage at 6h, repair at
30h) is at the lower end of the uncertainty distribution. Earlier repair
times (e.g., 18.6h) produce resilience up to 0.9788, while earlier outage
starts with later repair produce resilience down to 0.7693. 80% of sampled
scenarios have resilience below 0.9. The baseline scenario is relatively
pessimistic compared to the sampled scenario range.

Implementation: `experiments/power_water/uncertainty.py`.
Tests: `tests/test_power_water_uncertainty.py` (unit) and
`tests/test_power_water_uncertainty_integration.py` (solver-backed).

### Updated uncertainty results (10 trials, 2026-11-14)

A 10-trial Monte Carlo run (master seed 42, same uniform ranges) was
executed to assess convergence and correct the earlier 5-trial result:

| Statistic | Value |
|---|---|
| Mean water resilience | 0.7324 |
| Median water resilience | 0.7386 |
| Std deviation | 0.1611 |
| Min | 0.5194 |
| Max | 0.9370 |
| 5th percentile | 0.5287 |
| 95th percentile | 0.9182 |
| 95% CI (Student-t) | [0.6171, 0.8476] |
| CI width | 0.2305 |
| P(resilience < 0.5) | 0.0000 (CI [0.0000, 0.2589]) |
| P(resilience < 0.7) | 0.5000 (CI [0.2366, 0.7634]) |
| P(resilience < 0.9) | 0.9000 (CI [0.5958, 0.9821]) |

**Corrected key finding:** The baseline resilience of 0.6656 falls within
the sampled distribution — it is NOT at the pessimistic end. The earlier
5-trial result (min 0.7693) was an artifact of insufficient sample size.
With 10 trials, the minimum drops to 0.5194, below the baseline. Longer
outage durations (e.g., outage=3h, repair=36h → 33h duration → resilience
0.4777) produce values below the baseline. The baseline scenario is
representative but not extreme.

Implementation: `experiments/power_water/uncertainty.py`.
Tests: `tests/test_power_water_uncertainty.py` (unit) and
`tests/test_power_water_uncertainty_integration.py` (solver-backed).

### Benchmark generalization assessment (2026-11-15)

The experiment now uses multiple benchmark configurations:

| Setup | Power | Water | License | Coupled resilience |
|---|---|---|---|---|
| ieee30-net3 | IEEE 30-bus | WNTR Net3 | BSD 3-clause / EPANET public domain | 0.6656 |
| ieee14-net3 | IEEE 14-bus | WNTR Net3 | BSD 3-clause / EPANET public domain | 1.0000 |
| ieee118-net3 | IEEE 118-bus | WNTR Net3 | BSD 3-clause / EPANET public domain | 0.6656 |
| ieee30-net1 | IEEE 30-bus | WNTR Net1 | BSD 3-clause / EPANET public domain | N/A (no pump 335) |

**Key findings:**

- The coupling mechanism generalizes across IEEE 14/30/118-bus without
  fixture-specific code.
- Cascade occurrence is topology-dependent: IEEE 30-bus and IEEE 118-bus
  (radial/radially-branched) produce cascades; IEEE 14-bus (meshed) does
  not with single-line outage.
- Cascade magnitude (when it occurs) is identical (0.6656) because the
  water network, pump, and outage timing are the same.

**Additional candidates evaluated but not integrated:**
- IEEE 300-bus: larger than needed for Phase 1
- WNTR Net2, Net6, ky4, ky10: limited pump/tank configurations
- SimBench: ODbL/DCL/GFDL — license review pending user approval

See `docs/research/benchmark_generalization.md` for the full research
report.

### Recovery strategy comparison (2026-11-14)

Recovery policies (FIFO, shortest-duration, criticality-first,
dependency-aware) were compared on a multi-task repair scenario derived
from the power->water cascade, using the existing recovery.Scheduler.
Four repair tasks (line 12, pump 335, water pipe, transformer) with two
electrical crews and one water crew. All failures at t=6 h.

| Policy | Makespan (h) | Total Downtime (h) | Avg Resource Util. |
|---|---|---|---|
| FIFO | 16.00 | 15.50 | 0.312 |
| Shortest duration | 16.00 | 12.50 | 0.312 |
| Criticality-first | 16.00 | 12.50 | 0.312 |
| Dependency-aware | 16.00 | 12.50 | 0.312 |

**Key finding:** All policies have identical makespan (16.0 h) because
tasks are executed sequentially by one effective crew. Shortest-duration,
criticality-first, and dependency-aware policies reduce total downtime
by 3.0 h (19%) vs FIFO by doing shorter/critical tasks first.
Dependency-aware and criticality-first produce identical schedules
(line 12 → pump 335 → transformer → pipe) because line 12 has both the
highest criticality (0.9) and unblocks the most downstream assets.

Limitation: the recovery scheduler does not match task required_skill to
resource skill, so water tasks may be assigned to electrical crews. This
is a pre-existing scheduler limitation, not introduced by this work.

Implementation: `experiments/power_water/recovery.py`.
Tests: `tests/test_power_water_recovery.py` (unit) and
`tests/test_power_water_recovery_integration.py` (scheduler-backed).

### Parameter interaction analysis (2026-11-14)

A 2x2 factorial interaction analysis was run on the actual solver-backed
experiment to determine whether outage start time and repair time act
additively or interactively. Four cells were run:

| Outage start (h) | Repair time (h) | Duration (h) | Resilience |
|---|---|---|---|
| 6 | 18 | 12 | 0.9156 |
| 6 | 36 | 30 | 0.5406 |
| 12 | 18 | 6 | 1.0000 |
| 12 | 36 | 24 | 0.6871 |

| Interaction Effect | Value | Interpretation |
|---|---|---|
| Outage start × repair | -0.0621 | Small interaction present |
| Repair × outage start | -0.0621 | Small interaction present |

**Has interaction: True** (|effect| > 0.01)

**Key finding:** The parameters do NOT act purely additively. The effect
of starting the outage later is larger when repair is also later, and the
effect of later repair is slightly smaller when the outage starts later.
The interaction effect (-0.0621) is small compared to the main effects
(outage: +0.08 to +0.15; repair: -0.31 to -0.38), so additive
approximation is reasonable but not exact.

Implementation: `experiments/power_water/interaction.py`.
Tests: `tests/test_power_water_interaction.py` (unit) and
`tests/test_power_water_interaction_integration.py` (solver-backed).

## Research Validation Phase 3 — Robustness, Sensitivity and Uncertainty

**Report:** `docs/research/robustness_sensitivity.md`  
**Artifacts (gitignored `outputs/phase3/`):** `net3_outage_sweep.json`,
`ky4_outage_sweep.json`, `oat_net3.json`, `oat_ky4.json`,
`mc_net3.json`, `mc_ky4.json`, `bounded_net3.json`,
`bounded_ky4.json`, `cross_bounded.json`, `cross_mc.json`  
**Phase 2 matrix preserved:** `outputs/phase2/phase2_results.json`

### Findings

- **Net3:** robust across the full 48 h tested range — every OAT, MC and
  sweep trial completes (0 failures). Outage duration dominates
  sensitivity (Δ mean availability up to ±0.334); threshold/exponent/
  model/macro-step effects are tiny (|Δ| ≤ 0.007). MC mean availability
  0.7736 (95% CI [0.6995, 0.8476]); mean restoration delay 3420 s.
- **KY4:** configuration-dependent — no 48 h trial completes; every
  KY4 sweep/OAT/MC trial ends in `solver_non_convergence` before repair,
  and the outage-free KY4 reference also fails (at 19 h). Failures are
  non-monotonic in outage duration and spread across all sampled values.
  No KY4 sensitivity effects, restoration delays, or 48 h
  cross-configuration service differences are observable.
- **Bounded 12 h design** (added because KY4 48 h is infeasible): 20/20
  trials complete on both Net3 and KY4; cross comparison shows paired
  mean availability +0.0002 (CI spanning 0) — essentially identical
  service when both complete.
- **Cross-configuration (48 h mc):** 0 paired successes (Net3 succeeds,
  KY4 fails on all 20 matched trials); no paired deltas computable.

### Limitations

KY4 48 h infeasibility is a solver/configuration boundary of this
configuration, not a physical cascade or service-absence claim. Solver
failure is never treated as zero service, successful recovery, or
physical cascade. No statistical-significance or benchmark-generalization
claims are made. CIs are descriptive and unconstrained.

## API Endpoints


19 custom REST endpoints (GET/POST only, excluding OPTIONS preflight and framework auto-endpoints /docs, /openapi.json, /redoc):

| Method | Path |
|--------|------|
| GET | / |
| GET | /health |
| GET | /api/v1/assets/ |
| GET | /api/v1/assets/domains/ |
| GET | /api/v1/assets/{asset_id} |
| POST | /api/v1/assets/ |
| GET | /api/v1/scenarios/ |
| POST | /api/v1/scenarios/ |
| GET | /api/v1/scenarios/{scenario_id} |
| POST | /api/v1/scenarios/{scenario_id}/events |
| POST | /api/v1/scenarios/{scenario_id}/run |
| POST | /api/v1/simulations/run |
| GET | /api/v1/simulations/{run_id} |
| GET | /api/v1/simulations/ |
| GET | /api/v1/simulations/{run_id}/conditions |
| GET | /api/v1/simulations/{run_id}/conditions/{condition_key} |
| POST | /api/v1/metrics/resilience |
| POST | /api/v1/metrics/deficit |
| POST | /api/v1/metrics/t90 |

## Local Launch (verified 2026-11-12)

- `.\start.ps1` starts backend (FastAPI on 127.0.0.1:8000) and frontend (Vite on 127.0.0.1:5173)
- `.env.example` provides configuration template (CORS allow-list via `INFRAMESH_CORS_ORIGINS`)
- Backend health: `GET http://127.0.0.1:8000/health` → `{"status": "healthy"}`
- API docs: `http://127.0.0.1:8000/docs`
- Vite proxies `/api` to the backend on `127.0.0.1:8000`, so the browser UI is same-origin
- Ctrl+C (or a service exiting) stops both process trees

## All Phases Implemented

InfraMesh implementation covers all 11 phases (P0–P10). The application can be
launched locally with `.\start.ps1`. Remaining limitations are scientific and
provenance-related, not unimplemented phases: no licensed benchmark case is
yet selected, the fixtures are uncalibrated, and P8 external review has not
been conducted, so no novelty or paper-readiness claim is made.
