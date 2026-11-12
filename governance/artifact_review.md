# Artifact Review — InfraMesh

**Status:** Plan  
**Purpose:** Define how run artifacts, scenario definitions, and model outputs  
are reviewed before release.

---

## 1. What Requires Review

| Artifact | Reviewer | Criteria |
|---|---|---|
| Run manifests | Developer + Reviewer | Hash integrity, status, error class |
| Scenario definitions | Developer | Provenance labels, event validity |
| Model outputs | Developer + Reviewer | Numerical plausibility, unit consistency |
| Frontend build output | Developer | No sensitive data in bundles |
| Documentation | Reviewer | Accuracy, completeness, no unsupported claims |

---

## 2. Review Checklist

### 2.1 Run Manifest Review

- [ ] `run_id` is present and unique
- [ ] `scenario_hash` matches scenario definition
- [ ] `status` is `completed`, `failed`, or `cancelled`
- [ ] `error_class` is populated for failed runs
- [ ] `manifest_hash` is reproducible from committed content
- [ ] No sensitive data (passwords, keys, PII) in manifest

### 2.2 Scenario Definition Review

- [ ] `scenario_id` follows naming convention (`scenario:<name>`)
- [ ] All events have `provenance` class assigned
- [ ] No injection patterns in event parameters
- [ ] Horizon and macro-step are within limits
- [ ] Asset references exist in the domain model

### 2.3 Model Output Review

- [ ] Availability values are in [0, 1]
- [ ] Service curves are monotonic where expected
- [ ] T90 values are within horizon
- [ ] Deficit values are non-negative
- [ ] Units are consistent (kW, kPa, m³/h, s, m)

### 2.4 Frontend Build Review

- [ ] No secrets in build output (`grep -r "secret\|password\|key\|token"`)
- [ ] No internal file paths in error messages
- [ ] API endpoints point to configured backend
- [ ] CORS origins are restricted in production

---

## 3. Review Process

1. Developer completes self-review using this checklist
2. Reviewer independently verifies critical items
3. Discrepancies are resolved before release
4. Review is documented in `logs/review-<date>.md`

---

## 4. Release Gate (P9/P10)

No release is approved without:
- [ ] All security tests passing
- [ ] All unit tests passing (254+ tests)
- [ ] Frontend build succeeding
- [ ] Artifact review completed
- [ ] SBOM generated and reviewed
- [ ] Backup/restore procedure tested
