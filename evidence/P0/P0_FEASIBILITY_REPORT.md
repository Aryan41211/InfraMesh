# P0 Feasibility & Research Validation Report

**Project:** InfraMesh — City-Scale Critical Infrastructure Digital Twin (simulation-first research testbed)  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Report date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Executive summary

P0 investigated whether InfraMesh can be built from accessible, compatible, licensed inputs. Four simulator libraries were installed and tested in a project-local virtual environment (Python 3.12.10): pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7, FastAPI 0.162.3, plus geospatial libraries GeoPandas 1.2.0, Shapely 2.2.0, pyproj 3.8.0 and psycopg2-binary 2.9.13. All imports and small isolated experiments passed. PostgreSQL 18.3/13.23 servers are installed and running, but PostGIS extension availability could not be confirmed without database credentials (BLOCKED for PostGIS verification).

Research sources were audited via metadata/abstract or official docs per `references/source_audit.md`. No full-text novelty claim is supported yet; CityDigitalTwin (UIHI Lab) is a strong comparator and InfraMesh's differentiation (typed service-port dependencies, isolated-vs-coupled recovery comparison, deterministic coordinator contract) remains a hypothesis pending experiments.

**Overall P0 recommendation: GO with conditions.** The core simulator stack installs and runs on Python 3.12. No licensing or compatibility blocker was found for the MVP solver set. Remaining conditions: confirm PostGIS (or decide SQLite/file prototype per ADR-008), select and license-approve exact power/water benchmark cases, and record dataset hashes before P1.

## 2. Research verification

Sources were audited per `references/source_audit.md` (audit date 2026-11-10). Verification depth is recorded per source; no assumption is presented as verified.

| Source | Verification depth | Safe conclusion / limitation | Canonical link | Status |
|---|---|---|---|---|
| Rinaldi, Peerenboom & Kelly (2001) | Metadata/abstract reviewed | Foundational critical-infrastructure interdependency classification framework; full text access not claimed. | https://doi.org/10.1109/37.969131 | PARTIALLY VERIFIED |
| Bruneau et al. (2003) | Metadata/abstract reviewed; prior PDF 403 | *Earthquake Spectra* 19(4), 733–752; resilience as robustness/rapidity/resourcefulness/redundancy; full text not confirmed. | https://doi.org/10.1193/1.1623497 | PARTIALLY VERIFIED |
| Buldyrev et al. (2010) | Metadata/abstract reviewed | Theoretical cascade/percolation in interdependent abstract networks; motivates coupling experiments, not physical validation of hydraulic/electrical models. | https://www.nature.com/articles/nature08932 | PARTIALLY VERIFIED |
| Parshani et al. (2010) | Metadata/abstract reviewed | Coupling strength and percolation transition order; abstract-network motivation only. | https://doi.org/10.1103/PhysRevLett.105.048701 | PARTIALLY VERIFIED |
| Ouyang (2014) | Full text reviewed (18-page PDF) | Reviews co-simulation methods; highlights data availability/validation challenges; does not mandate one architecture. | https://doi.org/10.1016/j.ress.2013.06.040 | VERIFIED |
| Lehtola et al. (2022) | Full text reviewed (14-page PDF) | City-needs-oriented review of city digital twin technology and lifecycle; supports research-question-first design. | https://doi.org/10.1016/j.jag.2022.102915 | VERIFIED |
| Jeddoub et al. (2025; online 2024) | Full text reviewed (21-page PDF) | Data-model/database/frontend integration levels; OGC standards (CityGML/CityJSON, SensorThings API, OGC API Features). | https://doi.org/10.1080/19475683.2024.2416135 | VERIFIED |
| Cheng et al. (2024) | Metadata/article page reviewed | Underground infrastructure O&M twin; adjacent comparator, not proof of novelty. | https://doi.org/10.1007/s43503-024-00021-x | PARTIALLY VERIFIED |
| pandapower paper Thurner et al. (2018) | Full text reviewed (12-page PDF) | Power flow, OPF, state estimation, short circuit, topology; not EMT transient simulation. | https://doi.org/10.1109/TPWRS.2018.2829021 | VERIFIED |
| SimBench paper (2020) + dataset page | Metadata/docs reviewed | 13 German-based benchmark grids; distinct dataset/content/doc licenses. | https://doi.org/10.3390/en13123290 | PARTIALLY VERIFIED |
| WNTR paper Klise et al. (2017) | Metadata/abstract reviewed; full text not confirmed | DOI 10.1016/j.envsoft.2017.06.022; OSTI PDF fetch failed; PMC restricted. | https://doi.org/10.1016/j.envsoft.2017.06.022 | PARTIALLY VERIFIED |
| EPANET 2.2 | EPA page + GitHub README reviewed | Correct repo `USEPA/EPANET2.2` (old `USEPA/EPANET2` is 404). Repo states MIT; EPA describes EPANET software as public domain; exact data-file license to be checked separately. | https://github.com/USEPA/EPANET2.2 | PARTIALLY VERIFIED |
| SUMO (2018) paper + docs | Full text reviewed (8-page PDF); docs reviewed | Microscopic traffic/TraCI; fidelity depends on network/demand calibration; v1.28.0 released 2026-10-08; build-license review needed. | https://sumo.dlr.de/docs/ | PARTIALLY VERIFIED |
| CityDigitalTwin (UIHI Lab) | README/license inspected | Existing city-scale flood/transport/critical-infrastructure framework (MIT). Strong comparator; cited 2025 preprint not independently checked. | https://github.com/uihilab/CityDigitalTwin | PARTIALLY VERIFIED |
| Wenzhou underground DT | Article metadata/page reviewed | Municipal underground infrastructure O&M; adjacent, different scope. | https://doi.org/10.1007/s43503-024-00021-x | PARTIALLY VERIFIED |
| Helsinki 3D | Official city page reviewed | Open 3D city data example; not a cascade simulator. | https://www.hel.fi/...helsinki-3d | VERIFIED |

**Related projects / existing implementations:** CityDigitalTwin (flood/transport/critical infrastructure), Helsinki 3D (open 3D city model, not a cascade simulator), Wenzhou underground DT (O&M focus). None is a typed, service-port, dependency-aware co-simulation platform with isolated-vs-coupled recovery comparison — but this is a hypothesis, not established novelty.

**InfraMesh's genuine contribution (hypothesis, not yet evidenced):** typed service-port/unit-aware dependencies across engineering solvers; reproducible isolated-vs-coupled recovery comparison under fixed repair constraints; sensitivity/uncertainty for thresholds and backup endurance; tested co-simulation adapter contract and benchmark protocol.

**Not claimed:** novelty, physical validation of benchmark networks as real Pune infrastructure, any result from literature as an InfraMesh finding. Several papers checked only via metadata/abstract are explicitly marked PARTIALLY VERIFIED.

**Inaccessible / unverified sources recorded:** old `USEPA/EPANET2` (404), OSTI WNTR PDF (server error), prior CiteSeerX Bruneau PDF (403), BattleDIM (access/rights unverified — not an MVP dependency), DOI 10.1016/j.dte.2025.100040 (metadata insufficiently verified — excluded).

## 3. Dataset and licensing assessment

Real geographic data, benchmark infrastructure networks, and synthetic assets are kept as separate layers with explicit provenance (ADR-002). No dataset is claimed as downloaded, imported, or validated in the repository.

| Dataset | Intended use | Format | License (per audit) | Suitability | Status |
|---|---|---|---|---|---|
| OpenStreetMap | Roads, buildings, public POIs (geographic context only) | PBF / extract | ODbL (attribution + share-alike); separate tile-service policy — no bulk tile download/offline use | Volunteered data, not utility engineering inventory; AOI extract preferred over full India PBF (~1.6 GB) | PARTIALLY VERIFIED |
| SimBench | Electrical benchmark networks/profiles (13 German grids) | CSV/network files | Dataset ODbL; individual contents DCL; docs GFDL — preserve exact licenses | German benchmark, NOT Pune grid; steady-state/quasi-static only | PARTIALLY VERIFIED |
| EPANET 2.2 / WNTR | Water hydraulic & quality simulation | `.inp` test networks | Software: repo states MIT; EPA describes EPANET as public domain. Exact sample `.inp` file license must be reviewed separately | Test networks, not Pune water system; extended-period hydraulics | PARTIALLY VERIFIED |
| NetworkX (in-process) | Road graph, closures, routing/accessibility | N/A (library) | BSD-like | Static graph only, not traffic simulation | VERIFIED (installed & tested) |
| Copernicus DEM (GLO-30) | Elevation context | ~30 m grid | Copernicus terms | Terrain context, not survey-grade engineering elevation | PARTIALLY VERIFIED |
| Census Population Finder | Historic demographic context | Table | Census terms | 2011 PCA data only — label as historical | PARTIALLY VERIFIED |
| CityDigitalTwin / Wenzhou / Helsinki 3D | Reference comparators | Varies | See source_audit.md | Adjacent work; not MVP inputs | PARTIALLY VERIFIED |

**Key licensing findings:**
- SimBench: dataset ODbL, individual contents DCL, docs GFDL — three distinct licenses must be preserved; record selected grid + version + hash before P1.
- EPANET/WNTR: software license (MIT per repo) is separate from sample `.inp` data-file license — must be reviewed per artefact before use.
- OSM: ODbL attribution/share-alike applies; no standard tile-server bulk download or offline tile use (ADR-011; map tiles from compliant provider or self-hosted).
- No real Pune utility infrastructure dataset is included or planned for MVP (explicitly out of scope per charter).

**Geographic vs utility network separation (enforced):** OSM is volunteered geographic information, not a validated engineering inventory. SimBench is a German electrical benchmark, not Pune's grid. EPANET/WNTR examples are test networks unless independently documented otherwise. Synthetic facilities/dependencies carry `simulated` or `assumed` provenance.

**Status:** PARTIALLY VERIFIED — source URLs and licenses audited, but no dataset downloaded/validated; exact candidate cases and hashes remain a P0 deliverable (`evidence/P0/dataset_governance/decisions.md`).

## 4. Software compatibility matrix

All libraries installed and imported in a project-local virtual environment (`.venv_p0`, not committed). OS: Windows, Python 3.12.10, pip 25.0.1.

| Concern | Candidate (per superplan) | Installed version | Install result | Import result | Notes |
|---|---|---|---|---|---|
| Backend | Python, FastAPI, Pydantic | Python 3.12.10; FastAPI 0.162.3; Pydantic 2.14.3 | OK | OK | httpx deprecation warning on TestClient (minor) |
| Power | pandapower + SimBench | pandapower 3.5.6 | OK | OK | numba optional (disabled warning only); steady-state/quasi-static |
| Water | EPANET 2.2 + WNTR | WNTR 1.5.0 | OK | OK | required `six` as transitive fix; EPANET toolkit bundled |
| Road graph | OSM + NetworkX | NetworkX 3.7 | OK | OK | static graph/accessibility only |
| Spatial | GeoPandas, Shapely, pyproj | GeoPandas 1.2.0; Shapely 2.2.0; pyproj 3.8.0 | OK | OK | CRS/geometry validation required at boundaries |
| Spatial DB | PostgreSQL/PostGIS | PostgreSQL 18.3 & 13.23 servers running; psycopg2-binary 2.9.13 | Driver OK | OK | PostGIS extension NOT confirmed (auth required); BLOCKED |
| Tests | pytest | Not installed | — | — | To be added in P1 |
| UI | React/TS/Vite/MapLibre | Not installed (deferred) | — | — | Deferred per phase gate |

**Version conflicts:** None found among the MVP solver set. numpy 2.4.6, scipy 1.18.1, pandas 2.3.3 all co-installed cleanly with pandapower and WNTR. Python 3.12 is compatible with all candidates (superplan explicitly warns not to assume 3.12 without proof — proof is now recorded).

**Installation risks:** WNTR required manual `six` install (transitive dependency gap). PostGIS unverified due to auth. No native compilation failures observed on Windows.

**Status:** VERIFIED for solver stack; BLOCKED for PostGIS confirmation.

## 5. Simulator compatibility results

All experiments run in `.venv_p0` (project-local, not committed), using only built-in/small fixtures — no large dataset downloads. Exact commands, versions, and outputs recorded below.

### 5.1 pandapower — power flow (EXPERIMENT: `evidence/P0/experiment_pandapower.py`)
- Built-in fixture: `pandapower.networks.mv_oberrhein()` — 179 buses, 181 lines, 2 transformers, 147 loads.
- `pp.runpp(net)` converged: **True**.
- Max bus voltage: 1.0288 pu; min: 0.9756 pu.
- Result tables `res_bus`/`res_line` available with columns `vm_pu`, `va_degree`, `p_mw`, `q_mvar`.
- numba optional (disabled warning only; execution completed in reasonable time).
- **Result: VERIFIED.** pandapower performs steady-state power flow on a benchmark fixture as required for MVP snapshots.

### 5.2 WNTR / EPANET — extended-period hydraulics (EXPERIMENT: `evidence/P0/experiment_wntr.py`)
- Built-in fixture: `wntr/library/networks/Net3.inp` — 92 junctions, 117 pipes, 3 tanks, 2 pumps, 2 reservoirs.
- `WNTRSimulator.run_sim()` completed: **True**.
- Pressure result shape: (169 time steps, 97 nodes); flow result shape: (169, 119 links). The 97 nodes are 92 junctions + 3 tanks + 2 reservoirs.
- WNTR returns SI results regardless of the GPM input units: node pressure is gauge head in **metres** and link flow is **m3/s** (not psi or L/s).
- Min pressure: -0.66 m; max: 93.35 m. The only sub-atmospheric readings are **8 observations on a single zero-demand node** (node 10, the suction side of Pump 10). This is structural pump-suction head, not a demand-driven deficit; it persists under a pressure-dependent-demand (PDD) re-run and is uncalibrated raw-fixture behaviour, not an InfraMesh defect.
- **Result: VERIFIED.** WNTR 1.5.0 runs EPANET-compatible extended-period hydraulics and returns time-indexed pressure/flow outputs.

### 5.3 NetworkX — road graph, closures, routing (EXPERIMENT: `evidence/P0/experiment_networkx.py`)
- Synthetic 5-node/6-edge road graph with length attributes.
- Shortest path and weighted length computed; edge closure (B–C) removed and path recomputed; connectivity checked.
- **Result: VERIFIED.** Static graph algorithms, closures, and route/accessibility estimation work as required for MVP transport domain (not traffic simulation).

### 5.4 FastAPI — API integration (EXPERIMENT: `evidence/P0/experiment_fastapi.py`)
- FastAPI app with `/health` GET and `/run` POST routes; `TestClient` exercised both.
- Responses correct (status 200, expected JSON bodies).
- **Result: VERIFIED.** FastAPI routing and request/response handling work; httpx deprecation warning noted (cosmetic, not a blocker).

### 5.5 PostgreSQL / PostGIS — spatial database (EXPERIMENT: `evidence/P0/experiment_postgres.py`)
- PostgreSQL 18.3 and 13.23 servers installed and running; psycopg2-binary 2.9.13 imports and connects (auth required).
- Direct `psql` version query timed out (server auth/config); PostGIS extension could not be enumerated without credentials.
- **Result: BLOCKED.** Driver + server reachable, but PostGIS extension availability unconfirmed. Per ADR-008, SQLite/file prototype is allowed with migration path; decide at P1 gate.

### Compatibility summary
All MVP solver libraries (pandapower, WNTR, NetworkX, FastAPI, GeoPandas/Shapely/pyproj) install and run on Python 3.12.10 with no version conflicts. The coordinator does not yet exist (P3 deliverable); adapter contracts remain conceptual (cosimulation_design.md) and must be implemented in P2/P3.

## 6. Co-simulation feasibility assessment

Assessed against `architecture/cosimulation_design.md` and ADR-004 (one authoritative clock) and ADR-006 (MVP DAG only). No coordinator code exists yet; this is a design feasibility review, not an implemented spike.

| Requirement | Design position | Feasibility | Evidence |
|---|---|---|---|
| One authoritative simulation clock | Coordinator owns macro-time; ADR-004 rejects SimPy + custom scheduler as competing clocks | Feasible | Design documented; no implementation yet |
| Deterministic event ordering | Versioned order at one timestamp: (1) exogenous, (2) repair/backup, (3) domain solves, (4) dependency evaluation, (5) metric snapshots, (6) persistence; stable tie-breakers | Feasible | Design documented |
| Integer simulation ticks / decimal time | Base unit seconds; scenario time relative to t0; wall-clock separate UTC fields | Feasible | Design documented |
| Domain time semantics | Power: snapshot at macro boundaries; Water: extended-period with internal steps; Road: static graph + closures | Feasible | Adapters must declare snapshot vs interval behaviour |
| Typed dependency semantics | Directed supplier→consumer with service ports, units, response curves, thresholds, delays, backup, hysteresis, provenance | Feasible | Design documented; response functions are assumptions unless data-supported |
| MVP graph is DAG | Topological sort validation; cycles rejected; future cyclic coupling needs bounded algorithm + decision record | Feasible | Design documented; no cycles in MVP |
| Failure propagation & recovery semantics | Service degradation (not automatic physical damage); backup depletion; separate fail/restore thresholds | Feasible | Design documented; assumptions must be explicit |
| Repeatability with fixed seeds | Run manifest pins hashes, versions, settings, seed, event-order semantics; tolerances documented | Feasible | Design documented |
| Unit conversion & validation | value + unit + temporal support; SI-derived units; explicit conversions | Feasible | Design documented |

**Unit/driver note:** pandapower solves steady-state snapshots; WNTR runs extended-period hydraulics with internal hydraulic/reporting steps; NetworkX is static. The coordinator must call each adapter at declared macro boundaries and consume the interval/state each actually computed — adapters must not be assumed to share identical `advance_to(t)` behaviour.

**Not implemented:** coordinator, adapters, dependency evaluator, run manifest hashing. A co-simulation spike (`evidence/P0/co-simulation_spike.md`) is a required P0 exit artifact but not yet produced.

**Status:** PARTIALLY VERIFIED — design is complete and internally consistent; no executable coordinator/adapter exchange demonstrated yet.

## 7. Hardware and performance assessment

Assessed for a practical development configuration; no distributed infrastructure recommended (ADR-003 modular monolith; R-15 scope creep stop condition).

| Item | Assessment | Basis |
|---|---|---|
| CPU | Consumer-grade CPU sufficient for MVP | pandapower power flow on 179-bus network completed in seconds; WNTR Net3 169-step simulation completed quickly; NetworkX trivial |
| Memory | Modest (single-digit GB) expected for MVP | Benchmark networks are small; no large rasters loaded in memory for MVP |
| GPU | Not necessary | No ML, no 3D rendering, no transient EM simulation in MVP; all solvers are CPU-based |
| Expected MVP limitations | Small synthetic district; one electrical benchmark + one water benchmark; static road graph; no traffic simulation; no real-time operation | Per charter MVP scope and ADR-005 domain fidelity |
| CPU-bound calculations | Power flow, hydraulic simulation, graph algorithms, service metrics — all CPU | No GPU-accelerated workloads identified |
| Potential bottlenecks | Extended-period water simulation over long horizons; macro-step sensitivity studies with many replications; large OSM extracts if not bounded to AOI | Mitigate with AOI-bounded extracts, fixed horizons, predeclared replications |

**Performance statement:** No performance benchmark has been run (project_status.md "Not yet done"). The experiments above establish that core solver functionality executes quickly on small fixtures, but no throughput, latency, or scaling numbers are claimed.

**Recommendation:** Single-machine development configuration; Postgres/PostGIS only if relational/spatial needs justify it (SQLite/file prototype allowed per ADR-008). Do not introduce Kafka, Kubernetes, Redis, or microservices.

**Status:** VERIFIED (feasibility of dev config); NOT VERIFIED (no benchmark numbers yet).

## 8. Minimal feasibility experiments performed

All experiments used small built-in fixtures — no large dataset downloads, no global Python modification, project-local `.venv_p0` only.

| Experiment | File | Result | Key output |
|---|---|---|---|
| pandapower power flow | `evidence/P0/experiment_pandapower.py` | PASS | 179-bus mv_oberrhein; converged=True; V 0.976–1.029 pu |
| WNTR/EPANET hydraulics | `evidence/P0/experiment_wntr.py` | PASS | Net3: 92 junctions, 117 pipes; 169 time steps; pressure/flow results |
| NetworkX road graph | `evidence/P0/experiment_networkx.py` | PASS | Shortest path, closure recompute, connectivity |
| FastAPI integration | `evidence/P0/experiment_fastapi.py` | PASS | GET/POST routes via TestClient; httpx deprecation warning only |
| PostgreSQL connectivity | `evidence/P0/experiment_postgres.py` | BLOCKED (PostGIS) | Servers 18.3/13.23 running; driver connects; PostGIS unconfirmed (auth) |

**Co-simulation spike** (`evidence/P0/co-simulation_spike.md`): required P0 exit artifact, not yet produced — coordinator-to-adapter exchange with deterministic time semantics not demonstrated.

**Status:** Four of five experiments PASS; one BLOCKED (PostGIS confirmation); coordinator spike not yet produced.

## 9. Risks and unresolved questions

| Risk | Severity | Status | Required control / next action |
|---|---|---|---|
| PostGIS extension unconfirmed | Medium | BLOCKED | Obtain credentials or confirm SQLite/file prototype per ADR-008 |
| Exact power/water benchmark cases not selected & license-approved | Medium | NOT VERIFIED | Select SimBench grid + EPANET/WNTR test network; record version+hash+license in `dataset_governance/decisions.md` |
| Sample `.inp` file license separate from EPANET software license | Medium | NOT VERIFIED | Review exact data-file license before use |
| Coordinator/adapter exchange not demonstrated | High | NOT VERIFIED | Produce `co-simulation_spike.md` (deterministic coordinator-to-adapter exchange) |
| Dependency strengths/thresholds unsupported | Medium | ASSUMED | Mark all assumed dependencies; sensitivity sweep |
| No performance benchmark run | Low | NOT VERIFIED | Run before P1 gate if timing claims are made |
| Novelty not established | Medium | HYPOTHESIS | Systematic related-work comparison required before paper claims |

**Unresolved questions:**
1. PostGIS vs SQLite/file for spatial storage — needs credentials or ADR-008 decision.
2. Which exact SimBench grid and which EPANET/WNTR test network will be MVP candidates?
3. What is the macro-step policy and numerical tolerance for power/water coupling?
4. What are the dependency response functions (power→pump→water), and are they assumption or data-supported?

**Status:** PARTIALLY VERIFIED — risks identified; several require evidence before P1.

## 10. Go / No-Go recommendation per major component

| Component | Recommendation | Rationale |
|---|---|---|
| Python 3.12 + pandapower | GO | Installed, imported, power flow verified |
| WNTR / EPANET | GO | Installed, imported, hydraulic simulation verified |
| NetworkX road graph | GO | Installed, imported, routing/closure verified |
| FastAPI | GO | Installed, imported, routes verified |
| GeoPandas / Shapely / pyproj | GO | Installed, imported |
| PostgreSQL / PostGIS | BLOCKED | Driver OK; extension unconfirmed (auth). Fall back to SQLite/file prototype (ADR-008) |
| SimBench dataset | CONDITIONAL GO | License audited; exact grid + hash + version must be selected |
| EPANET/WNTR test network | CONDITIONAL GO | Software license audited; sample `.inp` license must be reviewed |
| Coordinator (P3) | NOT YET | Design complete; no implementation |
| OSM geography | CONDITIONAL GO | ODbL audited; AOI-bounded extract; no tile bulk download |
| ML / SUMO / 3D / microservices | DEFERRED | Per charter and phase gates; not P0 |

**Overall P0 recommendation: GO with conditions.** Conditions: resolve PostGIS (or adopt SQLite/file prototype), select and license-approve exact power/water benchmark cases, record dataset hashes, produce co-simulation spike before P1.

## 11. Recommended P1 implementation sequence

1. Finalize dataset governance decisions (`dataset_governance/decisions.md`) — exact SimBench grid, EPANET/WNTR test network, versions, hashes, licenses.
2. Resolve spatial storage: confirm PostGIS or adopt SQLite/file prototype (record decision).
3. Implement canonical asset/service/dependency schemas with provenance + units (P1).
4. Build DAG validator and dependency cycle rejection.
5. Create synthetic mini-network fixtures (small power + water + road).
6. Implement run manifest with hashing.
7. Build independent power adapter (pandapower) behind stable contract.
8. Build independent water adapter (WNTR/EPANET) behind stable contract.
9. Build independent road adapter (NetworkX) behind stable contract.
10. Gate: each adapter passes its own validation before coupling (P2 gate).

## 12. Verified source links and evidence

Full source register with verification depth is in `references/source_audit.md` (audit date 2026-11-10). Key links:

- pandapower: https://pandapower.readthedocs.io/ ; paper DOI 10.1109/TPWRS.2018.2829021
- SimBench: https://simbench.de/en/download/ ; paper DOI 10.3390/en13123290
- EPANET 2.2: https://www.epa.gov/water-research/epanet ; https://github.com/USEPA/EPANET2.2
- WNTR: https://usepa.github.io/WNTR/ ; https://github.com/USEPA/WNTR ; paper DOI 10.1016/j.envsoft.2017.06.022
- NetworkX: https://networkx.org/documentation/stable/
- FastAPI: https://fastapi.tiangolo.com/
- GeoPandas/Shapely/pyproj: official project docs
- PostgreSQL: https://www.postgresql.org/ (18.3, 13.23 installed locally)
- OSM: https://www.openstreetmap.org/copyright (ODbL); tile policy https://operations.osmfoundation.org/policies/tiles/
- CityDigitalTwin comparator: https://github.com/uihilab/CityDigitalTwin

Experiment files: `evidence/P0/experiment_pandapower.py`, `experiment_wntr.py`, `experiment_networkx.py`, `experiment_fastapi.py`, `experiment_postgres.py`.

## 13. Explicit assumptions and limitations

- No dataset is claimed as downloaded, imported, or validated in the repository.
- Benchmark/synthetic networks are NOT Pune infrastructure (ADR-012); this is never implied.
- All dependency response functions (e.g. power fraction → pump availability) are assumptions unless data-supported; marked `assumed` with sensitivity sweep.
- No physical relationships or thresholds silently invented (per co-simulation design rule).
- No ML, live telemetry, microservices, Kafka, Kubernetes, Redis, SUMO, or 3D rendering in scope before phase gate.
- Novelty claims are hypotheses pending systematic related-work review and experiments.
- PostGIS availability unverified due to database authentication; fallback per ADR-008.
- Passing code tests do not prove physical model validity (verification ≠ validation).

**Conclusion:** P0 feasibility evidence supports proceeding to P1, conditional on resolving PostGIS/spatial storage, selecting and license-approving exact benchmark cases, and producing the co-simulation spike. No application code, API, frontend, or ML has been implemented.

