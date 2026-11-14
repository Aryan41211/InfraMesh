# P0 Co-Simulation Spike

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Purpose

Demonstrate the co-simulation coordination mechanics with the smallest practical experiment:
- one authoritative simulation clock
- deterministic event ordering
- explicit time units
- typed adapter inputs/outputs
- a coordinator-to-adapter exchange
- an assumed power→pump→water dependency
- fixed-seed repeatability
- same-timestamp event ordering
- DAG validation and cycle rejection

## 2. Files

| File | Role |
|---|---|
| `evidence/P0/cosim_spike.py` | Spike implementation (coordinator, adapters, DAG validator, scenario runner) |
| `evidence/P0/test_cosim_spike.py` | pytest suite (13 tests) |
| `evidence/P0/hydraulic_baseline_review.py` | Net3 pressure review (separate) |

## 3. Design position (aligned with `architecture/cosimulation_design.md`)

| Requirement | How the spike demonstrates it |
|---|---|
| One authoritative simulation clock | `Coordinator` owns `self.tick` (integer, seconds). Adapters receive `tick`; no adapter advances time independently. |
| Deterministic event ordering | `Event.sort_key()` = `(tick, EventType order, name)`; stable tie-breaker, no hash-map iteration dependence. |
| Explicit time units | `TICK_UNIT = "seconds"`; scenario time relative to `t0 = 0`; wall-clock stored separately as UTC. |
| Typed adapter I/O | `AdapterInput(tick, unit, payload)` / `AdapterResult(adapter, requested_tick, actual_tick, unit, status, output, warnings, content_hash)`. |
| Coordinator-to-adapter exchange | Coordinator calls `power.solve` → dependency/pump rule → `water.solve` → `road.solve` at declared macro boundaries. |
| Typed dependency semantics | `pump_availability_rule()` maps power fraction + backup endurance → pump availability; declared `assumption_provenance: "assumed"`. |
| MVP graph is DAG | `DependencyGraph.topological_order()` (Kahn's algorithm); `CycleError` raised on cycles. |
| Determinism / repeatability | `run_scenario(seed=42)` produces identical `event_log` and `content_hash` across runs. |
| Same-timestamp ordering | Six events at tick 5 ordered: EXOGENOUS → REPAIR → SOLVE → DEPENDENCY → METRIC → PERSIST. |

## 4. What the spike proves

- A single coordinator can own simulation time (integer ticks, seconds).
- Event ordering at the same timestamp is deterministic and versioned.
- Adapters expose typed inputs/outputs with content hashes.
- A power→pump→water dependency can be evaluated through an explicit (assumed) response function.
- Road reachability (real NetworkX) responds to closures at a boundary.
- Fixed-seed runs are byte-identical.
- Dependency cycles are detected and rejected.

## 5. What the spike does NOT prove

- **Physical co-simulation validity:** Power and water adapters are stubs with explicitly declared assumptions (`assumption_provenance: "assumed"`). No real pandapower or WNTR solve is coupled.
- **Real solver time semantics:** pandapower solves steady-state snapshots; WNTR runs extended-period hydraulics with internal steps. The spike does not reconcile these.
- **Numerical tolerances across macro-steps:** No macro-step sensitivity measured.
- **Backup depletion over realistic horizons:** The rule is linear and illustrative.

## 6. Adapter labels

| Adapter | Type | Basis |
|---|---|---|
| Power | STUB | Assumed availability fraction; not a pandapower solve |
| Water | STUB | Assumed pressure = pump availability; not a WNTR/EPANET solve |
| Road | REAL | NetworkX static graph (verified in `experiment_networkx.py`) |

## 7. Test results

13/13 tests passed:
- clock/integer ticks, single clock, same-timestamp ordering
- typed adapter input/output
- power→pump→water assumed rule propagation
- no-disruption full service
- pump rule is explicit assumption (boundary values)
- fixed-seed repeatability
- DAG topological order, cycle rejection
- road adapter connected/disconnected with real NetworkX

Command: `python -m pytest evidence/P0/test_cosim_spike.py -v` → **13 passed**.

## 8. Limitations

- Stub adapters must be replaced with real pandapower/WNTR adapters in P2/P3.
- The pump rule is an assumption; sensitivity sweep required before any physical claim.
- No wall-clock vs simulation-time drift measured (single short run).
