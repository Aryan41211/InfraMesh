# GitHub Actions Cost Optimization & Idle-Safe Configuration

**Project:** InfraMesh  
**Repository:** Aryan41211/InfraMesh  
**Branch:** main  
**Date:** 2026-11-18

---

## 1. Previous Workflow Configuration

Before optimization, the repository contained a single GitHub Actions workflow:

**File:** `.github/workflows/ci.yml`

| Attribute | Value |
|---|---|
| Name | CI |
| Triggers | `push` to `main`, `pull_request` to `main` |
| Jobs | `backend` (pytest + ruff), `frontend` (tsc + build + vitest) |
| Runners | `ubuntu-latest` for both jobs |
| Manual trigger | None (`workflow_dispatch` absent) |
| Path filtering | None — any change triggered full CI |
| Concurrency | None — superseded runs not cancelled |
| Job timeouts | None — jobs could run indefinitely |
| Python dependency caching | None |
| npm dependency caching | Enabled (`actions/setup-node@v4` with `cache: 'npm'`) |

**Cost impact:** Every push to `main` and every pull request triggered the complete backend + frontend test suite. Documentation-only changes (e.g., editing `docs/`) consumed the same Actions minutes as code changes. Multiple commits in rapid succession created overlapping, redundant runs with no cancellation.

---

## 2. Identified Background Execution Sources

| Source | Present? | Details |
|---|---|---|
| `.github/workflows/` | Yes | Single `ci.yml` workflow |
| Scheduled (`cron`) triggers | No | No scheduled workflows exist |
| `workflow_dispatch` | No (before) | No manual execution option |
| Dependabot | No | No `dependabot.yml` |
| CodeQL | No | No CodeQL configuration |
| Secret scanning | No | Not configured |
| GitHub Pages | No | Not configured |
| Vercel | No | No configuration found |
| Railway | No | No configuration found |
| Render | No | No configuration found |
| Docker/Compose | No | No Dockerfiles or compose files |
| Azure Pipelines | No | Not configured |
| CircleCI | No | Not configured |
| GitLab CI | No | Not configured |
| Jenkins | No | No Jenkinsfile |

**Conclusion:** The only source of GitHub Actions consumption in this repository is the single `ci.yml` workflow, triggered on every `push` and `pull_request` to `main`.

---

## 3. Schedules Removed or Retained

**No scheduled workflows existed** (no `schedule`/`cron` triggers), so nothing was removed.

**Retained (none applicable):** N/A — no schedules to retain.

---

## 4. Triggers Changed

| Trigger | Before | After | Reason |
|---|---|---|---|
| `push` to `main` | All paths trigger CI | Only source/config paths trigger CI | Prevent docs-only changes from consuming minutes |
| `pull_request` to `main` | All paths trigger CI | Only source/config paths trigger CI | Same as push |
| `workflow_dispatch` | Absent | Present | Enable manual execution on demand |

**Path filter included paths:** `src/**`, `tests/**`, `pyproject.toml`, `requirements.txt`, `frontend/**`, `.github/workflows/ci.yml`

**Explicitly excluded (will NOT trigger CI):** `docs/**`, `*.md`, `AUDIT_CONTEXT.md`, `*.txt`, `logs/**`, `outputs/**`, `frontend/playwright-report/**`, `frontend/test-results/**`, `*.json` (except lockfiles), `ops/**`, `scripts/**`

---

## 5. Manual-Only Workflows

**CI (`ci.yml`):** Now supports manual execution via `workflow_dispatch`. The full validation suite (backend tests + ruff + frontend type check + build + tests) can be triggered manually from the GitHub Actions tab ("Run workflow" button) when complete validation is desired.

---

## 6. Automatic Workflows (Retained)

**CI (`ci.yml`):** Still runs automatically on `push` and `pull_request` to `main`, but only when changes affect source code, tests, configuration, or the workflow itself. Documentation-only changes no longer trigger automatic CI.

---

## 7. Path Filtering Decisions

**Included paths (trigger CI):**
- `src/**` — application source code
- `tests/**` — test suites
- `pyproject.toml` — Python project configuration
- `requirements.txt` — Python dependencies
- `frontend/**` — frontend source and configuration
- `.github/workflows/ci.yml` — CI workflow itself

**Rationale:** Changes to these paths can affect test results, lint status, build output, or CI behavior. Changes outside these paths (documentation, logs, outputs, ops scripts, etc.) do not affect test correctness and should not consume Actions minutes.

---

## 8. Concurrency Decisions

**Concurrency group:** `ci-${{ github.ref }}`  
**Cancel-in-progress:** `true`

When a new push or PR update arrives for the same ref, any in-progress or queued CI run for that ref is cancelled. This prevents redundant, superseded runs from consuming minutes.

**Not cancelled:** Production deployments or release processes (none exist in this repository).

---

## 9. Caching and Timeout Optimizations

| Optimization | Before | After |
|---|---|---|
| Python dependency caching | None | `actions/cache@v4` on `~/.cache/pip`, keyed by `requirements.txt` hash |
| npm dependency caching | Enabled | Unchanged (already present) |
| Backend job timeout | None | 30 minutes |
| Frontend job timeout | None | 20 minutes |

**Cache key:** `${{ runner.os }}-pip-${{ hashFiles('requirements.txt') }}` with restore-key `${{ runner.os }}-pip-` for partial matches.

**No mutable simulation outputs cached:** Scientific reproducibility is preserved — only dependency installation is cached, never results.

---

## 10. Security Automation Retained

| Security feature | Present before | Present after | Action |
|---|---|---|---|
| Dependabot | No | No | Not applicable |
| CodeQL | No | No | Not applicable |
| Secret scanning | No | No | Not applicable |
| Dependency review | No | No | Not applicable |

**No security automation was disabled.** This repository had no security workflows configured prior to optimization. If security scanning is desired in the future, it can be added without conflicting with the idle-safe configuration.

---

## 11. External Services Identified

| Service | Configured? | Connected to repo? | Action taken |
|---|---|---|---|
| Vercel | No | N/A | None |
| Railway | No | N/A | None |
| Render | No | N/A | None |
| GitHub Pages | No | N/A | None |
| Docker/Compose | No | N/A | None |
| Cloud deployment hooks | No | N/A | None |

**No external deployment services were found or modified.** The repository is local-only with no cloud deployment integrations.

---

## 12. Known Cost Limitations

| Limitation | Explanation |
|---|---|
| Account-level usage attribution | The 2,711 minutes reported (90.37% of 3,000 monthly) may span multiple repositories. This repository's contribution cannot be isolated from repo-level data alone. Check GitHub Settings → Billing & licensing → Usage → Actions for account-wide attribution. |
| Cannot test GitHub-hosted execution | Workflow syntax was validated locally (YAML parse), but GitHub-hosted workflow execution was not actually tested. |
| Push + PR duplication remains | Both `push` and `pull_request` still trigger CI. This is intentional: PRs from forks need CI validation before merge. Path filtering reduces but does not eliminate this duplication. |

---

## 13. How to Manually Run Each Workflow

### Complete validation (all checks)

1. Go to https://github.com/Aryan41211/InfraMesh/actions
2. Select the "CI" workflow
3. Click "Run workflow" → select `main` branch → click "Run workflow"

This executes:
- Backend: pytest test suite + ruff lint check
- Frontend: TypeScript type check + Vite production build + vitest test suite

### Backend tests only

Locally:
```powershell
set PYTHONPATH=src
python -m pytest tests/ -q
```

### Frontend checks only

Locally:
```powershell
cd frontend
npm ci
npx tsc --noEmit
npm run build
npm test
```

### Ruff lint check

Locally:
```powershell
set PYTHONPATH=src
pip install ruff==0.14.5
ruff check src/ tests/ ops/
```

---

## 14. How to Perform Complete Scientific Validation

For the full scientific validation suite (independent verification tests from Phases 15-16):

```powershell
set PYTHONPATH=src
python -m pytest tests/unit/test_power_flow_independent.py `
  tests/unit/test_hydraulic_net3_independent.py `
  tests/unit/test_coupling_independent.py `
  tests/unit/test_resilience_metrics_independent.py `
  tests/unit/test_dependency_sensitivity_independent.py `
  tests/unit/test_reproducibility_independent.py -v
```

This runs 79 independent verification tests covering power flow, hydraulics, coupling, resilience metrics, dependency modelling, and reproducibility.

---

## 15. How to Investigate Future GitHub Actions Usage

1. **Repository workflow runs:** https://github.com/Aryan41211/InfraMesh/actions
2. **Account-level billing:** GitHub Settings → Billing & licensing → Usage → Actions
3. **Identify top consumers:** Sort workflow runs by duration to find the most expensive jobs
4. **Check runner OS:** Ubuntu (standard) vs Windows vs macOS (macOS consumes 2x minutes)
5. **CLI read-only commands:**
   ```bash
   gh run list --limit 20 --json databaseId,name,status,createdAt,updatedAt,event
   gh run view <RUN_ID> --json jobs
   ```

---

## 16. Operational Policy Summary

| Situation | Action |
|---|---|
| Normal development (code changes) | CI runs automatically on push/PR if source/test/config files changed |
| Documentation-only edits | No CI triggered — save Actions minutes |
| Want full validation | Manually trigger "CI" workflow from Actions tab |
| Multiple rapid commits | Concurrency group cancels superseded runs automatically |
| Job appears stuck | Job times out after 30 min (backend) or 20 min (frontend) |
| Deployment | No deployment workflow exists — no action needed |

---

## 17. Changes Made

| File | Change | Reason |
|---|---|---|
| `.github/workflows/ci.yml` | Added `workflow_dispatch`, path filtering, concurrency group, timeouts, Python caching | Reduce unnecessary CI execution; enable manual control; cancel superseded runs; cache dependencies; bound job duration |

**No application code was modified.** No user-owned changes were touched.

---

## 18. Git Evidence

| Commit | File | Message |
|---|---|---|
| `5d8a2e5` | `.github/workflows/ci.yml` | `chore(ci): add manual trigger, path filtering, concurrency, timeouts, and caching` |

**Final HEAD:** `5d8a2e5` (synchronized with `origin/main`)

**Pre-existing unrelated modification preserved:** `frontend/src/components/ScenarioBuilder.tsx` (modified, not staged)

**Untracked artifacts preserved:** `AUDIT_CONTEXT.md`, `backend_test_results.txt`, `backend_test_results2.txt`, `frontend/playwright-report/`, `frontend/test-results/`, `logs/`, `restart_test_result.json`

---

## 19. Remaining Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Account-level usage may span multiple repos | Medium | Check GitHub Settings → Billing for attribution |
| Push + PR duplication remains | Low | Path filtering reduces frequency; PR validation is needed for fork PRs |
| GitHub-hosted execution not tested | Low | YAML syntax validated locally; standard actions used |
| No security scanning configured | Low | Not a regression — none existed before; add if required |
