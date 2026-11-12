# Power Adapter — pandapower Integration

## Purpose

The power adapter translates pandapower network models into the canonical
InfraMesh `Asset` / `ServicePort` / `Dependency` contracts defined in
`domain/`. It sits between the pandapower solver and the simulation
coordinator (P3), exposing power network state at macro-step boundaries.

## Adapter contract

- `build(net)` — accepts a pandapower `pandapowerNet` object and returns an
  `AdapterResult` with canonical assets, ports, dependencies and topology.
- `build_from_synthetic()` — builds from deterministic synthetic data
  without pandapower, enabling development and testing before solver
  installation/licensing is approved.
- `validate()` — runs adapter self-validation before coupling (P2 gate).
  Checks asset domain/type validity, port-asset references,
  dependency-port references, dependency graph acyclicity (ADR-006), and
  config hash determinism.

## Installation requirements

pandapower is an **optional** solver dependency. The adapter degrades
gracefully when pandapower is not installed:

| Scenario | Behaviour |
|----------|-----------|
| pandapower installed | `build(net)` works with real pandapower networks |
| pandapower not installed | `build(net)` returns a FAILED result with a clear error; `build_from_synthetic()` works normally |

### Install pandapower

```bash
pip install pandapower
```

pandapower version verified in P0: 3.5.6 (Python 3.12.10).

## Licensing

pandapower is published under the BSD 3-Clause License. Review the
pandapower license before incorporating pandapower networks into
InfraMesh outputs. Dataset licenses (e.g. SimBench grids) are reviewed
separately in `evidence/P0/dataset_governance/decisions.md`.

## Benchmark selection status

No benchmark power network is currently selected or license-approved
(open P0 condition). The power adapter can be developed and tested
using `build_from_synthetic()` with the synthetic district fixture.
Benchmark-specific validation (reference cases, expected ranges) remains
blocked until benchmark selection and licensing are resolved.

## Roadmap position

P2 — Independent domain adapters. Gate: each adapter passes its own
validation before coupling to the coordinator (P3).

## Files

- `adapters/power/__init__.py` — package public API
- `adapters/power/power_adapter.py` — power adapter implementation
- `adapters/power/README.md` — this file
