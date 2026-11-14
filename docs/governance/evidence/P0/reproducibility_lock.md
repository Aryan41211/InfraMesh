# P0 Reproducibility Lock

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Environment:** Project-local virtual environment (`.venv_p0`), NOT committed to Git.

## 1. Platform and Python

| Item | Value |
|---|---|
| Operating system | Windows 11, build 10.0.26300-SP0 |
| Architecture | AMD64 (64-bit) |
| Python implementation | CPython 3.12.10 |
| Python executable | `C:\Users\aryan\AppData\Local\Programs\Python\Python312\python.exe` |
| Pip version | 25.0.1 (venv), 26.2.2 (system) |
| Virtual environment | `.venv_p0` at repository root (excluded from Git) |

## 2. Exact package versions (pip freeze)

```
annotated-doc==0.0.5
annotated-types==0.8.0
anyio==4.16.0
cachebox==5.2.3
certifi==2026.10.23
colorama==0.4.6
contourpy==1.4.0
cycler==0.12.1
deepdiff==9.1.0
fastapi==0.162.3
fonttools==4.68.0
geojson==3.3.0
geopandas==1.2.0
h11==0.16.0
httpcore==1.0.9
httpx==0.28.1
idna==3.20
kiwisolver==1.5.1
matplotlib==3.11.2
mypy_extensions==1.2.0
networkx==3.7
numpy==2.4.6
opentelemetry-api==1.45.2
orderly-set==5.5.0
packaging==26.3
pandapower==3.5.6
pandas==2.3.3
pandera==0.36.0
pillow==13.0.0
psycopg2-binary==2.9.13
pydantic==2.14.3
pydantic_core==2.50.4
pyogrio==0.13.0
pyparsing==3.3.3
pyproj==3.8.0
python-dateutil==4.0.0
pytz==2026.6
scipy==1.18.1
shapely==2.2.0
six==1.17.0
starlette==1.10.0
tqdm==4.70.1
typeguard==4.6.0
typing-extensions==4.16.0
typing-inspect==0.9.0
typing-inspection==0.4.5
tzdata==2026.6
wntr==1.5.0
```

## 3. Pinned requirements file

See `evidence/P0/requirements-p0.txt` for the installable pinned file. It was generated from the exact versions above and installed cleanly in `.venv_p0` with no version conflicts.

## 4. Installation instructions

1. Create a project-local virtual environment (do NOT use the global Python installation):
   ```
   python -m venv .venv_p0
   .venv_p0\Scripts\activate
   ```
2. Install pinned dependencies:
   ```
   pip install -r evidence/P0/requirements-p0.txt
   ```
3. Run experiments:
   ```
   python evidence/P0/experiment_pandapower.py
   python evidence/P0/experiment_wntr.py
   python evidence/P0/experiment_networkx.py
   python evidence/P0/experiment_fastapi.py
   python evidence/P0/hydraulic_baseline_review.py
   python evidence/P0/cosim_spike.py
   python -m pytest evidence/P0/test_cosim_spike.py -v
   ```

## 5. What this lock does and does not prove

**Proves:** The listed package versions install and import together on Windows 11 with Python 3.12.10, and the small built-in fixture experiments produce the recorded outputs.

**Does NOT prove:** Bit-for-bit reproducibility across operating systems, Python patch versions, or pandapower/WNTR releases. Pandapower depends on numba (optional), numpy, scipy — minor version drift could change numerical results within tolerance. Re-running on a different OS or Python version must be re-verified; this lock is a snapshot, not a cross-platform guarantee.

## 6. Git exclusion

`.venv_p0` is listed in `.gitignore` and must never be committed. No generated data, secrets, credentials, or virtual environment outputs are staged.
