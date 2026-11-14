# Issue Process — InfraMesh

**Status:** Plan  
**Purpose:** Define how issues, bugs, and feature requests are tracked  
and resolved for InfraMesh.

---

## 1. Issue Types

| Type | Description | Example |
|---|---|---|
| Bug | Incorrect behavior, crash, or wrong output | "T90 returns 0 when service starts at baseline" |
| Feature | New capability or enhancement | "Add water tank level visualization" |
| Security | Vulnerability or data exposure | "API returns stack trace on 500 error" |
| Documentation | Missing or incorrect docs | "Installation guide missing Windows steps" |
| Reproducibility | Non-deterministic behavior or hash mismatch | "Content hash differs across runs" |
| Question | Usage or clarification request | "How to add a new domain adapter?" |

---

## 2. Issue Lifecycle

```
Open → In Progress → Resolved → Closed
                     ↓
                 Reopened (if regression)
```

### 2.1 Opening an Issue

Include:
- Clear title and description
- Steps to reproduce (for bugs)
- Expected vs actual behavior
- Environment (Python version, Node version, OS)
- Relevant logs or screenshots
- Provenance of any data involved

### 2.2 Assigning and Prioritizing

| Priority | Definition | SLA |
|---|---|---|
| Critical | Data loss, security compromise, incorrect system behavior | 24 hours |
| High | Major functional or correctness defect | 1 week |
| Medium | Significant quality or reliability problem | 2 weeks |
| Low | Minor defect or improvement | 1 month |
| Informational | Limitation, recommendation, future opportunity | Next release |

---

## 3. Contribution Process

1. Fork the repository
2. Create a feature branch from `main`
3. Implement changes with tests
4. Run full test suite
5. Commit with Conventional Commits
6. Push to your fork
7. Open a pull request
8. Maintainer reviews and merges

All commits must use Conventional Commits format:
```
type(scope): description
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`, `perf`, `security`

---

## 4. Security Issues

Report security issues privately to the project maintainer. Do not
disclose vulnerabilities publicly until they are patched and released.

---

## 5. Provenance and Update Policy

All changes to InfraMesh must preserve provenance:

- Source code changes: Git commit with author and timestamp
- Data changes: File hash and source dataset reference
- Model changes: Schema version increment
- Dependency changes: Version and license recorded in SBOM

Updates are applied through:
1. Pull request review
2. Maintainer approval
3. Merge to `main`
4. Tag and release (if versioned)
