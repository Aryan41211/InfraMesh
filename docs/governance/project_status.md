# Project Status — Source of Truth

**Last pack audit:** 2026-11-12  
**Implementation status:** P0–P10 implemented and locally verified — canonical domain model, independent adapters, co-simulation coordinator, dependencies/scenarios, recovery policies, metrics, FastAPI backend and React/TypeScript frontend. The full test suite passes locally (267 tests; see `governance/execution_status.md` for the breakdown). The P1 hardening sprint was a **workstream within P1**, not a separate phase.  
**Active phase:** P10 — release and maintenance. Implementation is complete; open scientific/provenance conditions remain (licensed benchmark selection, calibration, external review).  
**Current deliverable:** a locally runnable research testbed launched with `.\start.ps1` (FastAPI on :8000, Vite frontend on :5173), plus the audited numerical baselines recorded in `governance/execution_status.md`.

## Confirmed in this pack

- Project concept, MVP boundary and domain fidelity are specified.
- Key literature/datasets are identified with verification depth in `references/source_audit.md`.
- Major broken/outdated links and architecture ambiguities were corrected.
- Roadmap and phase-gate templates are defined; the roadmap contains exactly 11 phases (P0–P10).
- P0 feasibility report exists: `evidence/P0/P0_FEASIBILITY_REPORT.md` with five simulator compatibility experiments (pandapower, WNTR/EPANET, NetworkX, FastAPI, PostgreSQL) — four PASS, one deferred (PostGIS; SQLite/file prototype adopted per ADR-008).
- Core simulator stack verified on Python 3.12.10: pandapower 3.5.6, WNTR 1.5.0, NetworkX 3.7. The current lock (`requirements.txt`) and verified environment use FastAPI 0.119.1; the P0 evidence records FastAPI 0.162.3 from the P0 environment.
- P1 canonical domain model implemented in `domain/`: IDs, provenance, units, assets, service ports, topology, dependencies, DAG validation, serialization/content hash, synthetic fixtures, typed property schemas and unit hardening.
- P2 adapters implemented in `adapters/`: power (pandapower), water (WNTR/EPANET) and transport (NetworkX), each with synthetic and real-solver builds.
- P3–P6 implemented: deterministic macro-step coordinator and run manifest; service-port dependency DAG with response curves; repair-resource recovery policies; resilience, deficit and T90 metrics.
- P7 implemented: 17 custom REST endpoints and the React/TypeScript/Vite frontend with MapLibre mapping.
- P9/P10 implemented: security tests, SBOM, backup/restore, quotas, resource limits, versioned release and maintenance process.
- Numerical baselines audited: IEEE 30-bus (`pn.case_ieee30`) and WNTR Net3 reproduce with the documented configuration; see the numerical sign-off in `governance/execution_status.md`.

## Remaining conditions and limitations — do not overclaim

- No exact power/water benchmark case is selected and license-approved for MVP use; IEEE 30-bus and WNTR Net3 are uncalibrated feasibility fixtures only.
- No real Pune utility infrastructure dataset is included; OSM geography, benchmark utility networks and synthetic assets remain explicitly separate provenance layers.
- No domain model is calibrated to city measurements; no physical-accuracy claim is validated.
- No hypothesis has been empirically supported or rejected; P8 external review has not been conducted, so no novelty or paper-readiness claim is made.
- PostGIS is deferred; the prototype uses SQLite/file storage per ADR-008.
- No SCADA/OT integration, control action or exact critical-asset disclosure is in scope.
- No live deployment is claimed; the application is verified for local execution only, and remote CI results are not claimed unless observed.

## P0 exit deliverables (complete)

The following `evidence/P0/` files exist and are tracked:

1. `source_register.csv` — source, exact version/date, URL, license, access date and use decision.
2. `software_compatibility.md` — tested OS, Python, Node, native libraries and simulator versions.
3. `dataset_governance/decisions.md` — exact candidate power/water cases, hashes, licenses and attribution.
4. `mvp_domain_spec.md` — asset classes, units, service definitions, assumptions and excluded physics.
5. `co-simulation_spike.md` — demonstrated coordinator-to-adapter exchange with deterministic time semantics.
6. `security_review.md` — data classification, attack surface and controls.
7. `p0_gate_report.md` — evidence, risks, decision and reviewer acknowledgement.
8. `P0_FEASIBILITY_REPORT.md` — experiment results, including the corrected Net3 hydraulic baseline.

P0 exit decision: **GO WITH CONDITIONS** (recorded in `evidence/P0/p0_gate_report.md`). The conditions — benchmark selection and licensing — remain open and do not block the implemented testbed, but they block claims of benchmark-validated results.
