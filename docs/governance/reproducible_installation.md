# Reproducible Installation — InfraMesh

**Status:** Guide, reconciled with the current `main` code on 2026-11-24
**Purpose:** Document the verified local Windows installation and startup path. This is a research testbed installation, not a production deployment.

---

## 1. Prerequisites

| Software | Version used for local evidence | Download |
|---|---|---|
| Python | 3.12.10 | https://www.python.org/ |
| Node.js | 22.x (v22.17.1 observed) | https://nodejs.org/ |
| npm | 10.x (10.9.2 observed) | Included with Node.js |
| Git | 2.x | https://git-scm.com/ |

Verify installations:

```powershell
python --version
node --version
npm --version
git --version
```

macOS and Linux are not verified. SQLite and loopback-only services are used; PostgreSQL/PostGIS remain out of scope under ADR-008.

---

## 2. Installation

### 2.1 Clone the repository

```powershell
git clone https://github.com/Aryan41211/InfraMesh.git
cd InfraMesh
```

### 2.2 Backend

Use the repository's pinned requirements rather than ad-hoc package names:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

`python -m pip check` in the shared global interpreter may report conflicts from unrelated tools. A clean virtual environment is the supported check. Current advisory status is recorded in `docs/governance/sbom.md` and `docs/security/PHASE9_SECURITY_REVIEW_2026_11_24.md`.

### 2.3 Frontend

```powershell
cd frontend
npm ci
cd ..
```

`npm ci` is preferred because `frontend/package-lock.json` is the exact resolved tree.

### 2.4 Environment configuration

`start.ps1` creates `.env` from `.env.example` if it does not exist. To create it manually:

```powershell
copy .env.example .env
```

Do not put real credentials in `.env`; it is ignored by Git and no authentication system is implemented.

---

## 3. Running locally

### 3.1 Launcher (verified Windows path)

```powershell
.\start.ps1
```

`start.ps1` binds backend and frontend to IPv4 loopback and waits on `/ready` before reporting readiness. It writes service logs to `logs/`.

### 3.2 Manual startup

Backend:

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn inframesh.api.main:app --host 127.0.0.1 --port 8000 --reload
```

The module path is `inframesh.api.main:app`, not `api.main:app`, because the canonical source lives under `src/inframesh/`.

Frontend, in another terminal:

```powershell
cd frontend
npm run dev
```

---

## 4. Database bootstrap and migrations

Alembic is the only schema mechanism. On application startup, `inframesh.persistence.bootstrap.upgrade_database()` applies all pending migrations to the configured database. `INFRAMESH_DATABASE_URL` defaults to `sqlite:///./inframesh.db`.

To inspect or apply migrations manually from the repository root:

```powershell
python -m alembic current
python -m alembic heads
python -m alembic upgrade head
```

An isolated startup/migration smoke test is recorded in `docs/operations/PHASE10_STARTUP_SMOKE_2026_11_24.md`: a fresh SQLite database was migrated through `0001_initial`, `7879a0d18eb8` and `a377d48c8bb9`, then the API returned ready.

---

## 5. Verification

| Check | Command | Expected |
|---|---|---|
| Backend readiness | `curl http://127.0.0.1:8000/ready` | `{"status":"ready"}` after bootstrap; `503` before schema is ready |
| Backend health | `curl http://127.0.0.1:8000/health` | `{"status":"healthy"}` |
| API docs | Open `http://127.0.0.1:8000/docs` | Swagger UI loads |
| Frontend | Open `http://127.0.0.1:5173` | React app loads |
| Backend tests | `python -m pytest tests/ -q` | All tests pass; slow tests included |
| Frontend tests | `cd frontend; npm test` | All tests pass |
| Frontend type check | `cd frontend; npx tsc --noEmit` | Exit 0 |
| Frontend build | `cd frontend; npm run build` | Exit 0 |

Use `127.0.0.1`, not `localhost`, on Windows where IPv6 resolution can add delay or fail against the IPv4-only listener.

---

## 6. Reproducibility notes

- Simulation scenarios use explicit seeds; run manifests record configuration hashes and package versions.
- Do not equate a local deterministic rerun with clean-release reproducibility. A clean checkout, exact commit, exact config and standalone provenance are required for that stronger claim.
- Historical Phase 8 artefacts recorded `working_tree_dirty: null`; the cause and later fix are documented in `docs/research/PHASE8_REPRODUCIBILITY_2026_11_24.md`.
- Bounded and full baseline commands with observed outputs are recorded in the same document.

---

## 7. Uninstall

Remove only the environment you created:

```powershell
deactivate
Remove-Item -Recurse -Force .venv
cd frontend
Remove-Item -Recurse -Force node_modules
cd ..
```

The ignored `inframesh.db`, `logs/` and test-result directories may also be removed manually if they were created locally. Never run removal commands against a directory you did not intend to delete.
