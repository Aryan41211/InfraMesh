# P0 Security Review

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Scope

Security boundary for the MVP simulation-first research testbed. Covers file uploads, malicious archives, path traversal, code execution, authentication, authorization, secrets, logging, dependency vulnerabilities, and resource exhaustion. No real SCADA/OT integration; no control actions; no sensitive utility topology disclosure (per charter and agents.md).

## 2. Data classification

| Classification | Examples | Handling |
|---|---|---|
| Public | Research papers, documentation, OSM data (ODbL), benchmark network metadata | Free sharing with attribution |
| Internal | Run manifests, scenario configs, synthetic asset definitions, source register | Repository-bound; no external publication without review |
| Restricted | (none in MVP) Real Pune utility data, exact critical-asset locations, capacities, vulnerabilities | EXCLUDED from MVP; stop condition if proposed |

## 3. Threat coverage

| ID | Threat | Asset | Control / evidence |
|---|---|---|---|
| S-01 | Malicious file upload (scenario, network, GIS) | Input pipeline | Strict JSON/schema validation; no arbitrary code execution; allow-listed extensions only (.json, .csv, .inp) |
| S-02 | Malicious archive (zip slip, path traversal) | Dataset import | No archive extraction in MVP; file-by-file validation; output path canonicalisation and containment check |
| S-03 | Path traversal | File reads/writes | Canonicalise and validate all file paths against a base directory; reject `..` and absolute paths |
| S-04 | Code execution via scenario scripts | Scenario engine | No user-supplied script execution; scenarios are declarative data only |
| S-05 | Authentication gap | API / simulation worker | AuthN/AuthZ stubbed in MVP; audit events logged; strong auth required before P7 UI gate |
| S-06 | Authorization gap (run/cross-project access) | Run service | Cross-project authorization checked at gate; run results scoped by run_id |
| S-07 | Secrets in code/logs/exports | All components | No `.env`, credentials, or keys committed; `.env.example` placeholder only; secrets never logged |
| S-08 | Dependency vulnerability | Supply chain | Pinned requirements (`requirements-p0.txt`); dependency/license scan required at P9 gate; no unverified packages |
| S-09 | Resource exhaustion (DoS) | Simulation worker | Job limits, cancellation, timeouts; worker receives immutable input by ID/hash; no user script execution |
| S-10 | Sensitive infrastructure exposure | Outputs / maps | Synthetic/generalized assets only; no exact real utility locations; provenance labels; release review (ADR-013) |
| S-11 | Stale solver output presented as current | Adapter boundary | Adapters must not return stale outputs; `AdapterResult` records actual covered interval; rejected if stale |
| S-12 | Broken authorization at API boundary | API layer | Request/response validation; delegation to application services only |

## 4. Controls

- **Input validation:** All scenario/network/GIS inputs validated against declared schemas before solver use.
- **No executable code:** Scenarios are declarative; no `eval`, `exec`, or user script paths.
- **Immutable artefacts:** Run inputs/results are immutable and hash-addressed (SHA-256).
- **Logging:** Structured logs correlated by `run_id`/event ID; success/failure class preserved; no secrets in logs.
- **Worker isolation:** Simulation worker receives validated immutable inputs by ID/hash; network egress restricted where feasible.
- **Run state machine:** `queued → validating → running → succeeded | failed | cancelled`; failure class and safe diagnostics preserved.
- **Dependency scan:** Pinned lockfile; license scan at P9; no critical/high unresolved blockers at release.

## 5. Stop conditions (risk register)

Pause if:
- Source licensing cannot be established (R-05)
- Simulation timing/units are unresolved (R-03)
- Sensitive real infrastructure data is proposed (R-12)
- Solver non-convergence is unexplained
- A critical security flaw exists (S-01 to S-12)

## 6. Status

**DRAFT** — Threat model documented for MVP. Controls to be implemented incrementally; P9 gate requires dependency/license scan and SBOM. No secrets, credentials, or `.env` files are present or committed.
