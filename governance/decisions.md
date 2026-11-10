# Architecture Decision Record Log

Statuses: **Accepted**, **Provisional**, **Deferred**, **Rejected**. Change only with evidence and impact analysis.

## ADR-001 — Simulation-first scope (Accepted)

InfraMesh begins as a research testbed, not a live operational digital twin. Real telemetry/control is out of scope.

## ADR-002 — Provenance layers remain separate (Accepted)

OSM geography, benchmark networks, derived geometry and synthetic assets are separate layers. Provenance is visible in the UI and exports.

## ADR-003 — Modular monolith (Accepted for MVP)

One backend deployment with domain modules and a simulation worker if isolation/long jobs require it. Microservices/brokers deferred.

## ADR-004 — One authoritative simulation clock (Accepted)

A deterministic coordinator owns macro-time/event ordering. Domain solvers retain their own internal steps. Do not run SimPy and a custom scheduler as competing clocks.

## ADR-005 — Domain fidelity (Accepted for MVP)

Power: pandapower steady-state/quasi-static snapshots. Water: EPANET/WNTR extended-period hydraulics. Transport: static graph and accessibility estimates; SUMO deferred.

## ADR-006 — MVP dependency graph is acyclic (Accepted)

Edges are supplier service → consumer service. Reject cycles at validation. Later cyclic coupling needs a declared bounded convergence algorithm, tolerance, damping/hysteresis and non-convergence policy.

## ADR-007 — CRS (Provisional)

EPSG:4326 for source interchange; projected metric CRS for distance/area; EPSG:3857 for web display only. EPSG:32643 is a candidate for Pune AOI, to be confirmed in P0.

## ADR-008 — Storage (Provisional)

PostgreSQL/PostGIS preferred when justified. SQLite/file prototype allowed only with migration path. Run inputs/results immutable and hash-addressed.

## ADR-009 — Recovery optimisation staged (Accepted)

Compare FIFO, shortest-duration, criticality-first and dependency-aware greedy before CP-SAT/MILP.

## ADR-010 — ML deferred (Accepted)

No ML in MVP; require dataset, target, baseline and independent evaluation first.

## ADR-011 — Map renderer != tile provider (Accepted)

MapLibre renders; tiles/styles require separately licensed provider or self-hosting. Never bulk-download standard OSM tiles.

## ADR-012 — Benchmark topology must not masquerade as local infrastructure (Accepted)

Do not overlay a benchmark network on real-city geography in a way that implies observed placement. Synthetic placement must be explicit.

## ADR-013 — Public outputs avoid sensitive infrastructure details (Accepted)

Use synthetic/generalized assets; do not publish exact real utility locations, capacities or vulnerabilities.

## ADR-014 — Runtime versions after compatibility proof (Provisional)

Pin versions after P0 tests OS, Python, Node, native libraries and solvers.

## ADR-015 — Git workflow (Accepted)

Main only unless directed otherwise. One-file validate → diff review → focused Conventional Commit → push if possible. No force push/history rewrite.

## ADR-016 — Digital twin terminology (Accepted)

Use “simulation-oriented urban infrastructure testbed” for MVP. Stronger twin claim requires data synchronization/lifecycle evidence and validation.
