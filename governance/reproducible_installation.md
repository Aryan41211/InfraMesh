# Reproducible Installation — InfraMesh

**Status:** Guide  
**Purpose:** Document how to install and run InfraMesh reproducibly on a  
clean Windows 11 system.

---

## 1. Prerequisites

| Software | Version | Download |
|---|---|---|
| Python | 3.12.10 | https://www.python.org/ |
| Node.js | 22.x LTS | https://nodejs.org/ |
| Git | 2.x | https://git-scm.com/ |

Verify installations:

```powershell
python --version
node --version
git --version
```

---

## 2. Installation Steps

### 2.1 Clone the Repository

```powershell
git clone https://github.com/Aryan41211/InfraMesh.git
cd InfraMesh
```

### 2.2 Backend Installation

```powershell
# Create virtual environment (recommended)
python -m venv .venv
.venv\Scripts\Activate.ps1

# Install dependencies
pip install fastapi uvicorn pytest pytest-asyncio
```

Optional solver dependencies (install only if needed):

```powershell
pip install pandapower wntr networkx geopandas shapely pyproj
```

### 2.3 Frontend Installation

```powershell
cd frontend
npm install
cd ..
```

### 2.4 Environment Configuration

```powershell
copy .env.example .env
# Edit .env as needed (ports, API URLs, etc.)
```

---

## 3. Running the Application

```powershell
# Start both backend and frontend
.\start.ps1
```

Or start separately:

```powershell
# Backend (in one terminal)
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (in another terminal)
cd frontend
npm run dev
```

---

## 4. Verification

After starting, verify:

| Check | Command | Expected |
|---|---|---|
| Backend health | `curl http://localhost:8000/health` | `{"status": "healthy"}` |
| API docs | Open `http://localhost:8000/docs` | Swagger UI loads |
| Frontend | Open `http://localhost:5173` | React app loads |
| Test suite | `python -m pytest tests/` | All tests pass |

---

## 5. Deterministic Builds

InfraMesh is deterministic for fixed inputs:

- All domain models use content hashing (`domain.serialization`)
- Simulation runs use seeds for reproducibility
- Run manifests record all versions and configuration hashes
- Frontend builds are deterministic with Vite

To verify reproducibility:

```powershell
# Run the same scenario twice
python -m pytest tests/test_coordinator.py::test_run_is_reproducible

# Verify content hash stability
python -m pytest tests/test_serialization.py::test_synthetic_district_content_hash_stable
```

---

## 6. Uninstall

```powershell
# Remove virtual environment
Remove-Item -Recurse -Force .venv

# Remove frontend dependencies
cd frontend
Remove-Item -Recurse -Force node_modules
cd ..

# Remove logs
Remove-Item -Recurse -Force logs
```

Clone the repository again for a clean installation.
