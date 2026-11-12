# P0 Gate Report

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Report date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Decision

**GO WITH CONDITIONS**

The core simulator stack installs and runs on Python 3.12.10 with no version conflicts. No licensing or compatibility blocker was found for the MVP solver set. Conditions must be resolved before P1:
1. Confirm PostGIS (or adopt SQLite/file prototype per ADR-008 — database decision recorded)
2. Select and license-approve exact power/water benchmark cases with hashes
3. Record dataset hashes in source register
4. Co-simulation spike demonstrates coordination mechanics (physical validation pending P2/P3)

P0 is NOT complete merely because this report exists. Exit requires evidence + user acceptance.

## 2. P0 exit criteria evaluation

| # | Requirement | Evidence file | Verification method | Actual result | Status | Remaining risk |
|---|---|---|---|---|---|---|
| 1 | `source_register.csv` — source, version/date, URL, license, access date, use decision | `evidence/P0/source_register.csv` | File exists; rows complete for all audited sources | 18 sources recorded; 5 not downloaded (hash TBD) | PASS | Exact benchmark grid/water net not yet selected; hashes TBD |
| 2 | `software_compatibility.md` — tested OS, Python, Node, native libs, simulator versions | `evidence/P0/software_compatibility.md` + `reproducibility_lock.md` | All MVP libs installed/imported; pip freeze captured | Python 3.12.10; pandapower 3.5.6; WNTR 1.5.0; NetworkX 3.7; FastAPI 0.162.3; GeoPandas 1.2.0; Shapely 2.2.0; pyproj 3.8.0 | PASS | PostGIS unconfirmed; pytest added; Node not assessed (deferred) |
| 3 | `dataset_governance/decisions.md` — exact candidate power/water cases, hashes, licenses, attribution | `evidence/P0/dataset_governance/decisions.md` | File exists; register distinguishes fixtures vs candidates | Register complete; SimBench/EPANET candidates NOT selected; no hashes recorded | PARTIAL | Exact cases + hashes + `.inp` licence review pending P1 |
| 4 | `mvp_domain_spec.md` — asset classes, units, service definitions, assumptions, excluded physics | `evidence/P0/mvp_domain_spec.md` | File exists; units/temporal/provenance/failure semantics documented | Complete specification drafted | PASS | To be implemented as typed schemas in P1 |
| 5 | `co-simulation_spike.md` — demonstrated coordinator-to-adapter exchange with deterministic time semantics | `evidence/P0/cosimulation_spike.md` + `cosim_spike.py` + `test_cosim_spike.py` | 13/13 pytest tests pass; spike run repeatable | One clock, deterministic ordering, typed I/O, assumed dependency, DAG cycle rejection verified | PASS | Stub adapters (not real solvers); physical validation pending P2/P3 |
| 6 | `security_review.md` — data classification, attack surface, controls | `evidence/P0/security_review.md` | File exists; 12 threats covered with controls | Threat model documented; controls listed; stop conditions defined | PASS | Controls to be implemented incrementally; P9 scan pending |
| 7 | `p0_gate_report.md` — evidence, risks, decision, reviewer acknowledgement | This file | File exists; all criteria evaluated | This report | PASS | Pending user acceptance |

## 3. Simulator compatibility results (summary)

| Library | Version | Experiment | Result |
|---|---|---|---|
| pandapower | 3.5.6 | `experiment_pandapower.py` | PASS — 179-bus power flow converged |
| WNTR / EPANET | 1.5.0 | `experiment_wntr.py` | PASS — Net3 169-step hydraulics |
| NetworkX | 3.7 | `experiment_networkx.py` | PASS — graph/closure/routing |
| FastAPI | 0.162.3 | `experiment_fastapi.py` | PASS — routes via TestClient |
| PostgreSQL/PostGIS | 18.3/13.23 | `experiment_postgres.py` | BLOCKED — PostGIS unconfirmed (auth) |
| Co-simulation spike | custom | `cosim_spike.py` + tests | PASS — 13/13 tests |
| Hydraulic baseline (Net3) | WNTR 1.5.0 | `hydraulic_baseline_review.py` | COMPLETE — 8 sub-atmospheric readings on zero-demand suction node 10 (structural, not a DDA deficit) |

## 4. Dataset and licensing decisions

| Dataset | Role | Status | Decision |
|---|---|---|---|
| pandapower `mv_oberrhein` | Power feasibility fixture | VERIFIED | Used in-process; NOT an MVP input |
| WNTR `Net3` | Water feasibility fixture | VERIFIED | Used in-process; NOT an MVP input |
| SimBench | MVP electrical candidate | NOT VERIFIED | Not selected; grid + hash + licence TBD at P1 |
| EPANET/WNTR test net | MVP water candidate | NOT VERIFIED | Not selected; `.inp` licence review pending |
| OSM | Geographic candidate | NOT VERIFIED | Not downloaded; AOI extract; no tile bulk download |
| Synthetic facilities | MVP synthetic assets | NOT VERIFIED | To be defined at P1 with IDs + provenance |

## 5. Storage decision

**SQLite / file prototype for P1** (see `evidence/P0/database_decision.md`).

Rationale: PostGIS unconfirmed; PostgreSQL 13 is EOL; ADR-008 permits SQLite/file prototype with migration path. PostgreSQL/PostGIS deferred pending credentials and justified need.

## 6. Risks (from risk register, P0-relevant)

| ID | Risk | Severity | Status | Control |
|---|---|---|---|---|
| R-02 | Incompatible solver/native library versions | High | PASS (verified) | Lockfile + clean install |
| R-03 | Inconsistent solver time semantics | High | PARTIAL | Spike demonstrates ordering; real adapters pending |
| R-05 | Dataset license unclear | High | PARTIAL | Register created; exact cases TBD |
| R-07 | Synthetic assumptions as empirical results | Medium | IDENTIFIED | Provenance labels; assumptions explicit |
| R-08 | Unsupported novelty claim | Medium | HYPOTHESIS | Systematic review required pre-paper |

## 7. What is NOT claimed

- No physical model validation (installation tests ≠ validation)
- No benchmark/synthetic network represents Pune infrastructure
- No novelty claim (CityDigitalTwin is a strong comparator; differentiation is hypothesis)
- No real Pune utility dataset included
- No application code, API, frontend, ML, or microservices built

## 8. Recommended P1 entry actions

1. Finalize `dataset_governance/decisions.md` — select SimBench grid + water test net; record versions, hashes, licences
2. Adopt SQLite/file prototype for spatial storage (record migration path)
3. Implement canonical asset/service/dependency schemas (typed, provenance, units)
4. Build DAG validator + cycle rejection
5. Create synthetic mini-network fixtures
6. Implement run manifest with SHA-256 hashing
7. Build independent power/water/road adapters behind stable contracts
8. P2 gate: each adapter passes own validation before coupling

## 9. Reviewer acknowledgement

P0 exit requires user acceptance of this report, the evidence files, and the GO WITH CONDITIONS decision before P1 begins.

**Prepared:** 2026-11-10  
**Decision:** GO WITH CONDITIONS (conditions listed in section 1)
