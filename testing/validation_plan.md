# Testing and Model Validation Plan

## Verification vs validation

- **Software verification:** code implements the declared contract.
- **Model verification:** equations, units, solver settings and numerical procedures are implemented correctly.
- **Calibration:** parameters fitted to suitable observations.
- **Validation:** evidence that the model is adequate for a stated purpose/scope.

Passing tests does not prove a city model is physically valid.

## Test layers

### Unit tests

Unit conversion/dimensions; provenance/lineage; deterministic topological ordering and cycle detection; dependency response/threshold/hysteresis; backup depletion; service metric edge cases (zero demand, surplus, missing data); event ordering/run states; CRS/geometry validity.

### Adapter tests

Known small/reference power case and expected range; EPANET/WNTR reference network; road graph directionality, closure, barriers, turn restrictions and grade separation; solver failure/unsupported time range; unit/time coverage.

### Integration tests

Coordinator calls adapters only at approved boundaries; same-time event order deterministic; DAG propagation traceable; run manifest hashes match inputs; failed/cancelled runs are not shown as succeeded.

### End-to-end tests

Project → dataset metadata → scenario → validation → run → metrics → artifact manifest; cross-project authorization; cancellation and timeout.

## Service metrics

For service `s` at time `t`:

\[
q_s(t)=\min\left(1,\frac{S_s(t)}{D_s(t)}\right),\quad D_s(t)>0
\]

`S` and `D` must share unit and temporal support. If demand is zero, mark ratio not applicable (do not divide by zero). Report surplus `max(0, S-D)` separately; satisfaction above demand must not increase resilience above 1.

For horizon `T`:

\[
R_s=\frac{1}{T}\int_0^T q_s(t)\,dt
\]

Use time-weighted integration with declared interpolation/aggregation, not simple arithmetic mean when step durations differ. Report domain components and curves. City aggregate weights must be explicit and sensitivity-tested; always retain sector/facility breakdowns.

**T90:** first time service reaches 90% of reference and remains there for a predeclared dwell period. State denominator/threshold/dwell and whether per sector or asset. Report “not recovered within horizon” where applicable.

## Coupling/numerical validation

- Measure macro-step sensitivity.
- Compare adapters with reference solver cases/results.
- Check unit consistency and applicable conservation diagnostics.
- Record solver warnings and non-convergence.
- Establish numerical tolerances before tests; do not round away discrepancies.
- Verify service reduction occurs only after the dependency delay/effect specified.

## Statistical evaluation

Use independent scenario/seed replications. Paired comparisons share same inputs/seed. Report effect sizes and confidence intervals. Simulation time samples are correlated; do not treat each time point as an independent sample. Report failed runs and non-convergence rate.

## Quality gates

No unitless physical quantity at adapter boundary; no unlabeled assumed dependency; no invalid geometry/CRS; no silent solver failure/stale output; no unhandled dependency cycles; reproducible run manifest/output hash; no sensitive data in fixtures/logs/exports.
