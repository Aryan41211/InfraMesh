# Canonical Data Model

## Design rules

- Stable InfraMesh IDs are independent of source-native IDs.
- Geometry, topology and service dependencies are separate concepts.
- Every record version has provenance, source lineage and schema version.
- Quantitative values declare units and temporal support.
- Simulation time is distinct from wall-clock time.
- Non-spatial assets are allowed (`geometry = null`).

## Core entities

### Project

`project_id`, name, description, owner, visibility, created_at_utc, updated_at_utc, schema_version.

### Dataset

`dataset_id`, title, publisher, source_url/DOI, source_version/date, downloaded_at_utc, code/data license references, attribution_text, file hashes, provenance class, use restrictions and review status.

### Asset

`asset_id`, project, type/domain, label, optional geometry/geometry type/SRID, status, capacity/unit, provenance, source dataset/native ID, evidence URI, confidence/uncertainty, validity interval and schema version.

Examples: power bus/line/transformer; water junction/pipe/pump/tank/reservoir; road segment/intersection; facility demand node; repair depot/crew resource.

### Port / service interface

`port_id`, `asset_id`, direction (`provides`/`consumes`), service type, nominal value, unit, temporal support, aggregation rule.

### Topology edge

`edge_id`, from/to ports or assets, edge type, impedance/capacity, unit, direction, source and provenance. Domain physical edges are distinct from cross-sector dependencies.

### Dependency edge

`dependency_id`, supplier/consumer port IDs, service type/unit, response function/config, threshold, delay, hysteresis, backup model, provenance, assumption ID, confidence and validity interval.

### Scenario and event

Scenario: ID/version/title, simulation start/end, base time unit, seed, event list, parameters, assumptions, owner and content hash.

Event: ID, scenario ID, event type, target ID, effective simulation time, priority, validated parameters, provenance and optional source event. Never accept executable code or arbitrary expressions.

### Run

`run_id`, project, scenario/version/hash, dataset IDs/hashes, model/schema versions, adapter/solver/coordinator versions, configuration hash, seed, wall-clock start/end, status, error class and artefact manifest.

### State snapshot / metric

Run ID, simulation time, asset/service ID, value, unit, temporal support, metric name, aggregation semantics, quality flags, output provenance (`derived` or `simulated`) and diagnostic reference.

### Repair resource / task

Resource: skill class, quantity, depot/location, shift and capacity. Task: target, repair-duration distribution/assumption, resource requirement, precedence, cost and completion event.

## Provenance and validation

Provenance enum: `observed | benchmark | derived | simulated | assumed`. Validation is separate: `unverified | verified | calibrated | validated_for_scope`. Do not encode `benchmark` as validation state.

## IDs and lineage

- Internal IDs use UUID/ULID or another documented stable scheme.
- Preserve source IDs with namespace and dataset version.
- Transformations record code commit, parameters, input hashes and output hash.
- Coordinates are never a primary key.

## Spatial model

Every geometry has declared SRID. EPSG:4326 is a common source interchange CRS; use a local metric projection for distance/area; EPSG:3857 is display-only. EPSG:32643 is a candidate for Pune AOI, to verify in P0. Geometric line crossings do not prove road connectivity: preserve bridge/tunnel/grade separation in explicit topology.

## Integrity constraints

Foreign keys; uniqueness on source namespace + dataset version + native ID; non-null units for quantitative data; timezone-aware wall-clock values or explicit simulation units; dependency service compatibility; DAG validation; geometry/SRID validation; immutable run inputs and append-only results.

## Storage choice

PostgreSQL/PostGIS is preferred when spatial and relational needs justify it. Do not add a DB before P0 proves the requirement. Use migrations, parameterized queries and tested restore procedures. Store large datasets/results as hash-addressed artefacts with metadata.
