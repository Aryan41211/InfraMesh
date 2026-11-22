# Prompt 3 simulation-safety addendum

## Purpose

This addendum records the comparability consequences of the Prompt 3
simulation-correctness and solver-safety changes. It does **not** replace,
rewrite or invalidate any historical research report or output.

## Historical outputs preserved

The following historical artifacts were left byte-for-byte untouched by
Prompt 3:

- `outputs/phase2/phase2_results.json`
- `outputs/phase3/*.json` and `outputs/phase3/*.log`
- `outputs/power_water/experiment_report.json`
- `outputs/power_water/uncertainty_report.json`
- `outputs/power_water/*_service_curve.json`

Historical values quoted in research documentation remain:

| Artifact | Historical value |
|---|---|
| IEEE 30-bus + Net3 coupled water resilience | `0.6656` |
| Net3 water resilience loss | `0.3344` |
| Net3 additional deficit | `57,788.7454` service-seconds |
| IEEE 30-bus + KY4 coupled water resilience | `0.9548` |
| KY4 additional deficit | `6,442.3750` service-seconds |
| Net3 Monte Carlo mean water availability | `0.7736` |
| Net3 Monte Carlo 95% CI | `[0.6995, 0.8476]` |

No benchmark was launched to regenerate these numbers during Prompt 3.

## What changed

Prompt 3 changed solver-boundary and validation behavior, not research
methodology:

1. WNTR now runs through a bounded spawn boundary with configurable
   timeout, termination/kill cleanup, typed diagnostics and an injectable
   in-process runner for deterministic tests.
2. WNTR status convention is fixed and explicit: `error_code=None` is
   success, `error_code=0` is `ResultsStatus.error`, and `1` is converged.
3. Water results are rejected when status, required fields, timestep
   coverage or numerical values are invalid. Zero required demand with zero
   delivery remains a valid fully-served state.
4. Pump overrides have explicit disruption/repair/coupling provenance,
   precedence, expiry, reconciliation and checkpoint persistence.
5. Missing supplier ports now fail closed with `SUPPLIER_MISSING`. Five
   distinct coupling states are recorded in the manifest:
   `NOT_CONFIGURED`, `EXPLICITLY_DISABLED`, `SUPPLIER_MISSING`,
   `PORT_UNAVAILABLE`, `SUCCESSFULLY_APPLIED`.
6. Power-flow service scoring requires a verified, converged result.
   `_options=None`, malformed results, an all-missing bus-voltage table and
   infinite/non-numeric voltages are rejected. A missing voltage for an
   islanded bus is recorded as de-energized and scores zero availability; it
   never enters metrics as a number. Step wall-clock duration is recorded.
   The MW quantity `generation - load - losses` is diagnostic only and is not
   physical validation.

## Comparability limits

Historical values were produced with earlier solver-boundary and validation
behavior. Even when the numerical algorithms are unchanged, the new fail-closed
gates reject runs that older code could have scored from partial, malformed or
non-finite solver output. Consequently:

- Prompt 3 test evidence does **not** establish that a fresh benchmark
  reproduces the historical values above.
- A future result that is rejected by the new gates is not directly
  comparable with a historical result that was accepted.
- Coupling-status counts are new manifest evidence and have no historical
  counterpart.
- Power step duration is new evidence and has no historical counterpart.
- MW balance remains a diagnostic residual only; agreement or disagreement
  is not evidence of physical validity.

## Provenance discrepancy

Phase 2 reports SciPy `1.17.1`; Phase 3 artifacts report SciPy `1.18.1`;
`docs/research/robustness_sensitivity.md` states `1.17.1`. This discrepancy
predates Prompt 3 and is not resolved by this addendum. Any new run must
record the actual SciPy version in its artifact rather than inheriting either
value.

Known environment versions observed during the Prompt 3 audit were Python
`3.12.10`, pandapower `3.5.6`, WNTR `1.5.0`, NumPy `2.4.6` and NetworkX
`3.7`. These are environment facts, not a claim that historical artifacts
were produced with exactly this stack.

## Rerun requirements

A comparability rerun must be a **new** run with a new artifact directory, for
example `outputs/prompt3/`, and must capture:

- full package versions, including SciPy;
- benchmark setup IDs, seeds, horizon and macro-step configuration;
- the new coupling-status counts and condition-summary records;
- rejection/failure categories and the last valid timestep for incomplete
  runs;
- a statement that MW balance is diagnostic only.

New results should be compared with historical values only when the
configuration, seed and solver stack are recorded and aligned. Where they are
not aligned, report the historical number as historical and the new number as
a new observation; do not silently overwrite or blend them.

## Verification scope

Prompt 3 verification consists of targeted unit and integration tests for
healthy operation, failure paths, recovery, manifests, persistence,
checkpoints and historical-artifact preservation. A full backend suite result,
if recorded elsewhere, must state its exact command and completion status.
No claim of full-suite success belongs in this addendum unless that run
completed and its output was preserved.
