# P2 Readiness Audit — Independent Domain Adapters

**Project:** InfraMesh  
**Phase audited:** P2 — Independent domain adapters (power / water / transport)  
**Audit report date:** 2026-11-12  
**Basis:** `roadmap/master_roadmap.md` §P2, `governance/superplan.md` delivery stages,
`governance/project_status.md`, `evidence/P0/p0_gate_report.md`,
`P1_IMPLEMENTATION_REPORT.md` §6, `architecture/system_architecture.md` module map,
`architecture/data_model.md`, `governance/risk_register.md`  
**Verification verdict:** P2 readiness — **CONDITIONAL YES** (same verdict as P1 report §6).  
This verification is an internal consistency check performed by the project
maintainer; it is not an independent external audit unless an external
reviewer has independently confirmed it.

---

## 1. What P2 is (per roadmap and superplan)

**Goal (roadmap §P2):** deliver power, water and road graph adapters independently
behind stable contracts.

**P2 tests (roadmap §P2):** reference cases, expected ranges, solver failure,
time coverage, units, deterministic configuration, no false road intersections.

**P2 gate (roadmap §P2; p0_gate_report §8 item 8):** each adapter passes its own
validation **before coupling** to the coordinator or to other adapters.

**System layer position (superplan §System layers):**

```
Experience (map/scenario/run views)
  → FastAPI application layer
  → simulation coordinator (P3; single time authority)
  → domain adapters (power/water/road)      <-- P2 delivers these
  → dependency evaluator
  → canonical asset/service model           <-- P1 delivers this
  → PostgreSQL/PostGIS + run artefacts
```

P2 adapters sit between the coordinator (P3, not yet built) and the canonical
model (P1, built and tested). They translate solver-native models
(pandapower / WNTR-EPANET / NetworkX) into the canonical `Asset` /
`ServicePort` / `Dependency` contracts and expose solver outputs at macro
boundaries.

---

## 2. Contracts P2 adapters must implement (defined and tested in P1)

From `P1_IMPLEMENTATION_REPORT.md` §6 and `architecture/data_model.md`:

| Contract element | P1 artifact | P2 must map to it |
|---|---|---|
| Stable identity | `domain/ids.py` (`AssetId`, `PortId`, `DependencyId`, `EdgeId`) | Source-native IDs preserved with namespace + dataset version via `from_source()` |
| Asset | `domain/asset.py` (`Asset`, `AssetDomain`, `AssetType`) | pandapower bus/line/transformer/generator/load; WNTR junction/pipe/pump/tank/reservoir; OSM road node/segment |
| Service port | `domain/port.py` (`ServicePort`, `PortDirection`) | power_available / supply_mw / voltage_pu / line_loading_percent; pressure_service_fraction / flow_m3h / tank_level; accessibility_ratio / travel_time_s / road_connected |
| Units | `domain/units.py` (`Dimension`, `Unit`, `Quantity`) | kW/MW/pu/%, kPa/psi/m³/h, s, m; no silent conversion, `convert_to()` explicit |
| Dependency | `domain/dependency.py` (`Dependency`, `DependencyResponse`) | supplier → consumer service port, response function, thresholds/delay/hysteresis/backup, all assumed links labelled `assumed` |
| Graph constraint | `domain/graph.py` (`DependencyGraph`, Kahn topological sort, `CycleError`) | Dependency graph must remain a DAG; cycles rejected |
| Reproducibility | `domain/serialization.py` (`content_hash`, SHA-256) | Adapter config and inputs hash-addressed; identical inputs hash identically |
| Provenance | `domain/provenance.py` | Every imported network element carries `benchmark`/`observed`/`assumed`; never relabel synthetic as observed |

P1 also provides the deterministic synthetic district (`domain/fixtures.py`) as
a reference fixture for adapter development and regression tests.

---

## 3. Gaps — what does not exist yet

| Gap | Evidence | Blocker for P2? |
|---|---|---|
| No `adapters/` package (`adapters/power/`, `adapters/water/`, `adapters/transport/` absent) | `P1_IMPLEMENTATION_REPORT.md` §1; roadmap §P2 | Yes — core P2 deliverable missing |
| No benchmark power/water case selected or license-approved | `evidence/P0/p0_gate_report.md` §2 rows 1-3; §4 (SimBench / EPANET candidates NOT selected) | Yes — open P0 condition; P2 reference cases undefined |
| PostGIS deferred; SQLite/file prototype adopted | `evidence/P0/p0_gate_report.md` §5; ADR-008 | Conditional — prototype acceptable with migration path; PostGIS is deferred, not an unresolved blocker |
| Simulation coordinator (P3) absent; coupling semantics unvalidated | `P1_IMPLEMENTATION_REPORT.md` §5; `governance/project_status.md` §Not yet done | Conditional for P2 gate (adapter self-validation is enough) |
| Novelty not established (related-work review pending) | `P1_IMPLEMENTATION_REPORT.md` §5; risk R-08 | No — research-stage concern |

---

## 4. Risks relevant to P2 (from `governance/risk_register.md`)

- **R-02** Incompatible solver/native library versions — P0 verified pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7 on Python 3.12.10; P2 must pin and clean-install test.
- **R-03** Inconsistent solver time semantics — P0 spike showed ordering with stub adapters; real adapters pending. Coordinator (P3) owns macro-time; P2 adapters must expose steady-state snapshots at declared macro boundaries, never expose internal solver steps as simulation time.
- **R-04** Cyclic dependencies oscillate/hang — enforced by P1 DAG validation; P2 must not introduce cycles; any future cyclic coupling needs a declared bounded convergence algorithm (ADR-006).
- **R-05** Dataset license unclear — SimBench and WNTR test-net candidates not license-reviewed; P0 condition open.
- **R-13** Dependency thresholds/backup assumptions unsupported — P2 adapters must keep all cross-sector links explicit and `assumed`, sensitivity-swept (mvp_domain_spec §6).

---

## 5. Readiness conditions (restated from P1 report §6)

1. **Resolve the open P0 conditions** — select and license-approve exact power/water
   benchmark cases with hashes (SimBench grid candidate; WNTR/EPANET water
   candidate); record in `evidence/P0/dataset_governance/decisions.md`.
2. **P2 adapters map pandapower / WNTR / NetworkX to the canonical**
   `Asset` / `ServicePort` / `Dependency` contracts defined and tested in P1;
   each adapter passes its own validation before coupling (P2 gate).
3. **Maintain ADR-006** — MVP dependency graph stays acyclic; cycle rejection at
   adapter output validation.
4. **Keep solver time encapsulated** — WNTR internal hydraulic steps and
   pandapower snapshots are adapter-internal; simulation macro-time belongs to
   the P3 coordinator (ADR-004).

---

## 6. Verdict

**CONDITIONAL YES.** The contracts P2 depends on are complete, typed, validated
and reproducible (P1 complete, tests across test_domain.py, test_p1_audit.py
and test_serialization.py all passing). Nothing in P1 blocks starting P2 work.
P2 cannot pass its gate until:
(a) the open P0 benchmark/licensing conditions are resolved, and
(b) each adapter passes standalone validation before any coupling.

**P2 adapter development using approved fixtures:** P2 adapter development may
proceed using the approved small synthetic fixtures (`domain/fixtures.py`) as
reference inputs. Benchmark-specific conclusions (e.g. performance numbers,
validation against SimBench or WNTR test networks) remain blocked until exact
benchmark cases are selected and license-approved (open P0 condition).

## 7. Recommended P2 entry sequence

1. Select and license-approve the SimBench power case and a WNTR/EPANET water
   case; record versions, hashes, licences and attribution in
   `evidence/P0/dataset_governance/decisions.md` (closes open P0 condition).
2. Implement `adapters/power/` first: pandapower network → canonical assets and
   service ports, with unit tests covering reference cases, expected ranges,
   solver failure, units and deterministic config.
3. Run the P2 gate: adapter self-validation passes before coupling.
4. Repeat for `adapters/water/` (WNTR/EPANET), then `adapters/transport/`
   (OSM + NetworkX static road graph; no false road intersections — preserve
   bridge/tunnel/grade separation per ADR-007/012).
5. Only then integrate with the P3 coordinator (single simulation clock).

## 8. Evidence index

| Evidence | Location |
|---|---|
| Roadmap P2 definition and gate | `roadmap/master_roadmap.md` §19-23 |
| P0 gate report (adapter conditions, P2 gate item 8) | `evidence/P0/p0_gate_report.md` |
| P0 dataset/licensing status (open condition) | `evidence/P0/p0_gate_report.md` §4 |
| P1 contracts P2 builds on | `P1_IMPLEMENTATION_REPORT.md` §6; `domain/*.py` |
| Architecture module map | `architecture/system_architecture.md` §31-43 |
| Data model design rules | `architecture/data_model.md` |
| P0 exit evidence list | `governance/project_status.md` §46-56 |
| P2-phase risks | `governance/risk_register.md` R-02, R-03, R-04, R-05, R-13 |
