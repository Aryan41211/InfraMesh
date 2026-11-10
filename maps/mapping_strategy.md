# Mapping and Real-City Context Strategy

## Goal

Provide geography for a synthetic district and show spatial context. A real basemap does not make the utility network shown on it real or operationally accurate.

## Separate map layers

1. `osm_context` — roads/buildings/POIs from OSM with snapshot and ODbL attribution.
2. `terrain_context` — optional Copernicus DEM with resolution and vertical datum metadata.
3. `benchmark_network` — power/water benchmark; normally shown as a schematic unless authentic geometry exists.
4. `synthetic_assets` — generated facilities/pumps/substations/dependency links; label `SIMULATED`.
5. `derived_accessibility` — model-generated access routes; label estimated.
6. `observed_assets` — future only, requiring source and permission evidence.

Never snap benchmark nodes to OSM assets or assign real utility identities based on visual proximity.

## Real-city AOI

Pune may be used as illustrative geographic context after defining a bounded study polygon, rationale, source snapshot and CRS in P0. The India PBF from Geofabrik was roughly 1.6 GB at audit time; do not download the whole file for a small MVP AOI if a regional/AOI extract suffices.

## Coordinate systems

- EPSG:4326 for source interchange; preserve lon/lat order.
- Metric projected CRS for local distance/area calculations. EPSG:32643 (WGS 84 / UTM 43N) is a candidate for Pune, to confirm AOI suitability in P0.
- EPSG:3857 for web display only, not precise engineering measurement.
- Every geometry has SRID; transformations record library/version/parameters.

## OSM road graph construction

Preserve one-way direction, road class, access restrictions, barriers and turn restrictions. Respect bridges/tunnels and level separation. Geometric crossings are not automatically connected junctions. Keep source object IDs and snapshot date. Travel time derived from assumed speeds is only an accessibility estimate, not congestion/traffic forecasting.

## Renderer and tile source

MapLibre GL JS is a renderer, not a tile provider. Select a commercial/open provider whose terms allow the required usage or self-host OSM-derived tiles/styles under a reviewed license.

Do not prefetch or bulk-download from `tile.openstreetmap.org`, create offline archives from that service, or treat it as a production SLA. The policy requires attribution, correct request identification and caching, and prohibits bulk/offline use. Provider plan, quota, price and attribution must be documented in P0.

## UX and quality

Show persistent attribution, provenance legend, domain/status filters, source/assumption/data-age inspector, keyboard-accessible controls and non-map table alternatives. Do not rely on colour alone. Test geometry validity, CRS, AOI clipping, directional routing, barriers and bridge/tunnel handling.
