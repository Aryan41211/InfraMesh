# Project Status — Source of Truth

**Last pack audit:** 2026-11-10  
**Implementation status:** Not started / not independently verified in a repository.  
**Active phase:** P0 — evidence, feasibility, compatibility and scope lock.  
**Current deliverable:** project context pack only.

## Confirmed in this pack

- Project concept, MVP boundary and domain fidelity are specified.
- Key literature/datasets are identified with verification depth in `references/source_audit.md`.
- Major broken/outdated links and architecture ambiguities were corrected.
- Roadmap and phase-gate templates are defined.
- P0 feasibility report created: `evidence/P0/P0_FEASIBILITY_REPORT.md` with five simulator compatibility experiments (pandapower, WNTR/EPANET, NetworkX, FastAPI, PostgreSQL) — four PASS, one BLOCKED (PostGIS confirmation).
- Core simulator stack verified on Python 3.12.10: pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7, FastAPI 0.162.3, GeoPandas 1.2.0, Shapely 2.2.0, pyproj 3.8.0.

## Not yet done — do not claim complete

- No application code, database migration, API, frontend or deployed service is claimed to exist.
- No dataset is claimed to have been downloaded, imported or validated in the project repository.
- No exact power/water network is selected and license-approved for use.
- No real Pune utility infrastructure dataset is included.
- No domain model is calibrated to city measurements.
- No hypothesis has been empirically supported or rejected.
- No performance/usability benchmark has been run.

## Remaining P0 exit deliverables (from `governance/project_status.md`)

The following `evidence/P0/` files are still required before P0 can close:

1. `source_register.csv` — source, exact version/date, URL, license, access date and use decision.
2. `software_compatibility.md` — tested OS, Python, Node, native libraries and simulator versions.
3. `dataset_governance/decisions.md` — exact candidate power/water cases, hashes, licenses and attribution.
4. `mvp_domain_spec.md` — asset classes, units, service definitions, assumptions and excluded physics.
5. `co-simulation_spike.md` — demonstrated coordinator-to-adapter exchange with deterministic time semantics.
6. `security_review.md` — data classification, attack surface and controls.
7. `p0_gate_report.md` — evidence, risks, decision and reviewer acknowledgement.

P0 exits only when evidence exists, commands/versions are recorded, licenses are approved for intended use and the user accepts the scope. A claim of feasibility is not evidence.

## P0 exit evidence required

Create `evidence/P0/` containing:

1. `source_register.csv` — source, exact version/date, URL, license, access date and use decision.
2. `software_compatibility.md` — tested OS, Python, Node, native libraries and simulator versions.
3. `dataset_governance/decisions.md` — exact candidate power/water cases, hashes, licenses and attribution.
4. `mvp_domain_spec.md` — asset classes, units, service definitions, assumptions and excluded physics.
5. `co-simulation_spike.md` — demonstrated coordinator-to-adapter exchange with deterministic time semantics.
6. `security_review.md` — data classification, attack surface and controls.
7. `p0_gate_report.md` — evidence, risks, decision and reviewer acknowledgement.

P0 exits only when evidence exists, commands/versions are recorded, licenses are approved for intended use and the user accepts the scope. A claim of feasibility is not evidence.
