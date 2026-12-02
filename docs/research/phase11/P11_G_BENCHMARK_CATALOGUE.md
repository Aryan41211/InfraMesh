# Phase 11 — Benchmark Catalogue

**Date:** 2026-12-02  
**Branch:** `main`  
**Status:** Draft  
**Classification:** Local research-engineering catalogue, not external validation  

This catalogue lists all benchmark networks available for Phase 11 experiments,
with provenance, licensing, and intended experimental role. Benchmark networks
are loaded at runtime from installed solver packages (pandapower, WNTR); no
dataset files are committed to the repository.

Source of truth: `src/inframesh/experiments/benchmark_registry.py`

---

## 1. Electrical Benchmarks

| ID | Name | Source | Version | License | Role | Limitations |
|----|------|--------|---------|---------|------|-------------|
| ieee-14-bus | IEEE 14-bus | pandapower (IEEE test case data) | pandapower 3.5.6 | BSD 3-clause (software); IEEE case data research use | Power network | Small 14-bus; line ratings may be placeholder values |
| ieee-30-bus | IEEE 30-bus | pandapower (IEEE test case data) | pandapower 3.5.6 | BSD 3-clause (software); IEEE case data research use | Power network | Baseline feasibility fixture; uncalibrated; line max_i_ka placeholder |
| ieee-118-bus | IEEE 118-bus | pandapower (IEEE test case data) | pandapower 3.5.6 | BSD 3-clause (software); IEEE case data research use | Power network | Larger 118-bus; longer solver runtime; line rating placeholders |

### Redistribution
- `redistribution_permitted`: unclear for all IEEE cases
- `commercial_use_permitted`: unclear for all IEEE cases
- License review and user approval required before public redistribution or commercial use

---

## 2. Water Benchmarks

| ID | Name | Source | Version | License | Role | Limitations |
|----|------|--------|---------|---------|------|-------------|
| wntr-net3 | WNTR Net3 | US EPA EPANET / WNTR example network | WNTR 1.5.0 | EPANET public domain (EPA); WNTR MIT | Water network | Small 97 nodes, 117 pipes, 2 pumps; uncalibrated fixture |
| wntr-net1 | WNTR Net1 | US EPA EPANET / WNTR example network | WNTR 1.5.0 | EPANET public domain (EPA); WNTR MIT | Water network | Very small (13 junctions); for chlorine decay, limited coupling |
| wntr-net2 | WNTR Net2 | US EPA EPANET / WNTR example network | WNTR 1.5.0 | EPANET public domain (EPA); WNTR MIT | Water network | Small; limited pump/tank configuration |
| wntr-net6 | WNTR Net6 | US EPA EPANET / WNTR example network | WNTR 1.5.0 | EPANET public domain (EPA); WNTR MIT | Water network | Larger (3323 junctions, 61 pumps); slower runtime |
| wntr-ky4 | WNTR KY4 | US EPA EPANET / WNTR example network (Kentucky) | WNTR 1.5.0 | EPANET public domain (EPA); WNTR MIT | Water network | Medium (959 junctions, 2 pumps); multi-pump coupling |

### Redistribution
- `redistribution_permitted`: yes for all WNTR/EPANET cases
- `commercial_use_permitted`: yes for all WNTR/EPANET cases

---

## 3. Registered Benchmark Setups (Experiment Configurations)

Benchmark setups combine a power network, water network, line index, and pump
mappings into a complete experiment configuration. Registered in
`src/inframesh/experiments/power_water/generic_fixtures.py`.

| Setup ID | Power | Water | Line Index | Pump Mapping | Status |
|----------|-------|-------|------------|--------------|--------|
| ieee30-net3 | IEEE 30-bus | WNTR Net3 | 12 | Bus 10 → Pump 335 | Baseline, validated |
| ieee14-net3 | IEEE 14-bus | WNTR Net3 | 7 | Bus 9 → Pump 335 | Validated; meshed, no islanding |
| ieee118-net3 | IEEE 118-bus | WNTR Net3 | 103 | Bus 72 → Pump 335 | Validated; larger runtime |
| ieee30-net1 | IEEE 30-bus | WNTR Net1 | 12 | Bus 10 → Pump nonexistent | Structural validation (missing pump) |
| ieee30-ky4 | IEEE 30-bus | WNTR KY4 | 12 | Bus 10 → Pump ~@Pump-2 | Validated; single pump |
| ieee118-ky4 | IEEE 118-bus | WNTR KY4 | 103 | Bus 72 → Pump ~@Pump-2 | Validated |
| ieee30-ky4-multi | IEEE 30-bus | WNTR KY4 | 12 | Bus 10 → Pump ~@Pump-2; Bus 12 → Pump ~@Pump-1 | Multi-pump, partial outage |

---

## 4. Benchmark Generalization Findings

Documented in `docs/research/benchmark_generalization.md`:

- Coupling mechanism generalizes across IEEE 14/30/118-bus without fixture-specific code.
- Cascade occurrence is topology-dependent: IEEE 30-bus and IEEE 118-bus produce cascades with single-line outage; IEEE 14-bus (meshed) does not.
- Cascade magnitude (when it occurs) is identical (0.6656 water resilience) because water network, pump, and outage timing are the same.

---

## 5. Attribution and Provenance

Each benchmark provenance record includes:
- Stable benchmark ID and human-readable name
- Domain (power/water/transport)
- Original source publisher or package
- Canonical source URL
- Software/package version at adoption
- License and license notes
- Redistribution and commercial use permissions
- Intended experimental role
- Known limitations and assumptions

License review status:
- IEEE cases: unclear redistribution — user approval required before public/commercial use
- WNTR/EPANET cases: redistribution permitted

No benchmark topology is represented as actual local infrastructure (ADR-012).
No benchmark is a calibrated model of any real city (project governance).

---

## 6. Benchmarks Not Integrated

Evaluated but not integrated (documented in benchmark_generalization.md):

- IEEE 300-bus: larger than needed
- WNTR Net2, Net6: integrated as registry entries but not as experiment setups
- SimBench: ODbL/DCL/GFDL — license review pending user approval

---

## 7. Usage

List available benchmarks:
```python
from inframesh.experiments.benchmark_registry import list_benchmarks
for b in list_benchmarks():
    print(b.id, b.domain, b.license)
```

List benchmark setups:
```python
from inframesh.experiments.power_water.generic_fixtures import list_benchmark_setups
print(list_benchmark_setups())
```

Assert license approval before redistribution:
```python
from inframesh.experiments.benchmark_registry import assert_license_approved
assert_license_approved("wntr-net3")  # OK
# assert_license_approved("ieee-30-bus")  # raises PermissionError
```
