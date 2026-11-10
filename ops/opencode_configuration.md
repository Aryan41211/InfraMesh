# OpenCode Configuration and Safety

Check current official docs before copying configuration: schema and permission syntax can change. This is a conservative starting point, not a version-pinned config guarantee.

## Persistent instructions

- Keep project rules in root `agents.md`.
- OpenCode supports reusable project agents under `.opencode/agents/<name>.md` when they provide clear value.
- Do not assume OpenCode automatically reads `CLAUDE.md`.
- Avoid duplicate/conflicting project rule files; root AGENTS is the source of truth.

Official docs: https://opencode.ai/docs/ and https://opencode.ai/docs/agents

## Permissions

OpenCode permissions include `allow`, `ask` and `deny`. Keep edits/shell/network operations approval-gated in an unfamiliar project. Verify the exact config schema against the installed version.

Illustrative conservative config (validate before use):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "*": "ask"
  }
}
```

Do not add broad shell permission simply to reduce prompts. Restrict any auto-allowed command to harmless, specific read-only operations where supported.

## Auto mode warning

Do not use `opencode --auto` or `opencode run --auto` for repository-changing work. Auto mode can approve permission requests not explicitly denied. Keep human review for edits, shell execution, installs, deletes and Git pushes.

## Optional reviewer agent

Only add subagents when useful. Example `.opencode/agents/reviewer.md`:

```markdown
---
description: Reviews InfraMesh changes without editing files
mode: subagent
---
Review changes for correctness, scope, units, provenance, security, licenses,
reproducibility and regressions. Do not edit or run mutating commands. Report
severity, file/line references, failure scenario and minimal fix.
```

The example prompt alone is not a permission boundary. Configure explicit read-only permissions supported by the exact OpenCode version and test them.

## Secrets and Git

- `.env.example` contains placeholders only; real `.env` is ignored.
- Never paste/commit secrets; inspect staged diff before commit.
- Keep data, caches and generated outputs out of Git unless explicitly approved/license-safe.
- Main branch only. One file at a time: validate → diff review → commit → push.
- Never force-push or rewrite history. Report failed push exactly; do not claim synchronization.

## Official docs

- https://opencode.ai/docs/
- https://opencode.ai/docs/permissions
- https://opencode.ai/docs/agents
