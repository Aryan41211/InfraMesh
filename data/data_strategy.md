# Data Strategy

## Data tiers

1. **Geographic context:** public roads/buildings/land use and elevation, subject to license and quality checks.
2. **Engineering benchmarks:** electricity and water models for solver testing; not local utility truth.
3. **Synthetic assets:** facilities, demand, dependencies, failures and repair resources generated for scenarios.
4. **Observed local data (future only):** requires lawful access, data-owner approval, purpose limitation and security review.

Never merge these tiers into one unlabeled data layer.

## Source acceptance checklist

For each dataset record source owner, canonical URL, title, snapshot/version/region, download date, hash, licenses for code/database/individual records/docs/imagery, attribution and share-alike obligations, schema, CRS, known limitations, transformation commit/parameters/output hash, intended uses, redistribution terms, provenance and validation status.

## Geography vs utility networks

- OSM is volunteered geographic information, not a validated engineering inventory.
- SimBench is a German electrical benchmark, not Pune's grid.
- EPANET/WNTR examples and case studies are test networks unless independently documented otherwise; they are not Pune's water system.
- Synthetic facilities/dependencies carry `simulated` or `assumed` provenance.
- If benchmark networks are displayed on a city basemap, synthetic placement must be explicit in legend, warning and asset inspection panel.

## Spatial quality

Validate CRS, axis order, geometry validity, null geometries and coordinate bounds. Preserve one-way/access/turn restrictions, barriers, bridges, tunnels and grade separation. Geometric line crossing alone does not imply a traversable junction. Record route estimates as approximations, not traffic forecasts.

## Pipeline

`discover → license review → download → checksum → quarantine → schema/geometry validation → transform → quality report → register → import → provenance audit`.

Do not ingest raw downloads directly into live state. Keep immutable raw and reproducibly transformed artefacts separate where license permits.

## Missing and uncertain data

Use explicit null and missingness reason. Never silently replace unknown capacity, dependency strength, demand or repair duration with a “typical” value. Assumptions require stable IDs, ranges/distributions and sensitivity tests.

## Retention/versioning

Keep large raw datasets outside Git by default. Store retrieval instructions and hashes. Every run references immutable dataset versions/hashes. Maintain a data dictionary and changelog.
