# External Review Plan — InfraMesh Research Validation

**Status:** Plan  
**Purpose:** Define how external review will be conducted before claiming research contributions.  
**Principle:** Novelty claims require systematic comparison with close comparators and independent review.

---

## 1. External Review Triggers

External review is required before:

- Claiming novelty over CityDigitalTwin or other comparators
- Publishing results from experiments E1-E5
- Making claims about dependency-aware recovery superiority
- Releasing versioned artifacts (P10)

---

## 2. Review Scope

The external reviewer should verify:

| Review Area | What to Check |
|---|---|
| Related-work matrix | Is `research/related_work_matrix.md` complete and accurate? Are close comparators (CityDigitalTwin, Wenzhou DT, etc.) properly characterized? |
| Novelty claim | Is any claimed novelty supported by systematic comparison? |
| Experimental protocol | Are experiments predeclared? Are outcomes, scenarios, seeds, policies recorded before running? |
| Statistical analysis | Are appropriate statistical methods used? Are confidence intervals and effect sizes reported? |
| Reproducibility | Can an independent reviewer recreate results from release artifacts and cited sources? |
| Provenance labels | Are synthetic/benchmark/assumed distinctions clear and honest? |
| Limitations | Are limitations honestly disclosed? |

---

## 3. Review Process

1. **Pre-review:** Author completes `research/related_work_matrix.md`, `research/statistical_analysis.md`, and `research/negative_results.md`.
2. **Reviewer selection:** Independent reviewer with expertise in infrastructure interdependency, resilience, or urban digital twins.
3. **Review period:** Minimum 2 weeks for reviewer to examine code, documents, and reproduce at least one result.
4. **Feedback:** Reviewer provides written feedback on novelty, validity, reproducibility, and limitations.
5. **Resolution:** Author addresses feedback or documents disagreement with rationale.
6. **Sign-off:** Reviewer acknowledges review completion (not necessarily agreement with all claims).

---

## 4. Reviewer Acknowledgement Template

```
External Review Acknowledgement

Reviewer: ___________________________
Affiliation: _________________________
Date: ______________________________

Scope reviewed:
- [ ] Related-work matrix (research/related_work_matrix.md)
- [ ] Statistical analysis plan (research/statistical_analysis.md)
- [ ] Negative results plan (research/negative_results.md)
- [ ] Experiment protocol (research/experiment_protocol.md)
- [ ] Code reproduction (at least one experiment run)

Novelty claim supported: [ ] Yes [ ] No [ ] Partially
Reproducibility verified: [ ] Yes [ ] No [ ] Partially
Limitations disclosed: [ ] Yes [ ] No [ ] Partially

Comments:
__________________________________________________
__________________________________________________

Reviewer signature: ___________________________
```

---

## 5. Relation to P8 Gate

P8 gate criteria (from `roadmap/master_roadmap.md`):

> Gate: paper-ready evidence; no unsupported novelty claim.

External review completion is required before P8 can be marked COMPLETE. Without external review, InfraMesh must not claim novelty or paper-readiness.

---

## 6. Current Status

As of this writing, external review has NOT been conducted. InfraMesh does NOT claim novelty or paper-readiness. All candidate contributions remain hypotheses pending systematic comparison and independent review.
