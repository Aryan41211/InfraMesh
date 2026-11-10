# Data Sources and Technical References

**Audit date:** 2026-11-10. Recheck URLs, releases and licenses at actual adoption. See `references/source_audit.md` for verification depth.

## Geographic context

| Source | Use | Limits | Link |
|---|---|---|---|
| OpenStreetMap | Roads, buildings, public POIs | Volunteered data, not utility engineering inventory; ODbL attribution/share-alike | https://www.openstreetmap.org/copyright |
| OSM Export | Small AOI exploration | Large exports may be rejected; do not bulk-query tiles | https://www.openstreetmap.org/export |
| Geofabrik India | OSM PBF | India extract ~1.6 GB at audit; prefer AOI/region extract | https://download.geofabrik.de/asia/india.html |
| Copernicus DEM | Elevation context | GLO-30 roughly 30 m grid; not survey-grade engineering elevations | https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM |
| Census Population Finder | Historic demographic context | Data shown is 2011 Census PCA, not 2026 population | https://www.censusindia.gov.in/census.website/en/data/population-finder |

## Electricity

| Source | Use | Limits / license | Link |
|---|---|---|---|
| SimBench | 13 benchmark grids/voltage levels and combinations | German benchmark, not Pune. Dataset ODbL; individual contents DCL; docs GFDL. Preserve exact licenses. | https://simbench.de/en/download/ |
| SimBench datasets | Exact network/profile downloads | Pin version, case and hash; record selected grid | https://simbench.de/en/download/datasets/ |
| pandapower docs | Power-flow and related steady-state analysis | Verify current version, license and supported Python at P0; not EMT transient simulation | https://pandapower.readthedocs.io/ |
| pandapower paper | Tool citation | Thurner et al. 2018, DOI | https://doi.org/10.1109/TPWRS.2018.2829021 |

## Water

| Source | Use | Limits / license | Link |
|---|---|---|---|
| EPA EPANET page | Water hydraulic and quality simulation | EPA describes EPANET software as public domain; check exact artefact | https://www.epa.gov/water-research/epanet |
| EPA EPANET 2.2 repo | Source/manual/toolkit | Correct repo is `USEPA/EPANET2.2`; repo states MIT. Old `USEPA/EPANET2` link is 404. | https://github.com/USEPA/EPANET2.2 |
| WNTR docs | Python toolkit compatible with EPANET | Docs identify WNTR 1.5.0 at audit; pin tested version | https://usepa.github.io/WNTR/ |
| WNTR source | Code/release/license | Review exact sample `.inp` license separately | https://github.com/USEPA/WNTR |
| WNTR paper | Research citation | Klise et al. 2017, DOI | https://doi.org/10.1016/j.envsoft.2017.06.022 |

## Transport

| Source | Use | Limits | Link |
|---|---|---|---|
| NetworkX docs | MVP road graph, closures, routing/accessibility | Not traffic flow or congestion simulation | https://networkx.org/documentation/stable/ |
| SUMO docs | Later microscopic/mesoscopic traffic | Defer until demand/network calibration exists; 1.28.0 released 2026-10-08 at audit; recheck | https://sumo.dlr.de/docs/ |
| SUMO repo | Source/releases | Exact build extras can have distinct license components | https://github.com/eclipse-sumo/sumo |

## Standards

| Standard | Use | Notes | Link |
|---|---|---|---|
| CityGML 3.0 Part 1 | Conceptual model for semantic 3D city objects | 20-010 is conceptual model, not full GML encoding | https://docs.ogc.org/is/20-010/20-010.html |
| CityGML 3.0 Part 2 | GML encoding | Official OGC Part 2 GML-encoding document 21-006r2; implementation encoding is distinct from the conceptual model | https://docs.ogc.org/is/21-006r2/21-006r2.html |
| SensorThings API 2.0 | Sensor/observation API | Approved OGC Standard, published 2026-11-04; not in-development | https://docs.ogc.org/is/23-019/23-019.html |
| OGC API Features | Feature service interoperability | Optional; not a mandatory MVP dependency | https://www.ogc.org/standards/ogcapi-features/ |
| CityJSON | JSON encoding related to CityGML 3.0 | Later interoperability option | https://www.cityjson.org/ |

## Reference projects

| Project | Relevance | Limit | Link |
|---|---|---|---|
| Helsinki 3D | Open 3D city model example | Not a cross-sector cascade simulator | https://www.hel.fi/en/decision-making/information-on-helsinki/maps-and-geospatial-data/helsinki-3d |
| CityDigitalTwin (UIHI Lab) | City-scale flood, transport and critical infrastructure framework | Important related work; flood-impact focus; not evidence of InfraMesh novelty | https://github.com/uihilab/CityDigitalTwin |
| Wenzhou underground infrastructure DT | Municipal underground infrastructure O&M | Adjacent area; scope differs | https://doi.org/10.1007/s43503-024-00021-x |

## Corrected/excluded links

- `https://github.com/USEPA/EPANET2` is a 404; use `USEPA/EPANET2.2`.
- Old OSTI WNTR PDF `https://www.osti.gov/servlets/purl/1399510` returned a server error; use DOI and official docs.
- Old CiteSeerX Bruneau PDF returned 403; use DOI `10.1193/1.1623497`.
- DOI `10.1016/j.dte.2025.100040` metadata not verified sufficiently; exclude pending verification.
- BattleDIM access and dataset rights were not verified; do not make it an MVP dependency.
