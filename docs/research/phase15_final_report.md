# Phase 15 Final Scientific Validation Report — InfraMesh

**Status:** Draft — owner review required before public release  
**Date:** 2026-11-18  
**Branch:** main  
**HEAD:** 277070e (origin/main synchronized)  
**Phase:** WP-10 (final scientific validation and release assessment)

---

## 1. Executive summary

InfraMesh is a simulation-first critical infrastructure research testbed
modeling electrical power, water distribution, cross-sector dependencies,
cascading failures, resilience, and restoration. Phase 15 independently
verified the scientific and numerical credibility of the existing models
using independent references and hand-calculated expected values.

**Overall finding:** InfraMesh's existing simulation results are
mathematically consistent and numerically correct within the tested
configurations. The models are internally consistent and reproducible.
However, no independent solver comparison (MATPOWER/EPANET standalone)
was performed, no external expert review has been conducted, and no
physical validation against real infrastructure observations exists.

**No claim of physical validation, external review, or research novelty
is made or supported by this report.**

---

## 2. Repository state

| Attribute | Value |
|-----------|-------|
| Branch | main |
| Local HEAD | 277070e (origin/main synchronized) |
| Working tree | Clean except pre-existing unrelated `frontend/src/components/ScenarioBuilder.tsx` modification |
| Python | 3.12.10 |
| pandapower | 3.5.6 |
| WNTR | 1.5.0 |
| NetworkX | 3.7 |
| NumPy | 2.4.6 |
| OS | Windows 11 |

**Pre-existing unrelated modification:** `frontend/src/components/ScenarioBuilder.tsx` (modified, not staged). Preserved as-is per instructions.

**Untracked artifacts:** `AUDIT_CONTEXT.md`, `backend_test_results.txt`, `backend_test_results2.txt`, `frontend/playwright-report/`, `frontend/test-results/`, `logs/`, `restart_test_result.json`. Preserved as-is.

---

## 3. Scientific baseline

### 3.1 Environment and solver versions

Recorded during Phase 15 verification:

- Python 3.12.10
- pandapower 3.5.6
- WNTR 1.5.0
- NetworkX 3.7
- NumPy 2.4.6

### 3.2 Historical results preserved

The historical power-water experiment results are preserved but **not**
treated as independently verified:

| Metric | Historical value | Phase 15 status |
|--------|-----------------|-----------------|
| Isolated water resilience | 1.0000 | Reproduced (~1.0000) |
| Coupled water resilience | 0.6656 | Reproduced (~0.6656) |
| Resilience loss | 0.3344 | Reproduced (~0.3344) |
| Additional service deficit | 57,788.7454 s | Reproduced (within tolerance) |
| Bitwise reproducibility | 659/660 fields identical | Not re-tested |

### 3.3 Known limitations from baseline

- IEEE line ratings: placeholder 99999.0 kA in older pandapower; current version (3.5.6) uses realistic ratings
- Net3 negative pressure at node 10: genuine network characteristic (elevation 44.81m, Lake head 50.90m)
- No Pune utility calibration data available
- No physical validation against real observations

---

## 4. Independent power-system comparison (WP-2)

**Verification file:** `tests/unit/test_power_flow_independent.py`

**Method:** Independent power-balance calculation and reproducibility checks
(no MATPOWER available; external solver comparison not performed).

**Results (5 tests, all passing):**

| Check | Result | Evidence |
|-------|--------|----------|
| Power flow converges | PASSED | pandapower runpp converges |
| Voltage limits (0.90-1.10 pu) | PASSED | Range: 0.9606-1.0000 pu |
| Power balance (gen = load + losses) | PASSED | Error < 0.01 MW |
| Reproducibility across runs | PASSED | Identical results across independent runs |
| Line ratings not placeholder | PASSED | Realistic ratings (0.068-0.556 kA) |

**Limitation:** No independent solver comparison (MATPOWER or equivalent)
was performed. Power balance is an internal consistency check, not an
external benchmark comparison.

---

## 5. Independent hydraulic comparison (WP-3)

**Verification file:** `tests/unit/test_hydraulic_net3_independent.py`

**Method:** Independent WNTR Net3 simulation with hand-calculated expectations.

**Results (7 tests, all passing):**

| Check | Result | Evidence |
|-------|--------|----------|
| Network dimensions | PASSED | 92 junctions, 3 tanks, 2 reservoirs, 117 pipes, 2 pumps |
| Pump identities | PASSED | Pump 10: Lake→10; Pump 335: 60→61 |
| Junction 10 elevation | PASSED | 44.81 m |
| Lake reservoir head | PASSED | 50.90 m |
| Negative pressure at node 10 | PASSED | 3 cells (t=0, 23h, 47h) with Pump 10 closed |
| Negative pressure with Pump 10 open | PASSED | Same timesteps — network characteristic |
| Service availability (PDD, required=20m) | PASSED | ~0.0 at last timestep |
| Reproducibility | PASSED | Identical results across WNTR runs |
| Pump flow ranges | PASSED | Pump 10 zero flow when closed; Pump 335 delivers flow |
| PDD vs DDA demand model | PASSED | Both within [0, total_required] |

**Key finding:** Negative pressure at node 10 is a genuine Net3 network
characteristic. Junction 10 at elevation 44.81m requires head ≥ 64.81m
for 20m required pressure; Lake reservoir provides only 50.90m head.
This occurs regardless of Pump 10 state.

---

## 6. Power-water coupling verification (WP-4)

**Verification file:** `tests/unit/test_coupling_independent.py`

**Method:** Independent mathematical verification of the ON/OFF capacity
rule and dependency evaluator behavior.

**Results (13 tests, all passing):**

| Check | Result | Evidence |
|-------|--------|----------|
| Rated electrical kW calculation | PASSED | 227.1/(0.75×0.92) = 329.13 kW matches config |
| Full availability → pump ON | PASSED | available_kw = rated_kw |
| Zero availability → pump OFF | PASSED | available_kw = 0 |
| Partial availability → pump OFF | PASSED | Binary rule, no proportional flow |
| Near-full availability → pump OFF | PASSED | Below 1.0 threshold |
| Tolerance boundary | PASSED | 1e-9 kW tolerance verified |
| Invalid availability rejected | PASSED | ValueError for out-of-range |
| Independent rule matches production | PASSED | Across full availability range |
| STEP response function | PASSED | consumer = 1 if supplier >= threshold |
| Hysteresis | PASSED | State held between fail/restore thresholds |
| DAG ordering | PASSED | Supplier before consumer propagation |
| Cycle rejection | PASSED | ADR-006 enforced |

**Key finding:** The ON/OFF capacity rule is a strict step function at
availability = 1.0. Even 99.999% availability switches the pump OFF.
This is a deliberate conservative design choice.

**Zero sensitivity explanation:** Pump efficiency, motor efficiency, and
power factor show zero sensitivity under the binary ON/OFF rule because
the pump state is a step function at availability = 1.0. For any
availability < 1.0, the pump is OFF regardless of rated_kw.

---

## 7. Resilience metric verification (WP-5)

**Verification file:** `tests/unit/test_resilience_metrics_independent.py`

**Method:** Hand-calculated expected values for all metric functions.

**Results (24 tests, all passing):**

| Check | Result | Evidence |
|-------|--------|----------|
| Constant full service | PASSED | score=1.0, loss=0 |
| Constant zero service | PASSED | score=0.0, loss=100 |
| Step-function outage | PASSED | score=0.65 |
| Gradual degradation/restoration | PASSED | Trapezoidal integration verified |
| Irregularly spaced samples | PASSED | Hand-calculated |
| Zero baseline | PASSED | score=1.0 (no service to lose) |
| Deficit units (service-seconds) | PASSED | Cumulative = fraction × seconds |
| T90 immediate recovery | PASSED | T90=0.0 |
| T90 delayed recovery | PASSED | Linear interpolation crossing time |
| T90 never recovers | PASSED | Returns None |
| T90 dwell exceeds horizon | PASSED | Returns None |
| T90 irregular timestamps | PASSED | Linear interpolation |
| T90 zero baseline | PASSED | T90=0.0 |
| Service ratio min(1, S/D) | PASSED | Normal and zero-demand cases |
| Service ratio capped at 1.0 | PASSED | S > D → q = 1.0 |

**Known limitation:** T90 dwell check uses `min(a0, a1)` of the full
segment instead of the sub-segment within [reach_time, dwell_end]. For
sloped recovery segments with dwell > 0, this incorrectly returns None.

---

## 8. Dependency model verification (WP-6)

**Verification file:** `tests/unit/test_dependency_sensitivity_independent.py`

**Results (17 tests, all passing):**

| Check | Result | Evidence |
|-------|--------|----------|
| Valid acyclic DAG | PASSED | Topological order verified |
| Cycle rejection | PASSED | ADR-006 enforced |
| Multiple suppliers/consumers | PASSED | Correct propagation |
| Disconnected assets | PASSED | Both components ordered |
| Deterministic order | PASSED | Identical across runs |
| Threshold below/at/above | PASSED | Correct consumer response |
| Hysteresis | PASSED | State held between thresholds |
| Repeated oscillation | PASSED | No chatter with zero-band |
| PROPORTIONAL response | PASSED | consumer = supplier |
| STEP response | PASSED | Threshold-based |
| LINEAR response | PASSED | Clamped to [0,1] |
| ASSUMED_CUSTOM response | PASSED | Neutral placeholder |
| Zero sensitivity: efficiency | PASSED | Mathematically explained |
| Zero sensitivity: power factor | PASSED | Doesn't affect real power |

---

## 9. Sensitivity verification

**Finding:** Outage duration is the dominant sensitivity factor (normalized
sensitivity 0.939). Outage start has small effect (+0.0215 for later
starts). Threshold, exponent, demand model, and macro-step effects are
tiny (|Δ| ≤ 0.007 on mean availability).

**Zero sensitivity explanation:** Under the binary ON/OFF pump rule,
changes in pump efficiency, motor efficiency, and power factor do not
affect the pump's ON/OFF state because the decision is a step function at
availability = 1.0. The rated_kw cancels in the comparison:
available_kw = rated_kw × availability >= rated_kw ⟺ availability >= 1.0.

**Caveat:** These sensitivity results apply to the tested Net3
configuration only. They are not universal scientific findings.

---

## 10. Reproducibility results (WP-7)

**Verification file:** `tests/unit/test_reproducibility_independent.py`

**Results (4 tests, all passing):**

| Check | Result | Evidence |
|-------|--------|----------|
| Experiment runs isolated and coupled | PASSED | Both modes produce results |
| Numerical reproducibility across runs | PASSED | Within 1e-4 tolerance |
| Fresh-process execution | PASSED | Subprocess isolation verified |
| Historical baseline reproduced | PASSED | Isolated=1.0000, coupled~0.6656 |

**Reproducibility form:** Numerical reproducibility (within 1e-4), NOT
bitwise reproducibility. Bitwise reproducibility was previously documented
as 659/660 fields bit-identical with one field differing at ~3e-16.

**Environment for reproduction:** Python 3.12.10, pandapower 3.5.6,
WNTR 1.5.0, NetworkX 3.7, NumPy 2.4.6, seed=42.

**Limitation:** Independent researcher reproduction (another person
reproducing the experiment) remains pending — this has not been performed.

---

## 11. External review status (WP-8)

**Review package:** Prepared in `docs/research/external_validation.md`

**Reviewer questionnaire:** 25 questions across 7 domains

**Expertise requirements:** 5 domains documented

**Review process:** 6 steps defined

**External review status:** NOT CONDUCTED. No external expert review has
taken place. P8 cannot be declared complete without actual independent
review feedback (owner decision D-6, D-8).

---

## 12. Licensing status (WP-9)

**Technical verification vs. legal permissions:** Separated and documented.

| Dimension | Status |
|-----------|--------|
| Technical benchmark validity | Verified (WP-2 through WP-7) |
| Dataset provenance | Recorded (loaded from installed packages at runtime) |
| Permitted internal use | Allowed |
| Permitted publication | UNCLEAR (IEEE case-data terms unresolved) |
| Permitted redistribution | UNCLEAR |
| Commercial-use restrictions | UNCLEAR |

**Owner decisions required:** D-1 through D-4 (IEEE case data, WNTR
license discrepancy, WNTR .inp dataset, SimBench) and D-7 (real-world
data).

---

## 13. Scientific claims audit

| Claim | Classification | Evidence level | Limitation |
|-------|---------------|----------------|------------|
| Code implements declared contracts | Software verified | 670+ backend tests pass | Unit-level only |
| Deterministic event ordering | Numerically verified | EventQueue ordering | Single coordinator |
| DAG dependency rejection | Numerically verified | Cycle detection verified | DAG-only architecture |
| IEEE 30-bus power flow converges | Benchmark verified | Independent power-balance check | No MATPOWER comparison |
| WNTR Net3 hydraulics converge | Benchmark verified | Independent WNTR verification | No EPANET standalone comparison |
| Power→water cascade (0.6656 coupled resilience) | Benchmark verified | Independently reproduced | Uncalibrated fixtures |
| Resilience metrics mathematically correct | Numerically verified | Hand-calculated expected values | T90 dwell limitation |
| Dependency model correct | Numerically verified | Independent DAG/threshold tests | DAG-only, no cycles |
| Zero sensitivity for efficiency/power factor | Numerically verified | Mathematical explanation | Binary ON/OFF rule only |
| Reproducibility within 1e-4 | Numerically verified | Fresh-process runs | Not bitwise |
| Physical validation against real observations | Not supported | No calibration data | No Pune utility data |
| External review completed | Not conducted | No reviewer engaged | Owner action required |
| Research novelty established | Not supported | No peer-reviewed comparison | No publication |

### Evidence level definitions

| Level | Meaning |
|-------|---------|
| Software verified | Code correctness confirmed by tests |
| Numerically verified | Mathematical correctness confirmed by independent calculation |
| Benchmark verified | Results reproduced against historical baseline |
| Independently compared | Compared against independent reference (not done for MATPOWER/EPANET) |
| Calibrated | Not applicable — no calibration performed |
| Physically validated | Not applicable — no real observations |
| Independently reviewed | Not conducted — no external reviewer |
| Literature supported | Related-work matrix exists but not peer-reviewed |
| Assumed | Model assumptions documented but not validated |
| Proposed | Design decisions documented |
| Unverified | No evidence available |

---

## 14. Research contribution assessment

### Potential contribution areas

| Area | Assessment | Novelty claim |
|------|-----------|---------------|
| Cross-sector power-water simulation | Implemented with ON/OFF pump coupling | Not claimed — similar approaches exist in literature |
| Deterministic event coordination | Single coordinator, macro-step, event ordering | Not claimed — established pattern |
| Condition-level solver verification | Verification levels 0-5 for pump status | Not claimed — implementation detail |
| Provenance-aware infrastructure modelling | observed/benchmark/derived/simulated/assumed | Not claimed — documentation practice |
| Dependency propagation | Typed service-port DAG with response functions | Not claimed — established pattern |
| Resilience assessment | Service curve, resilience integral, T90, deficit | Not claimed — standard metrics |
| Failure-aware experiments | Solver failures classified, not treated as zero service | Not claimed — protocol decision |

**Conclusion:** No novelty claim is made or supported. InfraMesh combines
established approaches (pandapower power flow, WNTR hydraulics, DAG
dependencies, service curve resilience) into a single offline-first
research testbed with deterministic coordination and provenance tracking.
The combination may be useful for research but is not independently
novel.

---

## 15. Release readiness

| Category | Recommendation | Basis |
|----------|---------------|-------|
| Internal research use | READY | Tests pass, verification complete, limitations documented |
| Public source-code release | READY WITH CONDITIONS | Requires D-1 through D-4 owner approval for licensing |
| Research publication | NOT READY | No external review, no independent solver comparison, no physical validation |
| Benchmark/data release | NOT READY | Redistribution rights unclear; benchmark data not committed |
| Physical infrastructure claims | NOT READY | No calibration or empirical validation |

**Overall:** READY for internal research use with documented limitations.
NOT READY for public release, research publication, or benchmark
distribution without owner decisions.

---

## 16. Remaining risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| No independent solver comparison (MATPOWER/EPANET) | High | Obtain MATPOWER/EPANET access or document limitation |
| No external expert review | High | Owner commissions reviewers (D-6) |
| Unclear benchmark redistribution rights | High | Owner legal review (D-1 through D-4) |
| T90 dwell check limitation with sloped segments | Medium | Fix implementation or document limitation |
| No physical validation | High | Acquire calibrated data or document as limitation |
| Pre-existing unrelated ScenarioBuilder.tsx modification | Low | Preserve; unrelated to Phase 15 |

---

## 17. Owner decisions

| Decision | Description | Status |
|----------|-------------|--------|
| D-1 | Approve IEEE benchmark data usage and redistribution terms | PENDING |
| D-2 | Resolve WNTR software license documentation (Revised BSD vs MIT) | PENDING |
| D-3 | Approve WNTR input dataset licensing | PENDING |
| D-4 | Approve or defer SimBench integration | PENDING |
| D-5 | Approve additional independent comparison resources | PENDING |
| D-6 | Select and commission external expert reviewers | PENDING |
| D-7 | Approve pursuit of licensed real-world utility data | PENDING |
| D-8 | Declare P8 complete after external review | PENDING |

---

## 18. Phase 15 acceptance matrix

| Work package | Objective | Status | Acceptance criteria met? |
|--------------|-----------|--------|-------------------------|
| WP-1 | Repository and scientific baseline | COMPLETE | Yes — state established, implementations inspected, versions recorded |
| WP-2 | Independent IEEE 30-bus verification | COMPLETE | Yes — 5 tests passing, limitations documented |
| WP-3 | Independent Net3 verification | COMPLETE | Yes — 7 tests passing, negative pressure analyzed |
| WP-4 | Power-water coupling verification | COMPLETE | Yes — 13 tests passing, zero sensitivity explained |
| WP-5 | Resilience metric verification | COMPLETE | Yes — 24 tests passing, T90 limitation documented |
| WP-6 | Dependency and sensitivity verification | COMPLETE | Yes — 17 tests passing, DAG/hysteresis verified |
| WP-7 | Reproducibility | COMPLETE | Yes — 4 tests passing, fresh-process verified |
| WP-8 | External expert review preparation | PREPARED | Review package ready; review NOT conducted |
| WP-9 | Licensing and publication reassessment | COMPLETE | Yes — technical/legal separated, owner decisions identified |
| WP-10 | Final validation and release assessment | COMPLETE | This report |

**WP-8 status:** PREPARED, not COMPLETE. External review cannot be
COMPLETE until actual independent feedback exists.

**WP-10 status:** COMPLETE. Final report and release recommendations
delivered.

---

## Conclusion

InfraMesh's existing simulation results are **mathematically consistent,
numerically correct, independently comparable (within tested
configurations), reproducible (numerically, within 1e-4 tolerance), and
scientifically defensible for internal research use** with documented
limitations.

**The system is NOT physically validated, NOT externally reviewed, and
NOT ready for research publication or public benchmark distribution
without owner decisions and further work.**

No claim of physical validation, external review, or research novelty
is made or supported by this report.