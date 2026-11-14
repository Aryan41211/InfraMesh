# Source Audit and Verification Register

**Audit date:** 2026-11-10. Scope: selected URLs supplied in the earlier InfraMesh pack plus official sources found during this cross-check. Links can change; recheck on actual adoption and paper submission.

## Verification labels

- **Full text reviewed:** substantive PDF/article opened and relevant sections inspected.
- **Metadata/abstract reviewed:** title/authors/DOI/abstract or official metadata checked; full article not confirmed as read.
- **Official docs/repository reviewed:** maintainer/publisher documentation or repository README inspected.
- **Restricted/unverified:** browser/network access failed or evidence was insufficient; this does not prove a target is permanently dead.

## Core papers

| Source | Verification state | Safe conclusion / limitation | Canonical link |
|---|---|---|---|
| Rinaldi et al. (2001) | Metadata/abstract reviewed | Foundational interdependency framework; full text access not claimed. | https://doi.org/10.1109/37.969131 |
| Bruneau et al. (2003) | Metadata/abstract reviewed; prior CiteSeerX PDF returned 403 | Correct citation: *Earthquake Spectra* 19(4), 733–752, DOI 10.1193/1.1623497. Do not claim full text reviewed. | https://doi.org/10.1193/1.1623497 |
| Buldyrev et al. (2010) | Metadata/abstract reviewed | Foundational theoretical network cascade/percolation study; full text not confirmed. | https://www.nature.com/articles/nature08932 |
| Parshani et al. (2010) | Metadata/abstract reviewed | Studies coupling strength and percolation transition order. | https://doi.org/10.1103/PhysRevLett.105.048701 |
| Ouyang (2014) | Full text reviewed, 18-page PDF | Reviews methods and discusses data availability, validation and modelling challenges. Do not claim it mandates a particular co-simulation architecture. | https://doi.org/10.1016/j.ress.2013.06.040 |
| Lehtola et al. (2022) | Full text reviewed, 14-page PDF | City-needs-oriented review of city digital twin technology and lifecycle considerations. | https://doi.org/10.1016/j.jag.2022.102915 |
| Jeddoub et al. (2025; online 2024) | Full text reviewed, 21-page PDF | Authors Jeddoub, Nys, Hajji, Billen; online 15 Oct 2024; issue 31(3), 367–386 (2025). Data-model/database/frontend integration levels. | https://doi.org/10.1080/19475683.2024.2416135 |
| Cheng et al. (2024) | Metadata/article page reviewed | Underground infrastructure O&M twin; adjacent comparator, not proof of novelty. | https://doi.org/10.1007/s43503-024-00021-x |

## Technical papers and software

| Source | Verification state | Correction / limitation | Link |
|---|---|---|---|
| pandapower paper, Thurner et al. (2018) | Full text reviewed, 12-page PDF | Power flow, OPF, state estimation, short circuit and topology tools; not EMT transient simulation. | https://doi.org/10.1109/TPWRS.2018.2829021 |
| SimBench paper (2020) and official dataset page | Metadata/docs reviewed | 13 German-based benchmark grids. Dataset, individual contents and docs have distinct licenses. | https://doi.org/10.3390/en13123290 ; https://simbench.de/en/download/ |
| WNTR paper (Klise et al. 2017) | Metadata/abstract reviewed; full text not confirmed | DOI 10.1016/j.envsoft.2017.06.022. OSTI PDF fetch failed; PMC full text access was restricted. | https://doi.org/10.1016/j.envsoft.2017.06.022 |
| WNTR official docs | Official docs reviewed | Docs identify WNTR 1.5.0 and citation options; recheck before install. | https://usepa.github.io/WNTR/ |
| EPANET 2.2 | EPA page and GitHub README reviewed | Old `USEPA/EPANET2` URL returns 404. Correct repo is `USEPA/EPANET2.2`; repository states MIT, while EPA describes EPANET software as public domain. Check exact data files separately. | https://www.epa.gov/water-research/epanet ; https://github.com/USEPA/EPANET2.2 |
| SUMO paper (2018) | Full text reviewed, 8-page PDF | SUMO microscopic traffic simulation/TraCI paper; actual fidelity still depends on network and demand calibration. | https://doi.org/10.1109/ITSC.2018.8569938 |
| SUMO docs | Official downloads page reviewed | Version 1.28.0 released 8 Oct 2026 at audit time; inspect build extras for license differences. | https://sumo.dlr.de/docs/Downloads.php |

## Spatial, standards and reference projects

| Source | Verification state | Correction / limitation | Link |
|---|---|---|---|
| OSM copyright | Official page reviewed | ODbL attribution/share-alike; separate from tile-service terms. | https://www.openstreetmap.org/copyright |
| OSM tile policy | Official policy reviewed | No tile bulk download/offline use; attribution, request identity/referrer and caching rules apply. | https://operations.osmfoundation.org/policies/tiles/ |
| Geofabrik India | Official download page reviewed | India PBF about 1.6 GB at audit time; not a Pune extract. | https://download.geofabrik.de/asia/india.html |
| CityGML Part 1 | OGC standard reviewed | 20-010 is conceptual model, not Part 2 encoding. | https://docs.ogc.org/is/20-010/20-010.html |
| CityGML Part 2 | Official OGC standard page/document metadata checked in cross-audit | 21-006r2 defines the GML encoding; distinguish this from the Part 1 conceptual model. | https://docs.ogc.org/is/21-006r2/21-006r2.html |
| OGC API Features | Official OGC standard page checked | Optional feature-service interoperability; not an MVP dependency. | https://www.ogc.org/standards/ogcapi-features/ |
| SensorThings API 2.0 | Official OGC standard checked | Approved standard; approval 14 Sep 2026, publication 4 Nov 2026. Earlier “in development” wording was wrong. | https://docs.ogc.org/is/23-019/23-019.html |
| Copernicus DEM | Official product page reviewed | GLO-30 ~30 m grid; terrain context, not survey-grade engineering elevation. | https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM |
| Census Population Finder | Official portal reviewed | Census PCA data is 2011; label as historical. | https://www.censusindia.gov.in/census.website/en/data/population-finder |
| CityDigitalTwin repo | README/license inspected | Existing city-scale flood/transport/critical-infrastructure framework; repository states MIT. Strong comparator. Its cited 2025 preprint was not independently checked here. | https://github.com/uihilab/CityDigitalTwin |
| Wenzhou underground DT | Article metadata/page reviewed | Municipal underground infrastructure O&M, adjacent but different scope. | https://doi.org/10.1007/s43503-024-00021-x |
| Helsinki 3D | Official city page reviewed | Open 3D city data example, not a cascade simulator. | https://www.hel.fi/en/decision-making/information-on-helsinki/maps-and-geospatial-data/helsinki-3d |

## OpenCode references

| Source | Verification state | Meaning | Link |
|---|---|---|---|
| OpenCode permissions | Official docs reviewed | `allow`, `ask`, `deny`; `--auto` auto-approves requests not explicitly denied. Avoid auto mode for repo-changing work. | https://opencode.ai/docs/permissions |
| OpenCode agents | Official docs reviewed | Project agents under `.opencode/agents/`; check exact permission syntax/version. | https://opencode.ai/docs/agents |

## Excluded/unresolved sources

- `https://github.com/USEPA/EPANET2` — verified 404; corrected above.
- `https://www.osti.gov/servlets/purl/1399510` — returned server error; this does not prove permanent removal.
- Prior CiteSeerX Bruneau PDF — 403; use DOI.
- `https://www.battledim.com/` — access/rights unverified; not an MVP dependency.
- `https://doi.org/10.1016/j.dte.2025.100040` — metadata insufficiently verified; excluded from bibliography.
- `https://github.com/USEPA/WNTR/tree/main/examples` — subpath access restricted, not confirmed dead; root repo/docs are accessible.

## Audit limits

This is a selected-source audit, not an exhaustive literature review or legal opinion. Several papers were checked only via metadata/abstract. Dataset selection remains a P0 task; no dataset is claimed as downloaded/validated. Recheck software versions and licenses before public/commercial use.
