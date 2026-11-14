# InfraMesh Superplan

## North star

A transparent, reproducible simulation platform that explains cross-sector service disruption and recovery across electricity, water and transport.

## Design principles

1. Evidence before implementation: source/version/license/tool compatibility in P0.
2. Separate geography from engineering truth: real streets do not make synthetic utility nodes real.
3. Domain solvers remain authoritative for their own physics.
4. One coordinator owns simulation macro-time and event ordering.
5. Each dependency describes service, units, response, threshold, delay, backup and restoration.
6. Deterministic baselines before stochastic complexity or ML.
7. Fail closed on invalid topology, units, unsupported solver state and non-convergence.
8. Security by design; no real OT integration.
9. Modular monolith before distributed services.
10. Novelty/performance claims require systematic comparison and statistical evidence.

## System layers

Experience (map/scenario/run views) → FastAPI application layer → simulation coordinator → domain adapters (power/water/road) → dependency evaluator → canonical model → PostGIS/artefacts. Observability records run IDs, event IDs, timings, warnings and diagnostics.

## Conceptual simulation loop

1. Load versioned networks, scenario and dependency graph.
2. Validate provenance, units, topology, seed, parameters and solver compatibility.
3. Initialise at `t0`.
4. Coordinator chooses next macro boundary.
5. Apply exogenous events and state transitions in deterministic order.
6. Call affected domain adapters using explicit boundary conditions.
7. Validate outputs and map them to service indicators.
8. Evaluate dependency edges (MVP DAG only).
9. Persist snapshots and event explanations with simulation time and lineage.
10. Continue to horizon or explicit failure/stop condition.

Do not let SimPy and a custom scheduler both own time. MVP uses a single deterministic coordinator. SimPy is deferred unless a concrete requirement justifies replacing/embedding it with one clock authority.

## Provisional stack — P0 must validate compatibility

| Concern | Candidate | Caveat |
|---|---|---|
| Backend | Python, FastAPI, Pydantic | Pin after solver/OS compatibility proof |
| Power | pandapower + SimBench | Steady-state/quasi-static; German benchmark, not Pune |
| Water | EPANET 2.2 + WNTR | Verify exact test-network data license |
| Road graph | OSM + NetworkX | Route/accessibility approximation, not traffic simulation |
| Dynamic traffic later | SUMO | Add only with demand/calibration and co-simulation spike |
| Recovery optimisation later | OR-Tools CP-SAT/MILP | CP-SAT requires integer-scaled coefficients |
| Spatial DB | PostgreSQL/PostGIS | Adopt if relational/spatial needs justify it |
| GIS | GeoPandas, Shapely, pyproj | CRS/geometry validation required |
| UI | React, TypeScript, Vite, MapLibre GL JS | Tile provider is separately licensed |
| Tests | pytest, Playwright | Add only as needed |

Do not pin Python 3.12 simply because it appeared in an earlier draft. Decide only after checking pandapower, WNTR/EPANET, geospatial libraries and OS.

## ML

ML is optional and deferred. First establish deterministic physical/network simulation and optimisation baselines. Later candidates include failure-duration modelling or surrogate acceleration, only with data provenance, leakage controls, held-out evaluation, calibration and an uncertainty plan.

## Research strategy

Compare independent-sector and coupled runs under identical scenarios, network versions, seeds and repair resources. Evaluate service loss, cumulative resilience, recovery time, facility service, uncertainty, fairness and runtime. Report null/negative results.

## Delivery stages

P0 evidence/feasibility; P1 canonical model; P2 independent adapters; P3 coordinator; P4 dependencies/scenarios; P5 recovery; P6 metrics/sensitivity/optimization; P7 UI/maps; P8 research validation; P9 security/release. See `roadmap/master_roadmap.md`.
