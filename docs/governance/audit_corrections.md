# Cross-Check Corrections and Change Log

**Revision:** audited replacement pack, 2026-11-10.

## Material corrections

1. Rebuilt the archive from the full original ZIP. The prior extracted working folder was incomplete even though the ZIP held all 25 Markdown files.
2. Corrected EPANET GitHub URL from invalid `USEPA/EPANET2` to official `USEPA/EPANET2.2`.
3. Corrected SensorThings API 2.0 status: approved OGC Standard, published 2026-11-04; prior “in development” wording was obsolete.
4. Corrected Jeddoub bibliographic metadata: Jeddoub, Nys, Hajji, Billen; DOI 10.1080/19475683.2024.2416135; online publication 15 Oct 2024; issue volume 31(3), 367–386 (2025).
5. Removed duplicated Bruneau entry and standardized citation/DOI.
6. Added WNTR 2017 software-framework paper and current EPA documentation citation; removed reliance on failed OSTI PDF.
7. Clarified Bruneau CiteSeerX link returned 403; metadata review is not full-text review.
8. Excluded DOI 10.1016/j.dte.2025.100040 pending verification.
9. Added CityDigitalTwin as a significant comparator; no unsupported novelty assertion.
10. Clarified SimBench is German benchmark data, not Pune electrical infrastructure.
11. Clarified water sample network license must be reviewed separately from software license.
12. Added OSM ODbL attribution/share-alike and separate tile-service policy; no tile prefetch/offline bulk use from standard OSM tile servers.
13. Clarified MapLibre is a renderer, not tile provider.
14. Corrected CityGML split: OGC 20-010 is Part 1 conceptual model; 21-006r2 is Part 2 GML encoding.
15. Added Census 2011 historical-data warning and Copernicus DEM 30 m context limitation.
16. Added SUMO 1.28.0 release observation (2026-10-08), requiring P0 recheck and build-license review.
17. Replaced ambiguous SimPy + custom coordinator with one authoritative simulation clock; SimPy deferred.
18. Clarified pandapower steady-state/quasi-static scope, not EMT transient simulation.
19. Defined water solver internal steps vs coordinator macro boundaries.
20. Changed MVP transport to static road graph/accessibility; SUMO deferred until traffic demand/calibration exist.
21. Added DAG-only dependency rule and explicit cycle rejection.
22. Added typed service ports, units, response curves, thresholds, delays, hysteresis, backup/endurance, provenance and uncertainty.
23. Standardized provenance enum: `observed | benchmark | derived | simulated | assumed`; validation separate.
24. Added stable IDs, dataset/run hashes, schema versions, simulation-time vs wall-clock and non-spatial assets.
25. Corrected service metrics for zero demand, capping satisfaction at 1, reporting surplus separately, and defining sustained T90.
26. Added paired experiments, independent scenario/seed replications, confidence intervals/effect sizes, ablations and failure-rate reporting.
27. Added threat coverage for archive traversal, code execution, SQLi, XSS, broken authorization, resource exhaustion and supply chain.
28. Added worker isolation/no egress where feasible and critical-infrastructure data boundary.
29. Added map CRS and bridge/tunnel/grade-separated road graph handling.
30. Distinguished heuristic recovery baselines from CP-SAT/MILP; added integer scaling caution.
31. Added P0 evidence deliverables and explicit gate; planning alone cannot close P0.
32. OpenCode instructions use agents.md, permission/auto-mode warning and optional reviewer-agent guidance.
33. Git instructions reflect one-file validate/commit/push on `main` where possible, no branches/force-push.
34. Added status, glossary, risks, license, systematic search/experiment protocols, MVP scenario and handoff/gate templates.
35. Corrected OGC API Features canonical URL and recorded its optional interoperability role.
36. Repaired malformed LaTeX in the service metric formulas that was introduced by a string-escape issue in the earlier generated document; rechecked the rendered source.
37. Added a SHA-256 manifest and archive-integrity checks so future updates can be audited file by file.

## Remaining limits

- This is not a full systematic literature review or legal opinion.
- Several papers were checked only through metadata/abstract; see `references/source_audit.md`.
- Dataset selection remains P0. No source dataset is claimed as downloaded/validated.
- Versions are a snapshot at audit time; re-check before installation.
- At the 2026-11-10 audit the project was unimplemented; implementation evidence now exists (see `governance/execution_status.md`).

## 2026-11-12 — P1/P2 implementation audit

Recorded the independent audit of `P1_IMPLEMENTATION_REPORT.md` against the
`domain/` package and test suite: P1 verified complete and tested (32/32 tests
including new `tests/test_p1_audit.py`); P2 readiness CONDITIONAL YES pending
open P0 benchmark/licensing conditions. Findings: F-1 fixture scope overstated
in report/fixtures.py docstring; F-2 pack manifest stale; F-3 P2 adapters
absent by design (deferred phase). `pack_manifest.json` regenerated; audit
artifacts filed under `governance/audit/`.

## 2026-11-12 — Post-release numerical and documentation audit

Corrected solver-result documentation after reproducing both feasibility
fixtures with the exact documented configuration and reading raw solver fields.

- **WNTR Net3:** earlier status text claimed "169 nodes with negative pressure".
  The correct result is **8 negative-pressure observations on one node (node 10)**
  out of a 169-timestep × 97-node result matrix; 169 is the timestep count, not a
  node count. Pressure is gauge head in **metres** and flow is **m³/s** (WNTR
  returns SI regardless of GPM inputs); prior "psi" and "L/s" labels were wrong.
  Node 10 is the zero-base-demand suction side of Pump 10, so the reading is
  structural pump-suction head, not a demand-driven deficit and not an InfraMesh
  defect. A separate PDD experiment (required pressure 20 m) produced identical
  pressure results; higher required pressures introduced demand shortfalls but
  did not remove the node-10 anomaly.
- **IEEE 30-bus:** the 1.082 pu maximum voltage is the intentional generator
  set-point at bus 10, not an anomaly. Against ±10% there is no violation; 5
  buses exceed 1.05 pu under a stricter ±5% band. Line `max_i_ka` is the
  placeholder `99999.0`, so line loading percentages are not physically
  meaningful; actual maximum line current is 0.7223 kA and maximum transformer
  loading is 45.92%.
- **Phase accounting:** the roadmap defines exactly 11 phases (P0–P10). The P1
  hardening sprint is a workstream within P1, not a twelfth phase; status tables
  now use 11 rows.
- **Regression coverage:** added `tests/test_solver_numerics.py` (11 tests) to
  lock the audited numerical behaviour; total suite is 267 tests.
- **Metrics correctness:** `ResilienceResult.resilience_score` now normalises
  service loss by `baseline_availability × horizon` instead of horizon alone,
  with regression tests for non-unit baselines.
- **Pack manifest:** regenerated from git-tracked Markdown only (72 files),
  removing 210 `frontend/node_modules` README entries. Added
  `ops/regenerate_pack_manifest.py` for reproducibility.

## 2026-11-14 — P1/P2 audit commit-push status correction

Corrected the commit-and-push status recorded in
`governance/audit/audit_summary.md` §6. At the time that summary was written,
audit commits 5–9 were recorded as **pending push**. They were subsequently
pushed to `origin/main`; their presence there has now been verified.

- **Originally recorded as pending:** the audit-summary, P1-report appendix,
  corrections-log, manifest, project-status and audit-report commits following
  `f59c7af` in the audit series.
- **Verified commit hashes (all present on `origin/main`):**
  - `8c5c685` — docs(audit): add audit summary with verdict and next task
  - `aa05dcd` — docs(report): add P1 audit findings appendix to P1 report
  - `4e7ffb3` — docs(audit): record P1/P2 audit in corrections log
  - `9446a03` — build(manifest): regenerate pack_manifest for P1 report and audit files
  - `228a6e7` — docs(status): mark P1 complete, next phase P2 pending acceptance
  - `952a900` — docs(audit): add P1/P2 implementation audit report
- **Verification method (2026-11-14):** `git fetch origin`;
  `git cat-file -t <hash>` (every hash returns `commit`); and
  `git merge-base --is-ancestor <hash> origin/main` (exit 0 for every hash),
  cross-checked with `git log -1 --format='%h %s' <hash>`.
- **Corrected status:** no audit commit from this series remains pending push;
  all are ancestors of `origin/main`. The earlier "Pending push" wording in
  `audit_summary.md` §6 is retained as historical record and annotated with
  this correction. No force-push or history rewrite was involved.
