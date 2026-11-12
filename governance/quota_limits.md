# Quotas and Resource Limits — InfraMesh

**Status:** Plan  
**Purpose:** Define resource limits and quotas for safe local operation.

---

## 1. Backend Resource Limits

| Limit | Value | Rationale |
|---|---|---|
| Max request body size | 10 MB | Prevent payload-based DoS |
| Max concurrent connections | 100 | Local development only |
| Request timeout | 30 seconds | Prevent hanging requests |
| Simulation horizon max | 86400 seconds (1 day) | Prevent runaway simulations |
| Macro-step minimum | 1 second | Prevent excessive event volume |
| Events per run max | 100,000 | Prevent memory exhaustion |

---

## 2. Frontend Resource Limits

| Limit | Value | Rationale |
|---|---|---|
| Max assets displayed | 10,000 | Prevent UI freezing |
| Map markers max | 5,000 | Prevent map performance issues |
| Scenario events max | 1,000 | Prevent scenario bloat |

---

## 3. Simulation Resource Limits

| Limit | Value | Rationale |
|---|---|---|
| Max adapters per coordinator | 10 | Prevent adapter overload |
| Max dependencies per run | 1,000 | Prevent dependency graph explosion |
| Macro-step duration min | 1 second | Prevent excessive stepping |
| Simulation runtime max | 3600 seconds (1 hour) | Prevent runaway simulations |

---

## 4. Enforcement

Resource limits are enforced at:
- **API layer:** Request body size, concurrent connections (FastAPI middleware)
- **Adapter layer:** Dependency count, adapter count
- **Coordinator layer:** Event count, simulation runtime, macro-step validation
- **Frontend layer:** Asset list pagination, marker clustering

Violations return HTTP 413 (payload too large), 422 (validation error), or
507 (insufficient storage) with descriptive messages.

---

## 5. Configuration

Limits are configurable via environment variables:

| Variable | Default | Description |
|---|---|---|
| `INFRAMESH_MAX_REQUEST_SIZE` | 10485760 | Max request body size (bytes) |
| `INFRAMESH_MAX_CONNECTIONS` | 100 | Max concurrent connections |
| `INFRAMESH_MAX_HORIZON` | 86400 | Max simulation horizon (seconds) |
| `INFRAMESH_MAX_EVENTS` | 100000 | Max events per simulation |
