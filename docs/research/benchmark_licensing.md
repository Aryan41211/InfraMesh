# Benchmark Licensing and Provenance Review — InfraMesh

**Status:** Draft — owner/legal review required before public release  
**Date:** 2026-11-17  
**Phase:** W-3 (benchmark licensing and provenance review)

## 1. Objective

Resolve the open P0 benchmark licensing condition: no benchmark power/water case is
license-approved for MVP use. IEEE 30-bus and WNTR Net3 are currently uncalibrated
feasibility fixtures only, and claims of benchmark-validated results are blocked
pending license review.

This document:
1. Completes the benchmark inventory.
2. Documents verified license metadata and explicitly identifies redistribution /
   commercial-use uncertainty.
3. Prepares a recommended MVP benchmark selection.
4. Preserves existing fixtures unchanged.
5. Lists owner decisions required before public release.

No benchmark data is downloaded, redistributed, or published here. No legal
conclusions are offered; unclear terms are flagged for owner/legal review.

## 2. Benchmark inventory

Registered benchmarks (from `src/inframesh/experiments/benchmark_registry.py`):

| Benchmark | Domain | Source | Version | Role |
|-----------|--------|--------|---------|------|
| IEEE 14-bus | power | pandapower (IEEE test case data) | pandapower 3.5.6 | power network |
| IEEE 30-bus | power | pandapower (IEEE test case data) | pandapower 3.5.6 | power network |
| IEEE 118-bus | power | pandapower (IEEE test case data) | pandapower 3.5.6 | power network |
| WNTR Net1 | water | US EPA EPANET / WNTR example network | WNTR 1.5.0 | water network |
| WNTR Net2 | water | US EPA EPANET / WNTR example network | WNTR 1.5.0 | water network |
| WNTR Net3 | water | US EPA EPANET / WNTR example network | WNTR 1.5.0 | water network |
| WNTR Net6 | water | US EPA EPANET / WNTR example network | WNTR 1.5.0 | water network |
| WNTR KY4 | water | US EPA EPANET / WNTR example network (Kentucky) | WNTR 1.5.0 | water network |

No dataset files are committed to the repository. Benchmark networks are loaded at
runtime from installed solver packages (pandapower, WNTR) or from user-supplied
paths.

## 3. License findings

The table below distinguishes **software license** (the solver package) from
**dataset license** (the underlying benchmark network data). These are distinct
rights: a permissive software license does not automatically cover the bundled
data.

### 3.1 Electrical benchmarks (pandapower IEEE test cases)

| Attribute | Finding | Verification basis |
|-----------|---------|-------------------|
| Software (pandapower) | License field not declared in installed package metadata (`importlib.metadata` reports `None`) | Installed package metadata, Python 3.12.10, pandapower 3.5.6 |
| Software (pandapower) | Project documentation identifies pandapower as BSD 3-Clause | `data/data_sources_and_links.md`, `docs/governance/sbom.md` |
| Dataset (IEEE 14/30/118-bus case data) | Redistribution: **unclear**; Commercial use: **unclear** | `experiments/benchmark_registry.py`, `data/data_sources_and_links.md` |
| Dataset (IEEE case data) | Included in pandapower "for research/educational use" | `experiments/benchmark_registry.py` |

**Assessment:** The pandapower *software* license appears to be BSD 3-Clause per
project documentation, but the installed package metadata does not declare a
license, so this is unverified from installed artifacts alone. The IEEE case
*data* redistribution and commercial-use terms are **unclear** — IEEE holds
copyright on the test case data. This benchmark cannot be declared
redistribution-safe without owner/legal review.

### 3.2 Water benchmarks (WNTR / EPANET example networks)

| Attribute | Finding | Verification basis |
|-----------|---------|-------------------|
| Software (WNTR) | Revised BSD | Installed package metadata (`importlib.metadata`) |
| Software (EPANET) | Public domain (EPA) / MIT (repository) | `data/data_sources_and_links.md` |
| Dataset (WNTR .inp example files, incl. Net3) | Review separately; not copied into repo | `data/data_sources_and_links.md`, `experiments/benchmark_registry.py` |

**Assessment:** WNTR software reports "Revised BSD" in installed metadata, which
differs from the "MIT" stated in project documentation. This discrepancy is
unresolved and flagged for review. EPANET software is described by EPA as public
domain. Individual `.inp` example files (Net3, etc.) are loaded at runtime from
the WNTR package and are **not copied into the repository**; their dataset
license should be reviewed separately before redistribution.

### 3.3 SimBench (evaluated, not integrated)

| Attribute | Finding |
|-----------|---------|
| Status | Not integrated — license review pending user approval |
| License | Dataset ODbL; individual contents DCL; documentation GFDL |
| Concern | Share-alike obligations may restrict redistribution of modified databases |

**Assessment:** Deferred pending separate license review and user approval
(`docs/research/benchmark_generalization.md`).

## 4. Redistribution and commercial-use uncertainty (explicitly identified)

The following uncertainties are **not resolved** and must not be presented as
cleared:

- **IEEE case data (14/30/118-bus):** redistribution and commercial-use terms
  unclear. IEEE holds copyright. Cannot be declared redistribution-safe.
- **WNTR software license discrepancy:** installed metadata reports "Revised BSD";
  project documentation states "MIT." Unresolved.
- **WNTR `.inp` example files:** dataset license not reviewed; separate review
  required.
- **SimBench:** ODbL/DCL/GFDL with share-alike obligations; deferred.

## 5. Recommended MVP benchmark selection

Based on technical suitability, reproducibility, provenance, and license clarity,
the recommended MVP benchmark configuration is:

| Role | Recommended benchmark | Rationale |
|------|----------------------|-----------|
| Power | IEEE 30-bus | Already validated solver-backed (power flow converged; voltage 0.9922–1.082 pu); small, well-understood; line-rating placeholder limitation documented |
| Water | WNTR Net3 | Already validated solver-backed (169 timesteps × 97 nodes); 2 pumps enables power→pump→water coupling; smallest network with suitable pump/tank configuration |

**Conditions attached to this recommendation:**
1. IEEE case-data redistribution/commercial-use terms remain unclear — owner/legal
   approval required before public release or benchmark-validated claims.
2. WNTR license discrepancy (Revised BSD vs. MIT) must be resolved.
3. WNTR `.inp` dataset license must be reviewed separately.
4. Results remain "uncalibrated feasibility fixtures, not a model of any real
   city's infrastructure" — no physical-validation claim is implied.

**Not recommended for MVP (at this time):** IEEE 14-bus (no cascade with single-line
outage — meshed alternative path), IEEE 118-bus (longer solver runtime),
WNTR Net1/2/Net6/KY4 (limited pump/tank configurations; KY4 48 h horizon
infeasible under tested solver), SimBench (license review pending).

## 6. Existing fixtures preserved

No existing benchmark fixture, registry entry, or experiment result is modified,
removed, or replaced by this review. IEEE 30-bus, IEEE 14-bus, IEEE 118-bus,
WNTR Net1/Net2/Net3/Net6/KY4 remain registered in
`src/inframesh/experiments/benchmark_registry.py`. Historical results
(including the coupled water resilience 0.6656 for IEEE 30-bus + Net3) are
preserved as evidence.

## 7. Owner decisions required

The following decisions require project-owner input before public release or
benchmark-validated research claims:

| Decision | Options | Notes |
|----------|---------|-------|
| D-1: IEEE case-data redistribution/commercial use | Approve use despite unclear terms; select a different power benchmark; defer public release | Terms unclear; legal review advised |
| D-2: WNTR license discrepancy | Adopt package metadata (Revised BSD); adopt documentation (MIT); obtain clarification from WNTR maintainers | Metadata vs. docs conflict unresolved |
| D-3: WNTR `.inp` dataset license | Review individual `.inp` files; approve; or select a different water benchmark | Separate review required |
| D-4: SimBench integration | Approve license review; remain deferred | ODbL/DCL/GFDL share-alike obligations |

This work package remains **conditionally open** until owner approval is obtained
for decisions D-1 through D-4.

## 8. Reproducibility note

Benchmark networks are loaded at runtime from installed solver packages, not
committed to the repository. Reproduction requires pandapower 3.5.6 and WNTR
1.5.0 installed with the same license terms recorded here. Package versions and
license metadata are recorded in `docs/governance/sbom.md` and
`experiments/benchmark_registry.py`.

---

## 9. Phase 15 Licensing Reassessment

### 9.1 Technical verification separated from legal permissions

Phase 15 independently verified the technical validity of benchmark
comparisons (WP-2 through WP-7). These results must be read together with
the licensing findings above:

| Dimension | Finding | Basis |
|-----------|---------|-------|
| Technical benchmark validity | Verified | IEEE 30-bus power flow converges; Net3 hydraulics verified; coupling verified independently |
| Dataset provenance | Recorded | Benchmark networks loaded from installed solver packages at runtime |
| Permitted internal use | Allowed | Verification use within the project is permitted |
| Permitted publication | **UNCLEAR** | IEEE case-data redistribution terms unresolved |
| Permitted redistribution | **UNCLEAR** | IEEE case-data terms unclear; WNTR .inp dataset license unreviewed |
| Commercial-use restrictions | **UNCLEAR** | IEEE holds copyright on test case data |

**Key distinction:** Technical verification does NOT grant redistribution
rights. Successful benchmark comparison does NOT grant redistribution
rights. These are independent dimensions.

### 9.2 Reassessment of existing decisions D-1 through D-4

| Decision | Phase 14 status | Phase 15 reassessment | Change required? |
|----------|-----------------|----------------------|------------------|
| D-1: IEEE case-data redistribution | Open - terms unclear | Still unclear; technical verification complete but does not resolve licensing | No - owner decision still required |
| D-2: WNTR license discrepancy | Open - Revised BSD vs MIT | Still unresolved; installed metadata vs documentation conflict | No - owner decision still required |
| D-3: WNTR .inp dataset license | Open - separate review required | Still unreviewed; .inp files loaded at runtime, not committed | No - owner decision still required |
| D-4: SimBench integration | Open - deferred | Still deferred; ODbL/DCL/GFDL share-alike obligations | No - owner decision still required |

### 9.3 Real-world data evaluation

No Pune utility calibration data is available or has been acquired.
No claim of physical validation against real infrastructure observations
is made or supported. IEEE 30-bus and WNTR Net3 remain uncalibrated
benchmark fixtures.

Possible lawful data sources were not investigated because:
- No authorized access to operational infrastructure data exists
- No data owner has been identified for engagement
- Privacy and infrastructure-security implications would require review

This remains an owner decision (D-7 in Phase 15).

### 9.4 Publication and redistribution implications

| Activity | Status | Limitation |
|----------|--------|------------|
| Internal research use | Permitted | Verification complete; benchmarks are feasibility fixtures |
| Public source-code release | Conditional | Requires D-1 through D-4 owner approval |
| Research publication | Conditional | Requires D-1 owner approval for IEEE case-data use |
| Benchmark/data release | Not permitted | Benchmark data not committed; redistribution rights unclear |
| Physical infrastructure claims | Not supported | No calibration or empirical validation performed |

### 9.5 Owner decisions (unchanged from Phase 14)

| Decision | Options | Notes |
|----------|---------|-------|
| D-1: IEEE case-data redistribution/commercial use | Approve use despite unclear terms; select different benchmark; defer public release | Terms unclear; legal review advised |
| D-2: WNTR license discrepancy | Adopt package metadata (Revised BSD); adopt documentation (MIT); obtain clarification | Metadata vs. docs conflict unresolved |
| D-3: WNTR .inp dataset license | Review individual .inp files; approve; or select different water benchmark | Separate review required |
| D-4: SimBench integration | Approve license review; remain deferred | ODbL/DCL/GFDL share-alike obligations |
| D-7: Pursue licensed real-world data | Identify data owner; establish data agreement; or decline | No Pune data currently available |

This work package remains **conditionally open** until owner approval is obtained
for decisions D-1 through D-4 and D-7.
