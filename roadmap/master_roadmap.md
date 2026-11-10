# Master Roadmap and Phase Gates

All phases are **Not started / evidence not present** at pack creation. Planning text is not phase completion.

## P0 — Evidence, feasibility and scope lock

**Goal:** establish that the first system can be built with accessible, compatible, licensed inputs.

Tasks: systematic source/related-work scan; select exact power/water candidate cases; review per-file licenses; compatibility matrix for OS/runtime/native libraries; define AOI/map-provider decision; MVP units/domain specification; data classification/security review; small coordinator/adapter feasibility spike.

Exit evidence: all files listed in `governance/project_status.md`, approved P0 report, explicit blockers and user acceptance. If a license/solver blocker remains, revise scope rather than assuming it away.

## P1 — Canonical model and fixtures

Deliver typed asset/port/service/dependency schemas, provenance/units, validation, DAG validator, synthetic mini-network fixtures and run manifest.

Tests: invalid units/provenance, missing references, duplicate source IDs, SRID, dependency cycles, schema round-trip. Gate: canonical model approved.

## P2 — Independent domain adapters

Deliver power, water and road graph adapters independently behind stable contracts.

Tests: reference cases, expected ranges, solver failure, time coverage, units, deterministic config and no false road intersections. Gate: each adapter passes its own validation before coupling.

## P3 — Co-simulation coordinator

Deliver one clock, deterministic event ordering, macro-step policy, adapter calls and run manifest; no cyclic coupling.

Tests: same-time event order, repeatability, time coverage, stale-state rejection and macro-step sensitivity. Gate: reproducible multi-domain run without dependency edges.

## P4 — Dependencies and first scenario

Deliver service-port DAG, response curves, thresholds, delays, hysteresis, backup endurance and causal explanations. Use `scenarios/mvp_scenario_spec.md`.

Gate: one traceable cascade and isolated-vs-coupled comparison with all relationships assigned a provenance class.

## P5 — Recovery policies

Deliver repair-task/resource model, travel-time approximation, FIFO/shortest-duration/criticality-first/dependency-aware greedy policies.

Gate: feasible schedules and paired comparison under fixed resources. Global optimizer not required yet.

## P6 — Metrics, sensitivity and optimization

Deliver service curves, resilience integrals, T90 with dwell, deficits, sensitivity and uncertainty. Evaluate CP-SAT/MILP only where formulation/integer scaling are justified.

Gate: predeclared reproducible experiment report with uncertainty and baselines.

## P7 — UI and mapping

Deliver MapLibre context map, provenance layers, scenario/run inspection, metrics and comparison. Resolve tile-provider/license decision.

Gate: benchmark/synthetic assets cannot be mistaken for observed real network; provenance legend and accessible non-map alternative.

## P8 — Research validation

Deliver systematic related-work matrix, held-out topology/scenario checks, statistical analysis, sensitivity, negative results and external review.

Gate: paper-ready evidence; no unsupported novelty claim.

## P9 — Hardening and safe release

Security tests, dependency/license scan, SBOM, backup/restore, quotas, resource limits, artifact review and reproducible installation.

Gate: no unresolved critical/high security or licensing blocker; limitations disclosed.

## P10 — Release and maintenance

Versioned release, source/data manifests, reproducibility steps, issue process, provenance and update policy.

Gate: an independent reviewer can recreate at least one reported result from release artifacts and cited sources.

## Critical path

P0 → P1 → P2 → P3 → P4 → P5/P6 → P7/P8 → P9 → P10. A minimal UI may follow model proof; it must not distract from correctness. SUMO, ML, 3D, streaming telemetry and distributed services remain optional extensions.
