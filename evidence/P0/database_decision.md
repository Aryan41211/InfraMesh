# P0 Database / Storage Decision

**Project:** InfraMesh  
**Phase:** P0 — Evidence, feasibility and scope lock  
**Record date:** 2026-11-10  
**Status:** DRAFT (pending user acceptance)

## 1. Investigated installations

| Installation | Version | Status | Notes |
|---|---|---|---|
| PostgreSQL | 18.3 | Installed, running (service `postgresql-x64-18`) | Driver (psycopg2-binary 2.9.13) connects; PostGIS extension not confirmed (auth required) |
| PostgreSQL | 13.23 | Installed, running (service `postgresql-x64-13`) | **END OF LIFE** — PostgreSQL 13 reached EOL in Nov 2023; must not be recommended for production |

## 2. Findings

- Both PostgreSQL 13.23 and 18.3 servers are installed and running on Windows.
- `psycopg2-binary` 2.9.13 imports and can open connections (authentication required).
- PostGIS extension availability could NOT be enumerated — `SELECT name FROM pg_available_extensions WHERE name ILIKE 'postgis%'` was not reached because authentication blocks unauthenticated connections.
- Direct `psql` version queries timed out due to server authentication/configuration.
- No PostGIS extension files were found under `C:\Program Files\PostgreSQL\18\lib` or `share\extension`.

## 3. Decision

**Storage choice: SQLite / file prototype for P1 canonical model.**

Rationale:
1. PostGIS availability cannot be confirmed without database credentials; spending excessive time troubleshooting PostGIS is out of scope for P0.
2. PostgreSQL 13 is end-of-life and must not be recommended for production (R-16 stop condition adjacent).
3. ADR-008 explicitly permits: "SQLite/file prototype allowed only with migration path."
4. The P1 canonical model (typed asset/service/dependency schemas, DAG validator, run manifest) does not require spatial queries at this stage; file-based immutable artefacts with hash addressing satisfy the requirement.
5. PostgreSQL/PostGIS can be adopted later when relational/spatial needs are justified and a migration path is documented.

## 4. Migration implications

| From | To | Path |
|---|---|---|
| SQLite / file prototype (P1) | PostgreSQL + PostGIS (later) | Documented migration path required before adoption; run inputs/results remain immutable and hash-addressed (ADR-008); schema versioning preserved |

## 5. Related decisions

- ADR-008 (Storage): PostgreSQL/PostGIS preferred when justified; SQLite/file prototype allowed with migration path — **now exercised for P1.**
- ADR-007 (CRS): EPSG:4326 interchange / projected metric for distance — unaffected by storage choice.

## 6. Status

**DECIDED** — SQLite/file prototype for P1; PostgreSQL/PostGIS deferred pending credentials and justified need.
