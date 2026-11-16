# External Validation and P8 Review Preparation — InfraMesh

**Status:** Draft — owner/legal review required before public release  
**Date:** 2026-11-17  
**Phase:** W-10 (external validation and P8 review preparation)

## 1. Objective

Prepare the evidence required for independent research review and external validation. P8 (research validation) has not been conducted; no novelty or paper-readiness claim is made. This document does not declare external validation complete — it prepares the package for a future independent review.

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
python -m experiments.power_water.cli --horizon-hours 48 --outage-hour 6 --repair-hour 30
```
Expected result: coupled water resilience 0.6656, isolated 1.0, loss 0.3344.
