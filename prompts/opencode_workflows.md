# OpenCode Prompt Library

Use one bounded prompt at a time. Root `agents.md` always applies.

## P0 source/license audit

```text
Perform P0 only. Read agents.md, governance/project_status.md, governance/project_charter.md,
governance/decisions.md, roadmap/master_roadmap.md, DATA/* and references/source_audit.md.
Verify candidate benchmark datasets, licenses, software versions and OS support.
Produce the P0 evidence listed in governance/project_status.md. Do not implement product code.
Record access dates, versions, hashes and blockers. Never present benchmark or
synthetic assets as actual Pune infrastructure. Use main only, one file per
validated commit/push. Finish with technical/plain-English summaries and gate advice.
```

## One-file implementation task

```text
Task: [one behaviour/change]
Phase: [P#]
Target file: [one file preferred]
Read: agents.md, governance/project_status.md and [relevant ADR/design/test docs].
Constraints: no unrelated refactor; preserve public contracts; validate units and
provenance; add no dependency unless justified.
Acceptance criteria:
1. [...]
2. [...]
Tests: exact targeted tests and observed output.
Git: inspect main/status; edit one file; validate; diff review; Conventional Commit
and push before next file if possible. No branches/force-push.
Completion: technical/plain-English summary, tests, commit/push status, risks, next task.
```

## Read-only architecture review

```text
Do not edit files. Inspect only [target files] and relevant tests. Find defects in
correctness, units, timing, provenance, security, license, performance and
reproducibility. Rank Critical/High/Medium/Low. For each issue report file/line,
failure scenario, impact and minimum fix. Separate confirmed defects from unknowns.
```

## Add a domain adapter

```text
Implement only the [power/water/road] adapter for phase [P#]. Inspect current
canonical model and adapter contract first. Do not change coordinator/UI/other
adapters unless a concrete interface conflict requires it. Validate units and
solver versions. Add reference-case, invalid-input, non-convergence and deterministic
output tests. Do not hide warnings or convert failure to success.
```

## Dependency engine

```text
Implement typed DAG dependency evaluation only. Every edge has supplier/consumer
service ports, type, unit, response rule, threshold, delay, hysteresis, backup
capacity/endurance and provenance. Reject cycles with explicit path. Test insufficient
supply, backup depletion, restoration hysteresis, incompatible units and cycles.
Do not add cyclic fixed-point coupling or invent real dependency strengths.
```

## Experiment run

```text
Follow research/experiment_protocol.md. Use identical scenarios/seeds/resources
for each policy. Store run manifests with input hashes and software versions.
Report raw outputs, uncertainty, effect sizes, confidence intervals and limitations.
Do not select favourable cases or claim synthetic outcomes are empirical city findings.
```

## Bug fix

```text
Reproduce first. Identify smallest root cause and affected contract. Add a regression
test that fails before the fix. Make minimal code change; run targeted and related
regression tests; inspect diff/side effects. No unrelated refactor/dependency upgrade.
Report what was reproduced, fixed and actually verified; state remaining unknowns.
```
