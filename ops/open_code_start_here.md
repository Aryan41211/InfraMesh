# OpenCode — Start Here

## Repository setup

1. Create/open the InfraMesh repository with root `agents.md`.
2. Place all pack folders at repository root; do not nest the whole pack inside another directory.
3. Keep Git on `main` only. Configure a remote when ready; do not create feature branches.
4. Read `readme.md`, `governance/project_status.md`, `governance/project_charter.md`, `governance/decisions.md` and `roadmap/master_roadmap.md`.
5. Review `ops/opencode_configuration.md` before changing permissions.

## First task: P0 only

Do not generate the application. First audit sources, licenses, compatibility and feasibility.

### Initial OpenCode prompt

```text
Read agents.md, readme.md, governance/project_status.md, governance/project_charter.md, governance/decisions.md,
roadmap/master_roadmap.md, data/data_strategy.md, data/data_sources_and_links.md,
data/licensing_and_attribution.md, references/source_audit.md and security/security.md.

We are in P0. Do not implement application code, database, API, frontend, ML, SUMO
or optimizer. Inspect repository state without rescanning unrelated files.

Produce P0 evidence: software compatibility matrix, exact candidate benchmark
networks and license review, MVP domain/units specification, co-simulation
feasibility spike, security review and phase-gate report. Verify current upstream
versions/licenses; record exact commands, URLs, versions, hashes and access dates.
Do not assume benchmark networks are Pune infrastructure. Do not invent license
or test success. Mark inaccessible checks BLOCKED with reason and next action.

Follow agents.md: one file, validate, inspect diff, focused Conventional Commit and
push to main when possible before next file. No branches or force-push. Finish with
technical and plain-English summaries, evidence paths, test results, commit/push
status and unresolved risks.
```

## After P0

Proceed one phase at a time. Each phase needs an explicit gate report and user acceptance before the next phase. Do not silently expand scope.

## Prompt discipline

Specify target phase, narrow task, relevant docs/files, constraints, acceptance tests, expected files, commands, Git discipline and completion report. Avoid “build everything” prompts.

## Context hygiene

Do not reread the entire pack for every small task. Reference AGENTS/README/PROJECT_STATUS plus only directly relevant documents. Update status and decisions when evidence changes. Treat generated content as unverified until checked.
