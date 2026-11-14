# P1 Hardening Report — Canonical Infrastructure Model

**Project:** InfraMesh — City-Scale Critical Infrastructure Digital Twin  
**Phase:** P1 — Canonical model and fixtures (hardened)  
**Report date:** 2026-11-12  
**Status:** FINAL (pending user acceptance)

---

## 1. Findings addressed

This hardening sprint addressed all findings and priorities from the P1/P2
implementation audit plus the nine hardening priorities:

| Priority | Finding/Issue | Status | Resolution |
|----------|--------------|--------|------------|
| P1 | F-1: Fixture scope overstated (transport 3 nodes/2 segments vs code 2/1; 2 power loads vs 1; road-closure dependency claim not implemented) | RESOLVED | `domain/fixtures.py` docstring aligned with code; `P1_IMPLEMENTATION_REPORT.md` §2.10/§3/§4/§7/Appendix A updated; exact-count assertions added to `tests/test_p1_audit.py`; road-closure claim removed; road accessibility documented as future P5/P6 concern |
| P1 | Fixture provenance was SIMULATED for input fixtures | RESOLVED | Changed all fixture asset provenance to SYNTHETIC (new enum value); input fixtures distinguished from model outputs |
| P2 | F-2: Pack manifest stale | RESOLVED | `pack_manifest.json` regenerated (revision 2026-11-12, 41 entries) with SHA-256 hashes over LF-normalized content |
| P2 | F-3: P2 adapters absent | EXPECTED (not a defect) | No change; P2 adapters remain deferred to P2 phase |
| P4 | No distinction between synthetic input fixtures and simulated model outputs | RESOLVED | Added `SYNTHETIC = "synthetic"` to `Provenance` enum; `simulated` reserved for model outputs |
| P2 | Content hashing used blanket suffix-based exclusions | RESOLVED | Replaced with explicit per-domain exclusion sets; added `model_hash`, `scenario_hash`, `run_hash`, `result_hash`; `schema_version` included in `model_hash` |
| P2 | NaN/infinite values not rejected | RESOLVED | `Quantity.__post_init__` rejects NaN/infinite; serialization rejects them with clear error messages |
| P3 | Unrestricted arbitrary properties bypass domain validation | RESOLVED | Added `PropertySchema` with required/prohibited/typed properties for all 14 asset types; undeclared property keys rejected; type mismatches rejected |
| P5 | No offset unit rejection, gauge/absolute conflation, power/energy conflation, flow/volume conflation, temporal mismatch checks | RESOLVED | Added `ENERGY` and `VOLUME` dimensions; `offset` field with explicit rejection; `is_gauge` flag preventing gauge/absolute mixing; temporal support mismatch rejected in `Quantity.__add__`; per-unit (pu) documented as dimensionless ratio |
| P6 | No dependency port ownership/direction/service-type validation | RESOLVED | Added `Dependency.validate(ports)` checking port ownership, port direction (provides/consumes), service type compatibility, unit compatibility with both ports; `backup_endurance_hours >= 0` validation; zero-hysteresis boundary (restore == fail) allowed |
| P7 | `Asset.properties` mutable dict bypasses validation | RESOLVED | `Asset.properties` frozen into `MappingProxyType` after validation; serialization handles `MappingProxyType` |
| P9 | PostGIS presented as unresolved blocker | RESOLVED | Described as deferred (SQLite/file prototype adopted per ADR-008) in `governance/project_status.md` and `governance/audit/p2_readiness.md` |
| P9 | Audit described as independent | RESOLVED | Described as internal verification pass in all audit reports and governance docs |

---

## 2. Files modified

| File | Change type | Summary |
|------|-------------|---------|
| `domain/provenance.py` | Modified | Added `SYNTHETIC` provenance value; documented synthetic vs simulated distinction |
| `domain/fixtures.py` | Modified | Fixed docstring counts (1 load, 2 nodes/1 segment); removed road-closure claim; added road accessibility note; changed all provenance to SYNTHETIC |
| `P1_IMPLEMENTATION_REPORT.md` | Modified | §2.10/§3/§4/§7/Appendix A aligned with corrected fixture; test counts updated to 32; F-1 marked resolved |
| `P1P2_IMPLEMENTATION_AUDIT_REPORT.md` | Modified | §3.10 aligned with corrected fixture; audit described as internal verification |
| `governance/audit/p1_verification.md` | Modified | F-1/F-2 marked resolved; audit described as internal verification |
| `governance/audit/p2_readiness.md` | Modified | PostGIS described as deferred; audit described as internal verification; P2 fixture use clarified |
| `governance/project_status.md` | Modified | PostGIS described as deferred; test counts updated; hardening summary |
| `domain/serialization.py` | Rewritten | model_hash/scenario_hash/run_hash/result_hash; explicit exclusion sets; NaN/infinite rejection; MappingProxyType support |
| `domain/units.py` | Rewritten | ENERGY/VOLUME dimensions; offset rejection; is_gauge flag; temporal support checks; NaN/infinite in Quantity |
| `domain/asset.py` | Modified | PropertySchema class; _PROPERTY_SCHEMAS for all 14 asset types; Asset.__post_init__ validates properties; properties frozen to MappingProxyType |
| `domain/dependency.py` | Modified | Dependency.validate(ports) method; backup_endurance_hours >= 0; port ownership/direction/service-type/unit validation |
| `tests/test_domain.py` | Modified | test_provenance_choices expects 6 values |
| `tests/test_p1_audit.py` | Modified | Exact-count assertions; provenance assertions; no road-closure dependency check |
| `tests/test_serialization.py` | Created | 61 tests: serialization, units, dependency invariants, immutability, property-based (hypothesis), cross-process stability |

---

## 3. Architectural changes

### 3.1 Provenance model (Priority 4)
Added `SYNTHETIC = "synthetic"` to the `Provenance` enum (now 6 values:
observed, benchmark, derived, simulated, synthetic, assumed).
- `synthetic`: generated input fixtures (e.g. synthetic district)
- `simulated`: model outputs from running the simulator/scenario generator
- `observed | benchmark | derived | assumed`: retained unchanged

### 3.2 Content hashing (Priority 2)
Replaced blanket suffix-based field exclusion with four explicit
hash domains:

| Hash function | Excludes | Includes schema_version | Use case |
|--------------|----------|------------------------|----------|
| `model_hash()` | id, created_at, updated_at | **Yes** | Model content identity; schema changes produce different hash |
| `content_hash()` | id, created_at, updated_at, schema_version | No (legacy) | Backward-compatible content hash |
| `scenario_hash()` | created_at, updated_at | N/A | Scenario configuration |
| `run_hash()` | run_id, wall-clock times, status, error_class, artefact_manifest | N/A | Run configuration (reproducible across executions) |
| `result_hash()` | run_id, computed_at, wall_clock | N/A | Simulation results |

NaN and infinite float values are rejected at both `Quantity` construction
and serialization time with clear `ValueError` messages.

### 3.3 Typed property schemas (Priority 3)
Added `PropertySchema` (required/prohibited/typed property declarations)
for all 14 asset types. `Asset.__post_init__` validates properties:
- Required keys must be present
- Prohibited keys must be absent
- Values must match declared types
- Undeclared keys are rejected (no unrestricted arbitrary properties)
- Empty properties dict accepted for all types

### 3.4 Units hardening (Priority 5)
- Added `ENERGY` (kWh) and `VOLUME` (m³) dimensions, distinct from POWER and FLOW
- Added `offset` field to `Unit`; offset units (e.g. Celsius) explicitly rejected
- Added `is_gauge` flag; gauge and absolute pressure units incompatible
- `Quantity.__add__`/`__sub__` reject mismatched temporal support
- `Quantity.__post_init__` rejects NaN/infinite values
- Per-unit (pu) documented as dimensionless ratio with no dimensional meaning beyond base-value reference

### 3.5 Dependency invariants (Priority 6)
Added `Dependency.validate(ports)` checking:
- Supplier port ownership (port belongs to supplier asset)
- Consumer port ownership (port belongs to consumer asset)
- Port direction (supplier=provides, consumer=consumes)
- Service type compatibility (both ports and dependency agree)
- Unit dimensional compatibility (dependency unit compatible with both port units)
- `backup_endurance_hours >= 0`
- Hysteresis boundary: restore == fail allowed (zero band), restore < fail rejected

### 3.6 Immutability (Priority 7)
- `Asset.properties` frozen into `MappingProxyType` after validation
- All domain entities remain frozen dataclasses (Asset, ServicePort, Dependency, Quantity, Unit, TopologyNode, TopologyEdge)
- Serialization handles `MappingProxyType` via `collections.abc.Mapping`

---

## 4. Hash design and reproducibility evidence

### 4.1 Hash determinism
All hash functions produce identical output for identical inputs regardless
of object construction order. Verified by:
- `test_model_hash_deterministic_across_builds` (property-based, 200 examples)
- `test_cross_process_hash_stability` (same hash in separate Python process)
- `test_synthetic_district_content_hash_stable` (fixture bundle hash stable across rebuilds)

### 4.2 Schema version semantics
- `model_hash()` includes `schema_version`: two assets differing only in
  `schema_version` produce different model hashes
- `content_hash()` (legacy) excludes `schema_version`: backward-compatible
  content hash unaffected by schema version changes

### 4.3 Reproducibility evidence
```
Command: python -m pytest tests/ -q
Result:  93 passed in ~8 seconds

Cross-process stability: model_hash('asset:test-cross-process-123',
  POWER, BUS, 'bus x') identical in-process and in subprocess.

Fixture hash: build_synthetic_district().content_hash identical across
two independent builds (64-char hex SHA-256).
```

### 4.4 Migration implications
- Existing `content_hash()` values remain valid (backward-compatible
  exclusion set)
- New `model_hash()` values will differ from `content_hash()` when
  `schema_version` differs; consumers should migrate to `model_hash()` for
  model identity checks
- `pack_manifest.json` regenerated with SHA-256 over LF-normalized
  content (matches `core.autocrlf=true` git storage)

---

## 5. Unit and dependency validation results

### 5.1 Unit validation (all passing)
| Test | Description |
|------|-------------|
| Offset unit rejected | Celsius (offset=273.15) raises ValueError on to_base() |
| Gauge vs absolute incompatible | psig + kPa rejected; psig→kPa conversion rejected |
| Same-basis gauge compatible | psig and kPa_g compatible |
| Power vs energy incompatible | kW + kWh rejected; kW→kWh conversion rejected |
| Flow vs volume incompatible | m3/h + m3 rejected; m3/h→m3 conversion rejected |
| Temporal mismatch rejected | instantaneous + interval_total rejected |
| Same-basis addable | instantaneous + instantaneous = 150 kW |
| Per-unit dimensionless | pu is DIMENSIONLESS, to_base=1.0, converts to unitless |
| kW→MW conversion | 2000 kW → 2 MW |
| PSI→kPa conversion | 14.5038 psi → ~100 kPa |
| Property-based conversions | 200 hypothesis examples: MW→kW→MW round-trip |
| Property-based compatibility | 200 hypothesis examples: kPa/PSI compatible, kPa/kW rejected |

### 5.2 Dependency validation (all passing)
| Test | Description |
|------|-------------|
| Valid ports | validate() passes with correct ownership/direction/service type |
| Wrong supplier asset | Rejected with "belongs to asset" |
| Wrong consumer asset | Rejected with "belongs to asset" |
| Wrong supplier direction | CONSUMES on supplier port rejected |
| Wrong consumer direction | PROVIDES on consumer port rejected |
| Service type mismatch | Dependency service_type not matching ports rejected |
| Unit incompatible with port | Dependency unit kPa vs port unit kW rejected |
| Negative backup endurance | backup_endurance_hours=-1 rejected |
| Zero hysteresis boundary | restore == fail (0.3 == 0.3) allowed |
| Missing port | Port not in registry rejected |

---

## 6. Test results and coverage

### 6.1 Test inventory

| Suite | File | Tests | Status |
|-------|------|-------|--------|
| P1 domain tests | `tests/test_domain.py` | 22 | Passed |
| P1 audit verification | `tests/test_p1_audit.py` | 10 | Passed |
| Serialization & hardening | `tests/test_serialization.py` | 61 | Passed |
| **Total** | | **93** | **All passed** |

### 6.2 Coverage statement
Test coverage is reported honestly: the 93 tests cover the P1 canonical
domain model (IDs, provenance, units, assets, service ports, topology,
dependencies, DAG validation, serialization, fixtures), property schema
validation, dependency invariants, immutability, and serialization edge
cases. **Coverage is not claimed to be complete.** Areas not covered by
tests include:
- `domain/graph.py` cycle-finding edge cases (beyond simple 3-node cycle)
- `domain/topology.py` incident_edges and edge lookups
- Serialization of deeply nested structures beyond one level
- Cross-domain property schema combinations not explicitly enumerated

Property-based tests (hypothesis) provide statistical coverage for unit
conversion and hash determinism but do not replace exhaustive testing.

### 6.3 Test quality
- Property-based tests: 3 (hash determinism, quantity round-trip, pressure compatibility)
- Boundary tests: hysteresis zero boundary, temporal support mismatch
- Negative tests: NaN/infinite, undeclared properties, wrong types, incompatible units, wrong port ownership/direction
- Deterministic cross-process test: hash stability in subprocess
- All tests are adapter-independent domain tests (no FastAPI, pandapower, WNTR, NetworkX)

---

## 7. Remaining limitations

- No real power/water benchmark cases selected or license-approved (P0
  condition still open; see `evidence/P0/dataset_governance/decisions.md`)
- PostGIS deferred; SQLite/file prototype adopted per ADR-008
- Domain adapters (power/water/road) not yet implemented (P2)
- Simulation coordinator not yet implemented (P3)
- No physical co-simulation or coupling semantics validated (P3)
- No performance benchmarks run
- Novelty not established (hypothesis pending related-work review)
- Test coverage not complete (see §6.2)
- No physical accuracy claims; calibration requires observed data (out of MVP scope)
- No real Pune utility infrastructure dataset included (ADR-012/013)

---

## 8. Updated P2 entry decision

**P2 readiness: CONDITIONAL YES.**

The P1 canonical model contracts are complete, typed, validated, and
reproducible. Nothing in P1 blocks starting P2 work.

### Conditions before P2 gate:

1. **Resolve open P0 conditions:** Select and license-approve exact power/water
   benchmark cases with hashes (SimBench grid candidate; WNTR/EPANET water
   candidate); record in
   `evidence/P0/dataset_governance/decisions.md`.

2. **P2 adapters map pandapopper/WNTR/NetworkX to canonical contracts:**
   Each adapter passes its own standalone validation **before coupling**
   (P2 gate per `roadmap/master_roadmap.md` §P2).

3. **P2 adapter development may use approved small fixtures:**
   `domain/fixtures.py` provides deterministic synthetic inputs for adapter
   development and regression testing. Benchmark-specific conclusions remain
   blocked until license approval.

4. **Maintain ADR-006:** MVP dependency graph stays acyclic; cycle rejection
   at adapter output validation.

5. **Keep solver time encapsulated:** WNTR internal hydraulic steps and
   pandapower snapshots are adapter-internal; simulation macro-time belongs
   to the P3 coordinator (ADR-004).

### Recommended P2 entry sequence:
1. Select and license-approve SimBench power case + WNTR/EPANET water case
2. Implement `adapters/power/` with reference-case tests
3. Run P2 gate (adapter self-validation before coupling)
4. Repeat for `adapters/water/`, then `adapters/transport/`
5. Integrate with P3 coordinator only after all adapters pass their gates

**Do not implement domain adapters during this hardening sprint.** P2
implementation begins only after user acceptance of this hardening report
and resolution of the open P0 conditions.

---

## 9. Git and execution status

- Branch: `main` only (no feature/dev/bugfix branches)
- All commits pushed to `origin/main`; `HEAD == origin/main`
- Conventional Commits used for all 14 hardening commits
- No force-push, no history rewriting, no destructive resets
- No secrets, credentials, `.env`, virtual environments, or generated noise committed
- All existing P0/P1 evidence preserved

### Commit trail (14 commits):
1. `dfe79e2` feat(provenance): add SYNTHETIC provenance value
2. `133d187` fix(fixtures): correct F-1 fixture composition and provenance
3. `9cb9551` docs(report): resolve F-1 fixture composition in reports
4. `cb73a1d` feat(serialization): implement model/scenario/run/result hashes
5. `1c77703` feat(asset): add typed domain-specific property schemas
6. `48a180e` feat(units): harden engineering units
7. `6ecc76e` feat(dependency): add port ownership/direction/service-type validation
8. `2770e42` feat(immutability): freeze Asset.properties into MappingProxyType
9. `75182fe` docs(governance): reconcile P0/P2 docs after P1 hardening
10. `952a900` docs(report): add P1/P2 implementation audit report
11. `228a6e7` docs(status): mark P1 complete, next phase P2 pending acceptance
12. `9446a03` build(manifest): regenerate pack_manifest
13. `4e7ffb3` docs(audit): record P1/P2 audit in corrections log
14. `aa05dcd` docs(report): add P1 audit findings appendix
15. `8c5c685` docs(audit): add audit summary
16. `f59c7af` docs(audit): add audit evidence record
17. `8227839` docs(audit): add P2 readiness gap analysis
18. `ac6f203` docs(audit): add P1 claim-by-claim verification report
19. `c9505db` test(domain): add P1 audit verification tests

---

## 10. Next task

**User acceptance of this P1 hardening report**, followed by P2 entry:
select and license-approve the SimBench power grid and a WNTR/EPANET water
test net, record versions/hashes/licences in
`evidence/P0/dataset_governance/decisions.md`, then implement
`adapters/power/` behind the canonical `Asset`/`ServicePort`/`Dependency`
contracts, passing the P2 gate (adapter self-validation before coupling).

**Stop after hardening — domain adapters are not implemented in this sprint.**
