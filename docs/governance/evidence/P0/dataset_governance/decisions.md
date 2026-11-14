# P0 Dataset Governance Decisions

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Purpose

Record the exact candidate and selected datasets for the InfraMesh MVP, with license, attribution, format, provenance class, and known limitations. Distinguishes feasibility fixtures (used only to prove software works) from candidate MVP benchmark datasets (to be license-approved before P1). No dataset is claimed as downloaded, imported, or validated in the repository.

## 2. Dataset register

| # | Dataset | Role | Provenance class | Exact name & version | Original source | License of exact data artefact | Attribution requirements | File format | Download location | SHA-256 hash | Known limitations | Intended use | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | pandapower `mv_oberrhein` | Feasibility fixture (power flow proof only) | `benchmark` | pandapower 3.5.6 built-in network `mv_oberrhein` | pandapower library (University of Kassel) | pandapower license (BSD-like, part of library) | Cite pandapower paper (Thurner et al. 2018, DOI 10.1109/TPWRS.2018.2829021) | In-memory pandapower network (built-in) | N/A (built-in fixture) | N/A | German 110 kV benchmark grid; 179 buses; NOT Pune infrastructure | Prove pandapower power flow runs; NOT an MVP input | VERIFIED (fixture tested) |
| 2 | SimBench | Candidate electrical benchmark for MVP | `benchmark` | 13 German benchmark grids; version pending selection | SimBench (TU Berlin / industry partners) | Dataset: ODbL; individual contents: DCL; docs: GFDL — three distinct licenses must be preserved | SimBench attribution per dataset terms | CSV/network files | https://simbench.de/en/download/ | Not downloaded — hash TBD | German grids, NOT Pune; license terms distinct per artefact; exact grid/version TBD | MVP electrical network (candidate, P1 selection) | NOT VERIFIED (not selected/hash not recorded) |
| 3 | WNTR `Net3` | Feasibility fixture (hydraulics proof only) | `benchmark` | Net3.inp (built-in WNTR test network) | WNTR / EPANET (US EPA) | Sample `.inp` file license must be reviewed separately from EPANET software license | EPA/WNTR attribution per data-file terms | `.inp` (EPANET input) | Built into WNTR package: `wntr/library/networks/Net3.inp` | Not computed — hash TBD | Published test network; negative pressures at node 10 (see hydraulic baseline review); NOT Pune water system | Prove WNTR hydraulics run; NOT an MVP input | VERIFIED (fixture tested) |
| 4 | EPANET 2.2 / WNTR test network | Candidate water benchmark for MVP | `benchmark` | Exact test network TBD (candidate: Net3 or another EPANET test net) | US EPA (EPANET) / WNTR | Software: repo states MIT; EPA describes EPANET as public domain. Exact sample `.inp` data-file license to be reviewed separately | EPA/WNTR attribution per data-file terms | `.inp` | https://github.com/USEPA/EPANET2.2 ; https://github.com/USEPA/WNTR | Not downloaded — hash TBD | Sample `.inp` license separate from software license; test networks not Pune | MVP water network (candidate, P1 selection) | NOT VERIFIED (not selected/hash not recorded) |
| 5 | OpenStreetMap | Geographic context (roads, buildings, POIs) | `benchmark` | OSM extract; version/date TBD | OpenStreetMap community | ODbL (attribution + share-alike); tile service terms separate | OSM attribution required; no bulk tile download/offline use from standard tile servers | PBF / extract | https://download.geofabrik.de/asia/india.html (India ~1.6 GB); prefer AOI extract | Not downloaded — hash TBD | Volunteered data, not utility engineering inventory; AOI-bounded extract required; not survey-grade | Geographic base map for MVP scenario; utility topology remains separate | NOT VERIFIED (not downloaded/hash not recorded) |
| 6 | Synthetic facilities/dependencies | Synthetic infrastructure assets | `simulated` / `assumed` | TBD at P1 | InfraMesh model | N/A (self-generated) | N/A | JSON / canonical schema | N/A (generated in code) | N/A | All parameters assumed unless data-supported; sensitivity sweep required | Critical facility demand nodes, dependencies, repair resources (MVP) | NOT VERIFIED (to be defined at P1) |
| 7 | Copernicus DEM (GLO-30) | Elevation context | `benchmark` | GLO-30 (~30 m grid) | Copernicus (EU) | Copernicus terms | Copernicus attribution | Raster grid | https://dataspace.copernicus.eu/.../COP-DEM | Not downloaded | Terrain context only, not survey-grade engineering elevation | Optional elevation context | NOT VERIFIED (optional) |
| 8 | Census Population Finder | Historic demographic context | `benchmark` | 2011 Census PCA | Census India | Census terms | Census attribution | Table | https://www.censusindia.gov.in/... | Not downloaded | 2011 data only — label as historical, not 2026 population | Optional demographic context | NOT VERIFIED (optional) |

## 3. Key governance rules

- **Software license ≠ data licence:** The EPANET/WNTR software license (MIT per repo) does NOT automatically cover bundled sample `.inp` data files. Each data artefact's license must be reviewed separately before use as an MVP input.
- **No real Pune infrastructure:** SimBench is German, EPANET/WNTR test networks are not Pune, OSM is volunteered geographic information. None may be presented as Pune infrastructure (ADR-012).
- **Provenance separation:** Geographic context (OSM), engineering benchmarks (SimBench/EPANET), and synthetic assets are distinct layers (ADR-002).
- **Hashes required before P1:** Every selected dataset must have a recorded SHA-256 hash, version, and download date before import (R-05, R-16).
- **No downloads claimed:** No dataset in this register has been downloaded, imported, or validated in the repository. Fixtures (pandapower built-in, WNTR built-in Net3) were used only in-process for software proof.

## 4. Decisions

| Decision | Value | Rationale |
|---|---|---|
| Power feasibility fixture | pandapower `mv_oberrhein` (built-in) | Available in-process; proves solver without download |
| Water feasibility fixture | WNTR `Net3` (built-in) | Available in-process; proves hydraulics without download |
| MVP electrical benchmark | SimBench (candidate, TBD at P1) | Only published 13-grid benchmark suite; German not Pune |
| MVP water benchmark | EPANET/WNTR test network (candidate, TBD at P1) | Must individually verify `.inp` file license |
| MVP geographic context | OSM AOI extract (candidate, TBD at P1) | ODbL; bounded to area of interest; no tile bulk download |
| Storage for run artefacts | SQLite/file prototype (see ADR-008 decision) | PostGIS unconfirmed; SQLite allowed with migration path |
| Real Pune data | Excluded from MVP | Out of scope per charter; no real utility infrastructure |

## 5. Remaining actions before P1

- Select exact SimBench grid and record version + SHA-256 + license
- Select exact water test network and review `.inp` file license separately
- Download OSM AOI extract and record hash + attribution
- Define synthetic facility/dependency parameters with IDs and provenance
- Record all in `evidence/P0/source_register.csv`
