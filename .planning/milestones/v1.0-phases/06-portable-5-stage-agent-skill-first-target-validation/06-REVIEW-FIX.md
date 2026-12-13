---
phase: 06-portable-5-stage-agent-skill-first-target-validation
fixed_at: 2026-12-12T01:43:55Z
review_path: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 06: Code Review Fix Report

**Fixed at:** 2026-12-12T01:43:55Z
**Source review:** `.planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-REVIEW.md`
**Iteration:** 1

**Summary:**

- Findings in scope: 5
- Fixed: 5
- Skipped: 0

## Fixed Issues

### CR-01: The report gate accepts the skill's real write-form command

**Status:** fixed: requires human verification
**Files modified:** `tests/test_first_target_validation.py`
**Commit:** 9f3223e
**Applied fix:** Replaced substring matching with token-aware mutation checks and a positive allowlist for the read-command ledger. Exact `--write`, GitHub API method aliases, and unknown command rows now fail closed.

### CR-02: Stale and contradictory evidence is accepted as a current PASS

**Status:** fixed: requires human verification
**Files modified:** `tests/test_first_target_validation.py`
**Commit:** a8e0d24
**Applied fix:** Added single-value verdict parsing, explicit source-revision binding, UTC timestamp parsing, required auth/repository/pinned/checkout fields, and paired preservation-evidence checks. No arbitrary freshness TTL was introduced.

### CR-03: The privacy validator accepts absolute private paths outside three prefixes

**Status:** fixed: requires human verification
**Files modified:** `tests/test_first_target_validation.py`
**Commit:** 12d8646
**Applied fix:** Added absolute POSIX, Windows drive, UNC, and `file://` path controls while preserving canonical public HTTPS links and relative `file:line` source evidence.

### WR-01: The Stage 3 test oracle invents ADD_EVIDENCE without material evidence

**Status:** fixed: requires human verification
**Files modified:** `tests/test_first_target_validation.py`
**Commit:** 992cf0f
**Applied fix:** Added an explicit material-evidence decision. Open exact matches select `ADD_EVIDENCE` only for the three accepted evidence categories, use `LINK_ONLY` when no material evidence exists, and hold when the decision is unavailable.

### WR-02: Negative report controls mutate a fabricated report, not the live ledger

**Status:** fixed: requires human verification
**Files modified:** `tests/test_first_target_validation.py`
**Commit:** 537e57f
**Applied fix:** Centralized report selection so acceptance and every negative mutation use the exact environment-selected ledger, with the synthetic report retained only as the offline fallback.

## Verification

Verification ran in the isolated review-fix worktree.

- Pre-fix controls reproduced all five findings against the actual sanitized ledger at source revision `08a8dce454ccf61d5fde5b46c6aa74197ea14e4e`.
- Offline focused test file: 68 passed.
- Actual-ledger focused test file with `INCEDENTAL_FIRST_TARGET_REPORT` and `INCEDENTAL_FIRST_TARGET_REVISION`: 68 passed.
- Strict mypy on the owned test file: passed.
- Ruff lint and format check on the owned test file: passed.
- `git diff --exit-code 08a8dce -- src profiles skills`: empty.
- The full locked suite and independent re-review remain parent-owned follow-up checks.

---

_Fixed: 2026-12-12T01:43:55Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_
