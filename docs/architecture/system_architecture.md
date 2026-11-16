# System Architecture

## Architectural style

Begin as a modular monolith. Add a separate simulation worker only when isolation or long-running jobs require it. Keep external solvers behind adapters; do not introduce microservices prematurely.

## Logical architecture

```text
React + TypeScript UI
       |
FastAPI /api/v1
       |
Application services ---- AuthN/AuthZ ---- Audit events
       |
Project / Scenario / Run services
       |
Simulation coordinator (single time authority)
       |              |              |
Power adapter    Water adapter   Road adapter
pandapower       EPANET/WNTR      NetworkX (MVP)
       \              |             /
            Dependency evaluator
                    |
          Canonical asset/service model
                    |
       SQLite + file-based run artifacts
```

## Module responsibilities

- `domain/`: canonical entities, units, enums and invariants; no FastAPI/solver imports.
- `adapters/power/`: pandapower mapping, solver settings, convergence and electrical outputs.
- `adapters/water/`: EPANET/WNTR mapping, hydraulic time semantics and water outputs.
- `adapters/transport/`: road graph construction, closures, route and accessibility estimates.
- `simulation/`: coordinator, event queue, run state, event ordering and stop conditions.
- `dependencies/`: typed service-port graph, response rules and cascade explanation.
- `scenarios/`: versioned schema, validation and deterministic event generation.
- `recovery/`: repair resources, policies, routing cost and optimizer interface.
- `metrics/`: service ratios, resilience integral, recovery times and disaggregated measures.
- `persistence/`: repositories, migrations, immutable run manifests and artefacts.
- `api/`: request/response validation and application-service delegation only.
- `frontend/`: presentation; no physical solver logic in browser.

## Deployment shape

### Development

One API process; one simulation worker when needed; local versioned input data. SQLite/file storage is adopted per ADR-008; Postgres/PostGIS is deferred pending a demonstrated relational/spatial requirement. Large datasets remain outside Git unless license/size permits.

### Research demo / production-like environment

- API and worker have separate resource limits.
- Worker receives validated immutable input artefacts by ID/hash; it never executes user scripts.
- Logs/results are separate from request metadata.
- Restrict worker network egress where feasible.
- Map tiles come from a compliant provider or self-hosted source, not scraping.

## Run state and failures

`queued → validating → running → succeeded | failed | cancelled`. Preserve failure class and safe diagnostics. A domain non-convergence is not a successful run. If partial results are retained, mark state explicitly as partial/failed according to a documented enum. Retry only transient infrastructure failures; record retries.

## Non-functional constraints

- Deterministic for fixed inputs/seed within declared numerical tolerances.
- Stable IDs and schema versioning.
- Unit and CRS validation at boundaries.
- No arbitrary scenario code execution.
- Job limits, cancellation and structured logs correlated by `run_id`/event ID.
- Reproducible lockfiles, migrations and clean-install tests.

## Deferred

Redis, Kafka, microservices, Kubernetes, event streaming, 3D city rendering, streaming sensors and digital-twin platform integration are deferred until measured needs exist.
