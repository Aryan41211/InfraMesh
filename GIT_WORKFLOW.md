# InfraMesh Git Workflow Policy

**Permanent, mandatory Git workflow for every OpenCode session.**  
Stored in the repository so it is versioned and followed automatically.

## 1. Repository state

- Branch: `main` only. No feature, dev, bugfix, experimental, or temporary branches.
- One remote: `origin` pointing to the InfraMesh GitHub repository.
- No force-push, no history rewriting, no destructive resets.

## 2. Required workflow after every completed task

Follow this exact sequence:

1. **Inspect changes.** `git status`, `git diff`, `git log --oneline -5`.
2. **Run tests/validation.** Execute relevant tests, build checks, or Markdown/link checks.
3. **Review `git diff --check`.** Inspect the complete diff and staged file list.
4. **Check for noise.** No secrets, credentials, `.env`, virtual environments (`.venv/`, `.venv_p0/`), `__pycache__/`, temporary files, large datasets, or unintended generated files.
5. **Stage only intended files.** Never `git add .` blindly. Stage specific files.
6. **Create a Conventional Commit.** See section 4.
7. **Push to `origin/main`.** Verify the push succeeded (`git log --oneline -1` matches remote).
8. **Report.** Commit hash, push status, and what changed.

## 3. Commit frequency (strict)

Create a meaningful commit after every completed, coherent task:

- After one file change when it is a complete logical change.
- After two or three related file changes that form one indivisible implementation.

Do NOT:
- Wait until an entire phase is complete.
- Commit every keystroke.
- Create artificial commits to inflate count.
- Commit incomplete or knowingly broken changes.
- Separate files that must change together.

## 4. Commit message convention (Conventional Commits)

Format: `type(scope): concise description`

Allowed types: `feat`, `fix`, `refactor`, `test`, `docs`, `perf`, `build`, `ci`, `chore`, `security`.

Examples:

```
feat(cosim): implement deterministic event scheduler
fix(water): correct hydraulic adapter result mapping
test(power): add benchmark network validation tests
docs(research): document infrastructure interdependency findings
security(api): validate uploaded scenario archives
chore(deps): pin pandapower and WNTR versions
```

Rules:
- Professional, technically accurate, short, descriptive.
- Imperative mood ("add", not "added").
- Specific about what actually changed.
- Include a body when more explanation is needed: what, why, tested, what remains.
- Never claim completed what was only partially implemented.

## 5. Testing requirement

- Code changes: run relevant tests before committing.
- Documentation-only changes: run Markdown/link checks instead of application tests.
- Never claim a test passed unless it was run.
- Never push unverified or broken changes.

## 6. Push policy

Push every verified commit to `origin/main` as soon as practical.

Expected state after push: `HEAD == origin/main`.

If push fails (missing credentials, missing remote, network, remote divergence, branch protection, permissions): stop and explain the actual error. Preserve the local commit and report it is not yet on GitHub.

Never use `git push --force`, `--force-with-lease`, or history rewriting to bypass a conflict.

## 7. Branch policy

Use only `main`. Do not create other branches unless explicitly authorized.

## 8. `.gitignore` requirements

Exclude:
- `.venv/`, `.venv_p0/`, `venv/`, `env/`
- `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`
- `.env`, `.env.*`, credentials, private keys (`*.key`, `*.pem`, `*.secret`)
- IDE files (`.idea/`, `.vscode/`, `*.sublime-*`)
- OS files (`.DS_Store`, `Thumbs.db`)
- Large unapproved datasets, generated caches, temporary logs, model weights
- Local database files where appropriate

Do NOT ignore source code, tests, documentation, reproducibility manifests, or required small fixtures.

## 9. Security

Never commit credentials, secrets, tokens, or private keys. Use `.env.example` placeholders only. Do not read or commit `.env`, SSH keys, or browser profiles.

## 10. Persistent instructions

This file (`GIT_WORKFLOW.md`) is referenced from root `AGENTS.md` and `README.md`. Every future OpenCode session must follow it. Modifications to this policy require a Conventional Commit on `main`.
