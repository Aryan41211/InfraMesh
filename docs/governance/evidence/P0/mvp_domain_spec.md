# P0 MVP Domain Specification

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Purpose

Define the MVP domain model: asset classes, service ports, units, temporal resolution, assumptions, provenance classes, and failure/recovery semantics. This is the specification that P1 will implement as typed schemas.

## 2. Asset classes

| Asset class | Domain | Provenance class (MVP) | Example |
|---|---|---|---|
| Bus | Power | `benchmark` (SimBench candidate) | Electrical substation node |
| Line | Power | `benchmark` | Transmission/distribution line |
| Transformer | Power | `benchmark` | Voltage step-down |
| Load | Power | `benchmark` | Demand point |
| Junction | Water | `benchmark` (EPANET/WNTR candidate) | Network node |
| Pipe | Water | `benchmark` | Water main |
| Tank | Water | `benchmark` | Storage |
| Pump | Water | `benchmark` | Boosting pump |
| Reservoir | Water | `benchmark` | Source |
| Road segment | Transport | `benchmark` (OSM) | Road edge |
| Intersection | Transport | `benchmark` (OSM) | Junction/node |
| Facility | Synthetic | `simulated` / `assumed` | Hospital, fire station, shelter |
| Depot | Synthetic | `simulated` / `assumed` | Repair crew depot |

## 3. Service ports and units

| Service port | Domain | Unit (SI-derived) | Temporal support |
|---|---|---|---|
| power_available_fraction | Power | dimensionless [0,1] | instantaneous |
| supply_mw | Power | MW | instantaneous |
| voltage_pu | Power | pu (relative) | instantaneous |
| line_loading_percent | Power | % | instantaneous |
| pressure_service_fraction | Water | dimensionless [0,1] | instantaneous |
| pressure_psi | Water | psi | instantaneous (convert to kPa internally) |
| flow_m3h | Water | m³/h | interval_total |
| tank_level_ft | Water | ft | instantaneous |
| accessibility_ratio | Transport | dimensionless [0,1] | instantaneous |
| travel_time_s | Transport | s | instantaneous |
| road_connected | Transport | boolean | instantaneous |

**Unit rule:** No unitless physical quantity at adapter boundaries (validation plan quality gate). kW/kWh/kVA, bar/kPa, m³/h/m³ not mixed without explicit conversion. PSI converted to kPa at boundary.

## 4. Temporal resolution

| Item | Value | Notes |
|---|---|---|
| Base time unit | Seconds | Integer ticks; no floating-point event keys |
| Scenario origin | t0 = 0 | All scenario time relative to t0 |
| Wall-clock | Separate UTC field | Not mixed with simulation time |
| Power snapshot | At macro boundaries | Steady-state; no internal step exposure |
| Water reporting | Declared reporting steps | WNTR internal hydraulic steps encapsulated |
| Road graph | Static per boundary | Closures applied at boundary |
| Macro-step | Configurable (seconds) | Sensitivity tested before P2 gate |

## 5. Dependency model

A dependency is directed `supplier → consumer` and specifies:

- Supplier/consumer asset and service port
- Service type and unit
- Nominal demand/capacity and service aggregation rule
- Response curve/type, threshold, delay, update cadence
- Backup source, capacity/energy, depletion model
- Separate fail/restore thresholds (hysteresis)
- Provenance, evidence, confidence/uncertainty, version

**Provenance rule:** Every dependency carries a provenance class. Qualitative relationships are marked `assumed` and sensitivity-swept. A power availability fraction is NOT automatically equal to pump water-output fraction; an explicit response function is required.

**Graph constraint:** Dependency graph must be a DAG. Validated with topological sort; cycles rejected (ADR-006).

## 6. Assumptions (explicit, not silent)

| ID | Assumption | Provenance | Sensitivity required |
|---|---|---|---|
| A-01 | Power availability fraction → pump availability (linear with backup) | `assumed` | Yes (threshold, slope, delay) |
| A-02 | Pressure service fraction = pump availability (linear) | `assumed` | Yes |
| A-03 | Road closure affects crew travel time only, not water/power physics | `assumed` | Yes |
| A-04 | Synthetic facility demand values | `assumed` | Yes |
| A-05 | Benchmark networks represent solver-valid topology (not local truth) | `benchmark` | N/A |

No physical relationships or thresholds are silently invented (co-simulation design rule).

## 7. Failure and recovery semantics

| Item | Semantics |
|---|---|
| Failure | Service degradation, not automatic physical asset damage |
| Detection | At macro boundary, after dependency evaluation |
| Backup | Modelled with capacity/energy and depletion curve |
| Hysteresis | Separate fail/restore thresholds to prevent threshold chatter |
| Recovery | Repair task starts/completes under declared crew + duration assumptions |
| T90 | First time service reaches 90% of baseline and remains for predeclared dwell |
| Non-convergence | Never hidden; run marked failed/partial per documented enum |

## 8. Excluded physics (MVP)

- No EMT / transient electromagnetic power simulation
- No live-calibrated hydraulic modelling
- No calibrated microscopic traffic
- No water-quality assurance beyond pressure/flow
- No real SCADA/OT integration or control action

## 9. Status

**DRAFT** — Pending P1 implementation as typed schemas with provenance + units. No physical accuracy claims are made; calibration requires observed data (out of scope for MVP).
