# Security, Safety and Privacy Plan

## Objective

Protect users, data, compute and the public. MVP must not connect to operational technology (OT), SCADA, PLCs, utility control systems or live emergency operations.

## Data classification

| Class | Examples | Handling |
|---|---|---|
| Public | Standards, public OSM extracts, published benchmarks | Respect license, attribution and integrity |
| Internal project | Synthetic configs and experiment outputs | Access control if hosted; avoid secrets |
| Sensitive (not expected in MVP) | Non-public utility topology, exact critical asset coordinates, telemetry | Do not ingest/publish without authority, data agreement and security review; preferably do not collect |
| Secret | API keys, DB passwords, tokens, SSH keys | Secret manager/environment; never commit/log |

## Threat model

Protect datasets, project/account, run artifacts, database, compute quotas, credentials and map output. Threats include malicious/oversized uploads, ZIP/path traversal, code execution through scenario expressions, SQL injection, XSS in map popups, broken object-level authorization, CSRF/CORS mistakes, long-run denial of service, dependency/supply-chain compromise, secret leakage, map-provider abuse and sensitive infrastructure disclosure.

## Required controls

### Input and files

- Allow documented formats only; bound file size, record count and geometry complexity.
- Validate file magic bytes, MIME, schema and geometry; do not trust extension.
- ZIP handling blocks path traversal, symlinks, nested archives and extreme compression ratios; bound extracted size/file count.
- Store uploads outside executable/web roots with server-generated names.
- Never execute uploaded Python, shell, notebooks, plugins or dynamic scenario code.

### API/application

- Object-level authorization on every project/scenario/run/artifact.
- Parameterized SQL/ORM; schema-validated inputs.
- Escape output; sanitize HTML; avoid raw HTML map popups.
- Restrictive CORS; CSRF protection for cookie sessions; secure, HttpOnly, SameSite cookies.
- Rate limits, job quotas, maximum model/horizon size, timeout and cancellation.
- Safe errors and secrets/PII redaction in logs.

### Simulation worker

- Separate worker/container if accepting untrusted inputs or heavy workloads.
- Non-root user; read-only base filesystem when practical; CPU/memory/disk/time limits.
- No outbound network unless explicitly approved.
- Read validated immutable inputs; write only to run-specific output path.
- No arbitrary dynamic code/plugin loading.

### Infrastructure/supply chain

- Secrets outside Git; rotate credentials; least-privilege database roles.
- Pin/lock dependencies; scan vulnerabilities/licenses; generate SBOM before release.
- MFA and least privilege for Git repository access.
- Encrypted backups where appropriate; test restores.
- Audit access/admin events without logging secrets.

## Critical-infrastructure safety

- Do not ingest non-public exact asset maps or live operational telemetry in MVP.
- Do not expose exact coordinates, capacity, redundancy, protection scheme or exploitable weakness of real critical assets.
- Public demos use synthetic/generalized network IDs and locations.
- Avoid UI/prompts that instruct attacks or disablement of real facilities.
- Review data sensitivity before every public release.

## Privacy

Collect only account/run metadata required. Define retention/deletion before hosting. Do not send confidential/personal data to public tile providers, third-party LLMs or external logging services.

## Incident response

1. Stop affected service/worker and preserve relevant logs safely.
2. Identify exposed data/credentials; rotate/revoke as needed.
3. Revoke public artifact links/tokens.
4. Assess sensitivity and legal/notification duties.
5. Patch root cause and add regression/security test.
6. Record incident and release decision.

## Release gate

No unresolved critical/high security issue; no secret in repository history; authorization and malicious-upload tests; job limits; dependency/license scan; data sensitivity review; backup/restore evidence.

## Deployment boundary

InfraMesh is designed for **local-only operation**. The backend FastAPI server binds exclusively to `127.0.0.1` (IPv4 loopback) and the frontend Vite dev server binds to `127.0.0.1:5173`. The service is not accessible from other devices on a network, and CORS is restricted to `http://localhost:5173` and `http://127.0.0.1:5173` with credentials disabled.

Because the application is local-only:

- **No authentication is implemented.** There is no login, session management, or user identity.
- **No authorization is enforced server-side.** All API endpoints are accessible to any local process.
- **No CSRF protection is implemented.** Cookie-based auth is not used.
- **No secrets or tokens are managed.**

Owner approval is required before changing the deployment model to shared/remote access. If remote deployment is desired, authentication (AuthN/AuthZ) must be implemented first, with object-level authorization enforced server-side, before the binding address is widened beyond `127.0.0.1`.

