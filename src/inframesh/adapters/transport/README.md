# Transport Adapter — NetworkX/OSM Road Graph Integration

## Purpose

The transport adapter translates OSM / NetworkX road graph models into
the canonical InfraMesh `Asset` / `ServicePort` / `Dependency` contracts
defined in `domain/`. It sits between the NetworkX road graph solver and
the simulation coordinator (P3), exposing road network accessibility at
macro-step boundaries.

## Adapter contract

- `build(road_graph)` — accepts a NetworkX `Graph`/`DiGraph` road graph
  and returns an `AdapterResult` with canonical assets, ports, and
  topology. Road segments become `road_segment` assets; road nodes
  become `road_node` assets.
- `build_from_synthetic()` — builds from deterministic synthetic data
  without NetworkX, enabling development and testing.
- `validate()` — runs adapter self-validation before coupling (P2 gate).
  Checks for false road intersections (bridge/tunnel/grade separation
  per ADR-007/012), port-asset references, and config hash determinism.

## Installation requirements

NetworkX is a **required** dependency for the transport adapter (already
installed in this environment: NetworkX 3.4.2).

OSM data is optional — the adapter can work with synthetic road graphs
or OSM-derived NetworkX graphs. OSM data is subject to the ODbL license;
review `evidence/P0/dataset_governance/decisions.md` before incorporating
OSM data into InfraMesh outputs.

## Road graph integrity (ADR-007/012)

The transport adapter must not create false road intersections where
roads cross without connecting (bridges, tunnels, grade-separated
roads). The `validate()` method checks for this by verifying that all
road segment endpoints reference existing road nodes and that no
implicit intersections are inferred from geometry alone.

## Benchmark selection status

No benchmark road network is currently selected or license-approved
(open P0 condition). The transport adapter can be developed and tested
using `build_from_synthetic()` with the synthetic district fixture.

## Roadmap position

P2 — Independent domain adapters. Gate: each adapter passes its own
validation before coupling to the coordinator (P3).

## Files

- `adapters/transport/__init__.py` — package public API
- `adapters/transport/transport_adapter.py` — transport adapter implementation
- `adapters/transport/README.md` — this file
