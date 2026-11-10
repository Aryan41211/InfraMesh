# Data Licensing and Attribution Checklist

This is an engineering checklist, not legal advice. Obtain qualified legal review where redistribution, commercial use or conflicting licenses are involved.

## Artefacts must be checked separately

For each source inspect software code, dataset/database as a collection, individual record rights, manuals, maps/tiles/styles/icons/fonts, screenshots and figures. A package license does not automatically cover bundled data.

## Known cautions

### OpenStreetMap

- OSM database is under ODbL with attribution and share-alike obligations for derivative databases.
- Provide visible `© OpenStreetMap contributors` attribution and link to copyright information.
- `tile.openstreetmap.org` has separate usage policy: no bulk downloads/offline archives/prefetch; comply with attribution, request identification, referrer and caching rules.
- MapLibre is a renderer, not a source of tiles or tile rights.

### SimBench

The official page identifies licenses: dataset ODbL; individual database contents Database Contents License; documentation GNU Free Documentation License. Preserve the exact license files for the release and review share-alike effects before redistributing a modified/combined database.

### EPANET and WNTR

EPA describes EPANET software as public domain; the official EPANET 2.2 GitHub repository states MIT. WNTR has its own repository license. Verify the license of each example `.inp` / case-study file independently.

### SUMO

Check exact version/build options. SUMO documentation warns that an “extra” build includes GPL components for certain formats/3D support. Don't assume all components share one license.

### Census, Copernicus and basemaps

Check terms/attribution of the exact product/collection and derivative. Government-hosted does not automatically mean unrestricted redistribution.

## Dataset review record

```text
Dataset ID:
Publisher:
Canonical URL:
Exact version/snapshot:
Download date (UTC):
SHA-256:
Code license:
Database license:
Individual contents rights:
Documentation license:
Attribution text:
Share-alike/notice requirements:
Redistribution permitted? yes/no/unclear
Commercial use permitted? yes/no/unclear
Modifications permitted? yes/no/unclear
Intended code/paper/demo use:
Reviewer and decision date:
```

## Release gate

Do not publish datasets, tile caches, screenshots, figures or bundled samples until rights are checked. If unclear, omit the artefact or link to its original source rather than redistributing it.
