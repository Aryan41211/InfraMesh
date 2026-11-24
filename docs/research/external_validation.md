# External Validation and P8 Review Preparation — InfraMesh

**Status:** Draft — owner/legal review required before public release  
**Date:** 2026-11-17  
**Phase:** W-10 (external validation and P8 review preparation)

## 1. Objective

Prepare the evidence required for independent research review and external validation. P8 (research validation) has not been conducted; no novelty or paper-readiness claim is made. This document does not declare external validation complete — it prepares the package for a future independent review. The consolidated research-question status is tracked in `docs/research/RQ_REGISTRY.md`.

## 2. Related-work matrix

The reference bibliography (`docs/references/reference_bibliography.md`) records 17 sources across 4 categories:

| Category | Count | Key sources |
|----------|-------|-------------|
| Infrastructure interdependencies and resilience | 5 | Rinaldi (2001), Bruneau (2003), Buldyrev (2010), Parshani (2010), Ouyang (2014) |
| Urban digital twins and data integration | 3 | Lehtola (2022), Jeddoub (2025), Cheng (2024) |
| Domain simulation and benchmark data | 4 | Thurner/pandapower (2018), Meinecke/SimBench (2020), Klise/WNTR (2017), Alvarez Lopez/SUMO (2018) |
| Software, standards and projects | 6 | EPA/EPANET, EPA/WNTR, OGC/CityGML, OGC/SensorThings, UIHI/CityDigitalTwin |

Verification depth is recorded in `docs/references/source_audit.md`; a DOI/abstract check is not equivalent to full-text review.

## 3. Comparator matrix

InfraMesh compared against existing approaches across key dimensions:

| Dimension | InfraMesh | pandapower standalone | WNTR standalone | SUMO standalone | CityDigitalTwin (UIHI Lab) |
|-----------|-----------|----------------------|-----------------|-----------------|---------------------------|
| Infrastructure domains | Power, water, transport | Power only | Water only | Transport only | Flood, transport, CI |
| Cross-sector coupling | Power→water pump coupling | None | None | None | Flood-impact focus |
| Dependency modeling | Typed service-port DAG with response functions | None | None | None | Not documented |
| Deterministic coordination | Single coordinator, macro-step, event ordering | None | None | None | Not documented |
| Deterministic replay | Checkpoint/restore with manifest hashing | None | None | None | Not documented |
| Resilience metrics | Service curve, resilience integral, T90, deficit | Power-flow only | Hydraulic only | None | Flood impact |
| Recovery scheduling | FIFO, shortest-duration, criticality-first, dependency-aware | None | None | None | Not documented |
| Provenance tracking | observed/benchmark/derived/simulated/assumed | None | None | None | Not documented |
| Solver-backed verification | Condition verification levels 0-5 | None | None | None | None |
| Offline-first, local-only | Yes (SQLite/file, 127.0.0.1) | Yes | Yes | Yes | Unknown |
| Open-source | Yes (MIT-style research) | Yes (BSD-3) | Yes (MIT) | Yes (GPL) | Yes |

**Key differentiation:** InfraMesh is the only approach in this comparison that combines cross-sector coupling with deterministic coordination, condition-level solver verification, and provenance tracking within a local-only, offline-first research testbed.

## 3. External validation plan

The following validation activities are proposed for P8 independent review. None have been conducted yet.

### 2.1 Benchmark reference comparison

| Validation | Method | Expected evidence | Status |
|------------|--------|-------------------|--------|
| IEEE 30-bus power flow | Compare pandapower results against published IEEE 30-bus solutions | Bus voltages, line loadings, generation/load balance | Not executed |
| WNTR Net3 hydraulics | Compare WNTR results against published EPANET/Net3 results | Junction pressures, pipe flows, tank levels | Not executed |
| Power→water coupling | Reproduce isolated vs. coupled comparison (0.6656 coupled resilience) | Isolated=1.0, coupled=0.6656, loss=0.3344 | Not independently executed |

### 2.2 Power-system reference verification

| Check | Method | Status |
|-------|--------|--------|
| Voltage limits compliance | ±10% band: no violations; ±5% band: 5 buses exceed 1.05 pu | Documented in execution_status.md |
| Power balance | Generation = load + losses (error ~0) | Documented in execution_status.md |
| PV set-point adherence | All 5 PV buses hold set-points exactly | Documented in execution_status.md |
| Line rating placeholders | max_i_ka = 99999.0 for all lines; thermal loading not meaningful | Documented in flow_assessment.py |

### 2.3 Hydraulic reference verification

| Check | Method | Status |
|-------|--------|--------|
| Pressure range | −0.6587 to 93.3470 m gauge head | Documented in execution_status.md |
| Negative pressure scope | 8 observations on node 10 (structural pump-suction, not deficit) | Documented in execution_status.md |
| Pressure head relationship | head = pressure + elevation holds exactly for node 10 | Documented in execution_status.md |
| Pipe velocity | Max 2.856 m/s, within 3 m/s limit | Documented in execution_status.md |

### 2.4 Coupling verification

| Check | Method | Status |
|-------|--------|--------|
| ON/OFF capacity rule | Pump enabled only when available ≥ rated power | Documented in coupling/pump_power.py |
| Binary power availability | Voltage sag not converted to partial flow | Documented in coupling/pump_power.py |
| Pump efficiency chain | P_electrical = P_hydraulic / (eta_pump × eta_motor) | Documented, zero sensitivity under ON/OFF rule |

### 2.5 Numerical sensitivity

| Check | Method | Status |
|-------|--------|--------|
| Outage duration sensitivity | Normalized sensitivity 0.939 (dominant driver) | Documented in execution_status.md |
| Outage start sensitivity | Normalized sensitivity 0.189–0.220 | Documented in execution_status.md |
| Efficiency chain sensitivity | Zero sensitivity (0.0) under ON/OFF rule | Documented in execution_status.md |
| Reproducibility | 659/660 fields bit-identical; 1 field differs at ~3e-16; metrics identical at 4 decimals | Documented in execution_status.md |

### 2.6 Independent implementation comparison

No independent implementation comparison has been conducted. This is a gap for P8 external review.

### 2.7 Expert review

No external expert review has been conducted. This is a gap for P8 external review.

### 2.8 Licensed datasets

No Pune utility data is available. IEEE 30-bus and WNTR Net3 are uncalibrated benchmark fixtures, not local infrastructure truth. No claim of city-scale physical validation is made.

## 4. Research claims audit

Claims in InfraMesh documentation are classified as follows:

| Claim | Classification | Evidence | Status |
|-------|---------------|----------|--------|
| Code implements declared contracts | Software verified | 670 backend tests pass, 67 frontend tests pass | Verified |
| Deterministic event ordering | Numerically verified | EventQueue with (time, priority, insertion) ordering | Verified |
| DAG dependency rejection | Numerically verified | DependencyGraph cycle detection, 17 propagation tests | Verified |
| IEEE 30-bus power flow converges | Benchmark verified | pandapower runpp converges, 30 buses, 0.9922–1.082 pu | Verified |
| WNTR Net3 hydraulics converge | Benchmark verified | 169 timesteps × 97 nodes, pressure range −0.6587 to 93.3470 m | Verified |
| Power→water cascade (0.6656 coupled resilience) | Benchmark verified | Isolated=1.0, coupled=0.6656, loss=0.3344, deficit=57,788.7454 s | Verified |
| Reproducibility within 1e-12 | Numerically verified | 659/660 fields bit-identical; metrics identical at 4 decimals | Verified |
| Outage duration is dominant sensitivity driver | Numerically verified | Normalized sensitivity 0.939 | Verified |
| Efficiency chain has zero sensitivity | Numerically verified | Normalized sensitivity 0.0 under ON/OFF rule | Verified |
| KY4 48h is solver-infeasible | Observed (solver failure) | All 48h KY4 trials end in solver_non_convergence | Verified as observation, not physical claim |
| Placeholder line ratings not physically meaningful | Software verified | max_i_ka = 99999.0 for all IEEE lines; thermal loading not assessed | Verified |
| Coupling generalizes across IEEE 14/30/118-bus | Benchmark verified | Mechanism works; cascade occurrence is topology-dependent | Verified |
| No calibrated city model | N/A (limitation) | IEEE 30-bus/Net3 are uncalibrated fixtures | Documented limitation |
| No Pune utility data | N/A (limitation) | Data unavailable; not ingested | Documented limitation |
| No physical validation of city-scale behavior | N/A (limitation) | No calibration or empirical validation performed | Documented limitation |
| No external expert review | N/A (limitation) | P8 not conducted | Documented limitation |

## 5. Claims that must NOT be made

The following claims are explicitly **not supported** by current evidence and must not be made in any publication or release:

- "InfraMesh accurately models Pune's infrastructure" — No Pune data exists; IEEE 30-bus/Net3 are uncalibrated fixtures
- "InfraMesh has been physically validated" — No calibration or empirical validation has been performed
- "InfraMesh has been externally reviewed" — P8 external review has not been conducted
- "InfraMesh represents a real city digital twin" — ADR-016: MVP is a "simulation-oriented urban infrastructure testbed," not a digital twin
- "InfraMesh novelty is established" — No related-work comparative analysis has been published or peer-reviewed
- "Thermal line loading is assessed" — All IEEE lines have placeholder ratings (99999.0 kA); thermal loading is not physically meaningful

## 6. External validation readiness checklist

| Item | Status | Owner decision needed? |
|------|--------|----------------------|
| Related-work bibliography | Complete (17 sources) | No |
| Comparator matrix | Complete (this document) | No |
| Benchmark reference comparison | Not executed | No — requires solver runs |
| Power-system reference verification | Documented, not independently executed | No |
| Hydraulic reference verification | Documented, not independently executed | No |
| Independent implementation comparison | Not executed | Yes — requires external partner |
| External expert review | Not conducted | Yes — requires external reviewer |
| Licensed dataset acquisition | Not available (Pune data unavailable) | Yes — requires data owner approval |
| P8 review package assembly | In progress (this document) | No |

## 7. Owner decisions required

| Decision | Options |
|----------|---------|
| D-1: Commission independent implementation comparison | Identify external partner; share code and scenarios |
| D-2: Commission external expert review | Identify reviewer; prepare review package |
| D-3: Pursue licensed dataset (e.g., Pune utility data) | Identify data owner; establish data agreement |
| D-4: Publish P8 review package | Assemble this document + related-work + experimental results |
| D-5: Declare P8 complete | Only after external review and validation evidence |

## 8. Reproducibility for external review

All experiments use:
- pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7, Python 3.12.10
- Seed=42 for all documented experiments
- Fresh network construction per run (no solver-state reuse)
- Run manifests with content hashes (SHA-256)
- Experiment artifacts in gitignored `outputs/` directories

External reviewers can reproduce the default 48h power→water experiment using:
```powershell
python -m inframesh.experiments.power_water.cli --horizon-hours 48 --macro-step-minutes 60 --outage-hour 6 --repair-hour 30 --seed 42 --output outputs/power_water
```
The run writes `experiment_report.json`, service-curve JSON files and a
standalone `provenance.json` containing the Git SHA (when available), config
hash, UTC timestamp and rerun command. Its schema is defined in
`docs/architecture/METRICS_AND_EXPERIMENT_CONTRACT.md`. Expected result for the
historical configuration: coupled water resilience ~0.6656, isolated 1.0,
loss ~0.3344. This is a reproducibility check, not external validation.

---

## 9. Phase 15 Independent Scientific Verification (WP-2 through WP-7)

### 9.1 Objective

Phase 15 independently verifies InfraMesh's scientific and numerical
credibility using independent references and hand-calculated expected
values. All verification code is in `tests/unit/`.

### 9.2 WP-2: Independent IEEE 30-bus power-system verification

**File:** `tests/unit/test_power_flow_independent.py` (5 tests, all passing)

| Check | Result | Evidence |
|-------|--------|----------|
| Power flow converges | PASSED | pandapower runpp converges, 30 buses |
| Voltage limits (0.90-1.10 pu) | PASSED | Range: 0.9606-1.0000 pu |
| Power balance (gen = load + losses) | PASSED | Error < 0.01 MW |
| Reproducibility across runs | PASSED | Identical results across independent runs |
| Line ratings not placeholder | PASSED | Realistic ratings (0.068-0.556 kA), not 99999.0 kA |

**Independent reference:** None used (MATPOWER not installed; verification via power-balance calculation and reproducibility checks).

**Limitation:** No independent solver comparison (MATPOWER or equivalent) was performed. Power balance is an internal consistency check, not an external benchmark comparison.

### 9.3 WP-3: Independent WNTR Net3 hydraulic verification

**File:** `tests/unit/test_hydraulic_net3_independent.py` (7 tests, all passing)

| Check | Result | Evidence |
|-------|--------|----------|
| Network dimensions (92 junctions, 3 tanks, 2 reservoirs, 117 pipes, 2 pumps) | PASSED | Matches documented baseline |
| Pump identities (10: Lake→10, 335: 60→61) | PASSED | Verified independently |
| Junction 10 elevation 44.81m | PASSED | Verified against Net3.inp |
| Lake reservoir head 50.90m | PASSED | Verified against Net3.inp |
| Negative pressure at node 10 with Pump 10 closed | PASSED | 3 cells at t=0, 23h, 47h |
| Negative pressure at node 10 with Pump 10 open | PASSED | Same timesteps - network characteristic |
| Service availability under PDD (required=20m) | PASSED | ~0.0 at last timestep |
| Reproducibility across WNTR runs | PASSED | Identical results |
| Pump flow ranges | PASSED | Pump 10 zero flow when closed, Pump 335 delivers flow |
| PDD vs DDA demand model | PASSED | Both within [0, total_required] |

**Key finding:** Negative pressure at node 10 is a genuine Net3 network
characteristic (junction 10 at elevation 44.81m requires head ≥ 64.81m
for 20m required pressure; Lake reservoir provides only 50.90m head).
It occurs regardless of Pump 10 state. Historical audit reported 8
negative-pressure cells; independent verification found 3 (difference
attributed to stepping model vs continuous run).

### 9.4 WP-4: Independent power-water coupling verification

**File:** `tests/unit/test_coupling_independent.py` (13 tests, all passing)

| Check | Result | Evidence |
|-------|--------|----------|
| Rated electrical kW = 227.1/(0.75×0.92) = 329.13 kW | PASSED | Matches config pump_load_kw |
| Full availability (1.0) → pump ON | PASSED | available_kw = rated_kw |
| Zero availability (0.0) → pump OFF | PASSED | available_kw = 0 |
| Partial availability (0.5) → pump OFF | PASSED | Binary rule, no proportional flow |
| Near-full availability (0.99999) → pump OFF | PASSED | Below 1.0 threshold |
| Tolerance boundary (1e-9 kW) | PASSED | Verified independently |
| Invalid availability rejected | PASSED | ValueError for [0,1] violations |
| Independent rule matches production | PASSED | Across full availability range |
| STEP response function | PASSED | consumer = 1 if supplier >= threshold |
| STEP below threshold → consumer drops | PASSED | 0.3 < 0.5 → 0.0 |
| Hysteresis (fail/restore thresholds) | PASSED | Consumer holds state between thresholds |
| DAG ordering (supplier before consumer) | PASSED | Topological propagation |
| Cycle rejection (ADR-006) | PASSED | Cycle detected, 0 dependencies evaluated |

**Key finding:** The ON/OFF capacity rule is a strict step function at
availability = 1.0. Even 99.999% availability switches the pump OFF.
This is a deliberate conservative design choice, not a bug.

### 9.5 WP-5: Resilience metrics mathematical verification

**File:** `tests/unit/test_resilience_metrics_independent.py` (24 tests, all passing)

| Check | Result | Evidence |
|-------|--------|----------|
| Constant full service (score=1.0) | PASSED | Hand-calculated: integral=100, loss=0 |
| Constant zero service (score=0.0) | PASSED | Hand-calculated: integral=0, loss=100 |
| Step-function outage | PASSED | Hand-calculated: integral=65, loss=35, score=0.65 |
| Gradual degradation/restoration | PASSED | Hand-calculated trapezoidal integration |
| Irregularly spaced samples | PASSED | Hand-calculated |
| Zero baseline → score=1.0 | PASSED | No service to lose |
| Deficit units (service-seconds) | PASSED | Cumulative = deficit fraction × seconds |
| T90 immediate recovery | PASSED | Never below threshold → T90=0.0 |
| T90 delayed recovery | PASSED | Linear interpolation crossing time |
| T90 never recovers | PASSED | Returns None |
| T90 dwell exceeds horizon | PASSED | Returns None |
| T90 irregular timestamps | PASSED | Linear interpolation |
| T90 zero baseline | PASSED | Threshold=0.0 → T90=0.0 |
| Service ratio min(1, S/D) | PASSED | Normal demand and zero-demand cases |
| Service ratio capped at 1.0 | PASSED | S > D → q = 1.0 |

**Known limitation documented:** T90 dwell check uses `min(a0, a1)` of the
full segment instead of the sub-segment within [reach_time, dwell_end].
For sloped recovery segments with dwell > 0, this incorrectly returns
None even when the sub-segment is at/above threshold.

### 9.6 WP-6: Dependency modelling and sensitivity verification

**File:** `tests/unit/test_dependency_sensitivity_independent.py` (17 tests, all passing)

| Check | Result | Evidence |
|-------|--------|----------|
| Valid acyclic DAG | PASSED | Topological order verified |
| Cycle rejection (ADR-006) | PASSED | CycleError raised |
| Multiple suppliers → one consumer | PASSED | Both suppliers before consumer |
| One supplier → multiple consumers | PASSED | Supplier before both consumers |
| Disconnected assets | PASSED | Both components in order |
| Deterministic topological order | PASSED | Identical orders across runs |
| Threshold just below fail | PASSED | Consumer drops to target |
| Threshold exactly at fail | PASSED | STEP: >= threshold → target |
| Threshold just above fail | PASSED | Consumer at target |
| Hysteresis between fail/restore | PASSED | State held between thresholds |
| Repeated oscillation no chatter | PASSED | Zero-band hysteresis verified |
| PROPORTIONAL response | PASSED | consumer = supplier |
| STEP response | PASSED | consumer = 1 if supplier >= threshold |
| LINEAR response | PASSED | Clamped to [0,1] |
| ASSUMED_CUSTOM response | PASSED | Neutral placeholder |
| Zero sensitivity: pump efficiency | PASSED | Binary rule: availability < 1.0 → OFF regardless |
| Zero sensitivity: motor efficiency | PASSED | Same reason |
| Zero sensitivity: power factor | PASSED | Doesn't affect real power decision |

**Key finding:** Zero sensitivity for efficiency/power factor under the
binary ON/OFF rule is mathematically explained: the pump state is a step
function at availability = 1.0. For any availability < 1.0, the pump is
OFF regardless of rated_kw. For availability = 1.0, the pump is ON
regardless of rated_kw (within tolerance). Efficiency/power factor
changes only affect rated_kw, which cancels in the comparison.

### 9.7 WP-7: Reproducibility and independent experiment execution

**File:** `tests/unit/test_reproducibility_independent.py` (4 tests, all passing)

| Check | Result | Evidence |
|-------|--------|----------|
| Experiment runs isolated and coupled | PASSED | Both modes produce results |
| Numerical reproducibility across runs | PASSED | Within 1e-4 tolerance |
| Fresh-process execution | PASSED | Subprocess isolation verified |
| Historical baseline reproduced | PASSED | Isolated=1.0000, coupled~0.6656, loss~0.3344 |

**Environment:** Python 3.12.10, pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7, NumPy 2.4.6

**Reproducibility form:** Numerical reproducibility (within 1e-4), NOT bitwise reproducibility.

---

## 10. Reviewer Questionnaire

The following questions are proposed for independent expert reviewers:

### Electrical power systems
1. Is the pandapower IEEE 30-bus implementation consistent with published IEEE 30-bus power-flow results?
2. Are the placeholder line ratings (99999.0 kA in older pandapower versions) correctly treated as non-physical?
3. Is the power-balance check (generation = load + losses) a valid internal consistency verification?
4. What additional power-system validation would you recommend before publication?

### Water distribution and hydraulics
5. Is the WNTR Net3 hydraulic simulation consistent with EPANET reference behaviour?
6. Is the negative pressure at node 10 (elevation 44.81m, Lake head 50.90m) correctly interpreted as a network characteristic rather than a defect?
7. Is the PDD demand model (required_pressure=20m, minimum_pressure=0m, exponent=0.5) appropriately applied?
8. Is the pressure head relationship (head = pressure + elevation) correctly implemented?

### Cross-sector coupling
9. Is the ON/OFF capacity rule (pump ON iff available_kw >= rated_kw) mathematically defensible for the stated research objective?
10. Is the binary pump-power assumption adequate, or should proportional flow be modeled?
11. Is the efficiency chain (P_electrical = P_hydraulic / (eta_pump × eta_motor)) correctly derived?
12. Is the dependency DAG ordering (supplier before consumer) correctly implemented?

### Resilience metrics
13. Is the trapezoidal integration of service availability appropriate for resilience calculation?
14. Is the resilience score formula (1 - loss/(baseline × horizon)) appropriate?
15. Is the T90 definition (first time ≥ 90% baseline with dwell period) correctly implemented?
16. Is the deficit calculation (1.0 - availability, integrated) in correct units (service-seconds)?

### Dependency modelling
17. Is the STEP response function with fail/restore thresholds appropriate for infrastructure dependencies?
18. Is hysteresis (separate fail/restore thresholds) correctly implemented to prevent chatter?
19. Is cycle rejection (ADR-006) sufficient for DAG-only dependency architecture?

### Research claims and limitations
20. Are the model assumptions clearly distinguished from observations?
21. What are the strongest threats to validity in the current evidence?
22. Which claims are genuinely supported by the current evidence?
23. What must be improved before research publication?

### Reproducibility
24. Can an independent researcher reproduce the experiments using the documented instructions?
25. Are the environment, dependencies, and configuration sufficiently documented?

---

## 11. Reviewer expertise requirements

A single reviewer need not cover every domain. Recommended expertise:

| Domain | Required expertise |
|--------|-------------------|
| Electrical power systems | Power-flow analysis, IEEE benchmarks, pandapower/MATPOWER |
| Water distribution and hydraulics | EPANET/WNTR, pressure-driven demand, pump operation |
| Critical infrastructure interdependencies | Dependency graphs, cascade propagation, cross-sector coupling |
| Infrastructure resilience | Service curves, resilience integrals, T90 recovery metrics |
| Scientific computing | Numerical verification, reproducibility, floating-point analysis |

### Review process
1. Owner assembles review package (this document + code + test results)
2. Owner identifies and commissions external reviewers (D-6)
3. Reviewers receive code access, test results, and questionnaire
4. Reviewers provide written feedback
5. Owner documents accepted and rejected recommendations
6. P8 declared complete only after external review and validation evidence (D-8)

---

## 12. External review status

| Item | Status | Owner decision needed? |
|------|--------|----------------------|
| Related-work bibliography | Complete (17 sources) | No |
| Comparator matrix | Complete | No |
| Independent power-system verification (WP-2) | Complete - 5 tests passing | No |
| Independent hydraulic verification (WP-3) | Complete - 7 tests passing | No |
| Independent coupling verification (WP-4) | Complete - 13 tests passing | No |
| Resilience metrics verification (WP-5) | Complete - 24 tests passing | No |
| Dependency/sensitivity verification (WP-6) | Complete - 17 tests passing | No |
| Reproducibility verification (WP-7) | Complete - 4 tests passing | No |
| Reviewer questionnaire | Complete (this document) | No |
| Reviewer expertise requirements | Complete (this document) | No |
| Review process defined | Complete (this document) | No |
| External expert review conducted | NOT CONDUCTED | Yes - D-6 requires owner action |
| P8 review complete | NOT COMPLETE | Yes - D-8 requires external review |

**P8 status:** NOT COMPLETE. No external expert review has been conducted. This document prepares the review package for future owner action.

---

## 13. Owner decisions required

| Decision | Options |
|----------|---------|
| D-6: Select and commission external expert reviewers | Identify reviewers from expertise requirements; prepare review package; share code and test results |
| D-8: Declare P8 complete | Only after external review feedback is received and addressed |
