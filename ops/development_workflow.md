# Development Workflow

## Phase-based work

Work only on tasks in the approved phase. The agent may identify future needs but must not implement them early.

## Task lifecycle

1. Read project status, decisions and active phase gate.
2. Inspect exact target files, Git state and related tests.
3. Write acceptance criteria and a minimal plan.
4. Change one file; validate and inspect its diff.
5. Make a focused Conventional Commit and push to `main` when remote/credentials permit.
6. Continue to the next file only after the previous one has been validated/committed.
7. Run full phase tests and publish a gate report.

If files are inseparable (e.g. code and required migration), explain why and obtain approval before a combined commit; one file per commit is the default.

## Git rules

- `main` only unless explicitly instructed otherwise.
- No feature/bugfix/experiment branches by default.
- No force push, rebase of shared history, history rewrite or destructive reset.
- Before push, inspect status, upstream, identity and diff.
- If remote/credentials unavailable, state clearly; do not claim it was pushed.

## Commit format

`<type>(<optional-scope>): <imperative summary>`

Examples: `docs: add P0 source audit record`; `feat(simulation): add deterministic event ordering`; `fix(dependencies): reject cyclic graph`; `test(water): verify hydraulic output units`.

## Quality commands

Adapt to the actual repository and record exact commands/versions:

```bash
git status --short --branch
git diff --check
git diff -- path/to/file
pytest -q
```

Do not state a test passed unless command was run and result observed. Separate targeted and regression outcomes.

## Dependencies and data

- Pin top-level/transitive dependencies with appropriate lockfiles.
- Check native wheel compatibility for EPANET/WNTR, GeoPandas, Shapely, PROJ/GDAL and target OS.
- Upgrade one dependency at a time where practical.
- Run vulnerability/license scans before release and review findings.
- Keep raw datasets outside Git by default; store hashes/retrieval instructions.
- Never commit secrets, personal data or sensitive coordinates.

## Review checklist

Correctness, scope, units, CRS, provenance, failure handling, security, licensing, performance, tests, docs, migration, rollback and reproducibility.
