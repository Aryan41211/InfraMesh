# Backup and Restore — InfraMesh

**Status:** Plan  
**Purpose:** Document how to back up and restore InfraMesh data, configurations,  
and run artifacts.

---

## 1. What to Back Up

| Item | Location | Criticality |
|---|---|---|
| Source code | Git repository (`git clone`) | Critical |
| Configuration | `.env`, `start.ps1` | High |
| Run manifests | `runs/` directory (if persisted) | High |
| Scenario definitions | `scenarios/` directory | High |
| Logs | `logs/` directory | Medium |
| Frontend build output | `frontend/dist/` | Low (rebuildable) |

---

## 2. Backup Procedure

### 2.1 Source Code (Git)

```bash
# Clone the repository
git clone https://github.com/Aryan41211/InfraMesh.git

# Verify HEAD matches origin
git rev-parse HEAD
git rev-parse origin/main
```

### 2.2 Configuration

Back up `.env` (if it exists) and `start.ps1`:

```bash
copy .env .env.backup
copy start.ps1 start.ps1.backup
```

### 2.3 Run Artifacts

If run manifests are persisted to disk, back up the `runs/` directory:

```bash
robocopy runs runs.backup /mir
```

---

## 3. Restore Procedure

### 3.1 Restore Source Code

```bash
git clone https://github.com/Aryan41211/InfraMesh.git
cd InfraMesh
git checkout <specific-commit>
```

### 3.2 Restore Configuration

```bash
copy .env.backup .env
copy start.ps1.backup start.ps1
```

### 3.3 Restore Dependencies

```bash
# Backend
pip install -r requirements.txt  # if requirements.txt exists

# Frontend
cd frontend
npm install
```

### 3.4 Verify Restoration

```bash
# Backend health
curl http://localhost:8000/health

# Frontend accessibility
curl http://localhost:5173

# Test suite
python -m pytest tests/
```

---

## 4. Recovery Point Objective (RPO) and Recovery Time Objective (RTO)

| Objective | Target |
|---|---|
| RPO (data loss tolerance) | 24 hours (source code in Git) |
| RTO (service restoration) | 1 hour (rebuild from Git + dependencies) |

---

## 5. Testing Backup/Restore

Test backup/restore procedures quarterly. Document each test in `logs/`.
