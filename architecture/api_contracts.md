# API Contracts — Draft v1

These are proposed contracts, not implemented endpoints. Validate them in P1.

## Conventions

- Base path is `/api/v1`.
- JSON UTF-8; wall-clock timestamps are ISO 8601 UTC.
- Simulation time is a number plus explicit unit, not a timezone timestamp.
- Paginate collections and bound page sizes.
- Errors contain stable code, safe message and request/correlation ID.
- Never expose stack traces, SQL details, secrets or private file paths.
- AuthN/AuthZ is required before shared/remote deployment.

## Candidate endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/projects` | Create project |
| GET | `/api/v1/projects/{project_id}` | Read project |
| POST | `/api/v1/projects/{project_id}/datasets` | Register dataset metadata |
| GET | `/api/v1/projects/{project_id}/assets` | List/search assets |
| POST | `/api/v1/projects/{project_id}/scenarios` | Create validated scenario |
| GET | `/api/v1/scenarios/{scenario_id}` | Read scenario/version |
| POST | `/api/v1/scenarios/{scenario_id}/runs` | Submit run |
| GET | `/api/v1/runs/{run_id}` | Run status/summary |
| POST | `/api/v1/runs/{run_id}/cancel` | Request cancellation |
| GET | `/api/v1/runs/{run_id}/metrics` | Retrieve metrics |
| GET | `/api/v1/runs/{run_id}/artifacts` | List safe artefacts |

## Illustrative run request

```json
{
  "scenario_version": 1,
  "configuration": {
    "macro_step_seconds": 300,
    "horizon_seconds": 86400,
    "seed": 42
  },
  "model_versions": {"dependency_model": "1.0.0"}
}
```

The exact schema and allowed parameter ranges must be specified in P1/P2. Do not accept arbitrary solver dictionaries without typed validation.

## Illustrative response

```json
{
  "run_id": "run_01...",
  "status": "queued",
  "created_at_utc": "2026-11-10T12:00:00Z",
  "links": {"self": "/api/v1/runs/run_01..."}
}
```

## Error example

```json
{
  "error": {
    "code": "DEPENDENCY_CYCLE",
    "message": "The dependency graph contains a cycle.",
    "request_id": "req_01...",
    "details": [{"path": "dependencies", "issue": "A -> B -> A"}]
  }
}
```

## Security contract

- Enforce object-level authorization for each project/scenario/run/artefact ID.
- Validate type, size, decompression ratio, schema, record count and geometry on ingest.
- Never accept Python/shell code or dynamic module names inside scenarios.
- Use authenticated downloads or short-lived signed URLs for private artefacts.
- Apply request/job quotas, cancellation, timeouts and maximum run horizons.
- Configure restrictive CORS and CSRF protection for cookie auth; redact secrets from logs.
