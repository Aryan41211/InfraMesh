# Co-Simulation Design

## 1. Purpose

Coordinate different domain models without pretending their physics or native time steps are identical. The coordinator schedules common exchange boundaries; each adapter owns solver-specific advancement and reports the time interval/state it actually computed.

## 2. One time authority

The InfraMesh coordinator is the only owner of macro-time. MVP must not use a custom scheduler and SimPy as competing clocks.

- Use integer simulation ticks in a declared base unit (seconds recommended) or a precisely specified decimal representation. Avoid floating-point timestamps as event keys.
- Scenario time is relative to `t0`; wall-clock execution timestamps are separate UTC fields.
- Event order at one timestamp is versioned: (1) exogenous events, (2) repair/backup transitions, (3) domain solves, (4) dependency evaluation, (5) metric snapshots, (6) persistence.
- Use stable tie-breakers; do not depend on hash-map iteration order.

## 3. Domain time semantics

| Domain | Native semantics | InfraMesh boundary contract |
|---|---|---|
| Power/pandapower | Steady-state power flow/OPF and time-series workflows; not EMT transient simulation | Solve snapshot at declared macro boundaries using current loads/generation/topology; expose convergence, voltage, loading and supply metrics |
| Water/EPANET-WNTR | Extended-period hydraulics with internal hydraulic/reporting steps | Adapter takes horizon and explicit hydraulic/reporting options; returns time-indexed pressure/flow/tank outputs and solver status; coordinator consumes declared samples/aggregates |
| Road/NetworkX MVP | Static graph algorithms and closure/time-weighted paths | Apply closures at boundary; compute accessibility and crew travel-time approximation |
| SUMO later | Dynamic microscopic/mesoscopic simulation with internal steps and TraCI | Add only after demand/calibration data and a tested synchronization spike; not part of MVP |

Do not assume every solver supports identical `advance_to(t)` behaviour. Document whether an adapter performs a snapshot, interval simulation or internal trajectory.

## 4. Adapter contract (conceptual)

Each adapter provides:

- `validate(model, config) -> ValidationReport`
- `initialize(model, initial_state, t0) -> AdapterState`
- `solve_boundary(state, boundary_time, inputs) -> AdapterResult`
- `snapshot(state) -> StateSummary`
- `close(state) -> None`

`AdapterResult` records requested boundary, actual covered interval, output timestamps, unit/schema version, solver version, convergence/status, warnings, diagnostic reference and content hash. Reject unsupported time requests; never return stale outputs as current.

## 5. Typed dependency semantics

A dependency is directed `supplier → consumer` and specifies:

- supplier/consumer asset and service ports;
- service type and unit (e.g. power kW, water flow m³/h, pressure kPa, accessibility ratio dimensionless);
- nominal demand/capacity and service aggregation rule;
- response curve/type, threshold, delay and update cadence;
- backup source, capacity/energy and depletion model where applicable;
- separate fail/restore thresholds (hysteresis) to prevent threshold chatter;
- provenance, evidence, confidence/uncertainty and version.

Do not make every link binary. Use continuous service fractions where meaningful. If a relationship is qualitative, mark it assumed and sweep plausible values. A power availability fraction is not automatically the same as pump water-output fraction; an explicit response function is required.

## 6. MVP graph constraint

Dependency graph must be a DAG. Validate with topological sort; reject cycles and report a cycle path. Do not try unbounded iterative propagation.

Future cyclic coupling requires a decision record and a bounded algorithm with iteration order, max iterations, residual/tolerance, damping/hysteresis, convergence test and non-convergence policy.

## 7. Example: electricity → pump → hospital water service

1. Power adapter computes electrical service at pump supply port.
2. Dependency function maps power fraction and backup endurance to pump availability; this is an assumption unless supported by pump data.
3. Water adapter computes pressure/flow from pump state in the EPANET/WNTR network.
4. Hospital demand node service is compared with declared demand/minimum threshold.
5. Record service degradation, not automatic physical damage to hospital.

Road closures may affect repair crew route estimates. They do not alter water/power physics unless a separate typed dependency says so.

## 8. Units and temporal support

Store value + unit + support (`instantaneous`, `interval_average`, `interval_total`). Use SI-derived units where practical. Do not mix kW/kWh/kVA, bar/kPa, m³/h/m³ without conversions and semantic checks. Aggregation across internal solver steps must be explicit and testable.

## 9. Determinism

Run manifest pins network hashes, solver/adapter/coordinator versions, settings, model schema, scenario hash, parameters, seed and event-order semantics. Document floating-point tolerances across builds; do not hide differences by coarse rounding.

## 10. Required tests

- Stable output/event order for fixed input and seed.
- Deterministic same-time event ordering.
- Reject invalid units and stale output.
- Report solver non-convergence and incomplete time coverage.
- Catch direct and indirect dependency cycles.
- Test backup depletion, hysteresis and restoration.
- Measure macro-step sensitivity where coupling outcomes may change.

## 11. Condition verification levels

Operating conditions must not be conflated as they move through the adapter
pipeline. Each condition carries a verification level:

| Level | Meaning | Evidence |
|---|---|---|
| 0 | Received | Adapter accepted the condition into its store |
| 1 | Validated | Condition satisfies the operating-condition contract |
| 2 | Applied | Condition translated into simulator configuration |
| 3 | Configuration verified | Configured initial state matches expected state |
| 4 | Solver verified | Time-indexed solver output matches expected state |
| 5 | Effect assessed | Hydraulic outputs (flow, head, pressure) assessed |

Configuration state (`initial_status`) is **not** solver state. A condition must
only reach level 4 after comparing genuine time-indexed solver results (for
example WNTR `results.link["status"]`) against the expected operating state,
across every sampled timestep in the step. A missing solver result, a failed
solver run, or a non-zero solver error code must never produce a successful
verification result. Zero flow must not be conflated with a disabled pump:
status and hydraulic effect are assessed separately.

The manifest records `condition_summary` (generated, received, applied,
configuration_verified, solver_verified, effect_assessed, rejected, unresolved,
failed, result_unavailable, not_consumed) and `manifest_schema_version` so
readers can distinguish pre- and post-solver-verification manifests.
