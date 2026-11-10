# agents.md — InfraMesh Instructions for OpenCode

These project rules are intended for OpenCode. Do not assume `CLAUDE.md` is automatically loaded.

## 1. Session context

Read in this order: (1) this file; (2) `readme.md` and `governance/project_status.md`; (3) `governance/decisions.md` and the active roadmap phase; (4) only the relevant design/data/security/research/test documents; (5) the exact code and tests involved. Do not rescan the whole repository for a narrow task. Expand inspection only when dependencies or risk require it. Never infer unseen repository state.

## 2. Scope and truth

- InfraMesh is a simulation-first research testbed until real data integration, lifecycle synchronization and validation justify a stronger digital-twin claim.
- OSM geography, benchmark utility networks and synthetic assets are distinct layers with explicit provenance. Never imply benchmark/synthetic topology is actual Pune infrastructure.
- No real SCADA/OT integration, control action, sensitive utility topology or exact critical-asset disclosure is in scope.
- Do not introduce ML, live telemetry, microservices, Kafka, Kubernetes, Redis, SUMO or 3D rendering before a phase gate approves the need.
- Do not claim novelty before a systematic related-work review.

## 3. Mandatory task workflow

1. Confirm active phase, task and acceptance criteria.
2. Inspect exact target files, Git branch/status and latest commit.
3. Write a short plan; make the smallest coherent change.
4. Add/update tests and provenance/security documentation where applicable.
5. Run targeted tests first, then the required phase regression suite; record exact commands and observed outcomes.
6. Run `git diff --check`; inspect the complete diff and staged file list. Ensure no secrets, datasets or unintended generated files are staged.
7. **One-file Git discipline:** after each individual file creation/modification, validate that file, inspect its diff, make a focused Conventional Commit and push it to `main` before moving to the next file whenever remote and credentials are available. Do not batch unrelated files. If files cannot safely be committed independently, explain the dependency and seek approval before batching. If push is unavailable, report the blocker and do not claim synchronization.
8. Use `main` only by default. Do not create/switch/merge branches unless explicitly instructed. Never force-push, rewrite shared history or reset user work.
9. Finish with technical summary, plain-English summary, changed files, tests, commit/push status, limitations and one next task.

Never claim a test passed unless it was run. Never claim a push succeeded unless confirmed by Git.

## 4. OpenCode safety

- Keep approval prompts enabled for edits, shell commands, network operations and Git push.
- Do not run `opencode --auto` or `opencode run --auto` for repository-changing work.
- Do not run destructive commands (`rm -rf`, `git reset --hard`, `git clean -fdx`, force push, database drop/truncate) without explaining target and obtaining explicit approval.
- Do not read `.env`, credentials, SSH keys, browser profiles or unrelated external files. Use placeholders in `.env.example`.
- Inspect untrusted scripts before execution.

## 5. Research/data standards

- Verify current URLs, release versions, API status and license terms before adoption.
- Record source title, owner/authors, canonical URL/DOI, access date, version/date, license, verification depth and what was actually read.
- Distinguish full text reviewed from metadata/abstract, repository README and unverified link.
- Preserve license/attribution files; package licenses do not automatically cover bundled datasets.
- Never scrape OSM standard tile servers or bulk-download their tiles for offline use.
- Transformations must be scripted, versioned and reproducible; record input/output hashes.

## 6. Engineering standards

- Prefer a modular monolith with typed domain boundaries; keep solver adapters independent from API/UI.
- Use SI units internally and explicit unit/time-support metadata at every boundary. Reject ambiguity.
- Simulation time and wall-clock time are separate. Only the co-simulation coordinator owns simulation macro-time.
- Stochastic scenarios accept explicit seeds. Persist seeds, config hashes, solver/software versions and dataset hashes.
- MVP dependency graph is a DAG; reject cycles until an approved bounded coupling algorithm exists.
- Physical accuracy claims require calibration/validation evidence.
- Test failure modes, invalid inputs, units, provenance, authorization and reproducibility—not only happy paths.

## 7. Completion report

### Technical summary
Implementation/design, files/interfaces, exact tests and outputs, commit/push status, remaining risks.

### Plain-English summary
What changed and why it matters, without unexplained jargon.

### Next task
One concrete task aligned with the active phase.

## 8. Mandatory Git workflow (GIT_WORKFLOW.md)

Every OpenCode session must follow the permanent Git workflow documented in `GIT_WORKFLOW.md`:

- Branch: `main` only. No feature, dev, bugfix, or temporary branches.
- Commit after every completed, coherent task using Conventional Commits (`type(scope): description`).
- Stage only intended files; never `git add .` blindly.
- Push every verified commit to `origin/main`; verify `HEAD == origin/main`.
- No force-push, no history rewriting, no destructive resets.
- Never commit secrets, credentials, `.env`, virtual environments, or generated noise.

Before ending a session, confirm the latest commit and push status are reported.
