# Water Adapter — WNTR/EPANET Integration

## Purpose

The water adapter translates WNTR/EPANET water network models into the
canonical InfraMesh `Asset` / `ServicePort` / `Dependency` contracts
defined in `domain/`. It sits between the WNTR/EPANET solver and the
simulation coordinator (P3), exposing water network state at macro-step
boundaries.

## Adapter contract

- `build(net)` — accepts a WNTR water network model and returns an
  `AdapterResult` with canonical assets, ports, dependencies and topology.
- `build_from_synthetic()` — builds from deterministic synthetic data
  without WNTR, enabling development and testing before solver
  installation/licensing is approved.
- `validate()` — runs adapter self-validation before coupling (P2 gate).

## Installation requirements

WNTR (which bundles EPANET) is an **optional** solver dependency. The
adapter degrades gracefully when WNTR is not installed.

### Install WNTR

```bash
pip install wntr
```

WNTR version verified in P0: 1.5.0 (Python 3.12.10). WNTR bundles
EPANET 2.2 hydraulics engine.

## Licensing

WNTR is published under the BSD 3-Clause License. EPANET 2.2 is
published by the U.S. EPA. Review both licenses before incorporating
WNTR/EPANET networks into InfraMesh outputs. Water test network
licenses (e.g. Net3, other EPANET test networks) are reviewed separately
in `evidence/P0/dataset_governance/decisions.md` — the `.inp` license
must be reviewed separately from the software license.

## Benchmark selection status

No benchmark water network is currently selected or license-approved
(open P0 condition). The water adapter can be developed and tested using
`build_from_synthetic()` with the synthetic district fixture.
Benchmark-specific validation remains blocked until benchmark selection
and licensing are resolved.

## Roadmap position

P2 — Independent domain adapters. Gate: each adapter passes its own
validation before coupling to the coordinator (P3).

## Files

- `adapters/water/__init__.py` — package public API
- `adapters/water/water_adapter.py` — water adapter implementation
- `adapters/water/README.md` — this file
