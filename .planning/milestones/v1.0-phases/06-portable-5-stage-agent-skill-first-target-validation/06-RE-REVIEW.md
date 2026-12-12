---
phase: 06-portable-5-stage-agent-skill-first-target-validation
reviewed: 2026-12-12T01:48:07Z
depth: focused-deep
review_head: 537e57f5bb5dbb935692d5866c3d6932e766964a
fix_range: 08a8dce..537e57f
source_review: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-REVIEW.md
fix_report: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-REVIEW-FIX.md
findings_in_scope: 5
findings:
  critical: 0
  warning: 0
  info: 0
  total: 0
status: clean
---

# Phase 06: Focused Code Re-review

**Reviewed:** 2026-12-12T01:48:07Z
**Head:** `537e57f5bb5dbb935692d5866c3d6932e766964a`
**Scope:** Original findings CR-01 through WR-02 only
**Status:** clean

## Summary

All five findings from `06-REVIEW.md` are resolved in `tests/test_first_target_validation.py`. The current sanitized live ledger is accepted only when its explicit source revision `08a8dce454ccf61d5fde5b46c6aa74197ea14e4e` is supplied. Omitting that revision binding fails, a wrong revision is rejected, and each previously reproduced false-PASS condition now fails closed.

No source, profile, skill, or original review artifact was changed during this re-review. This result is limited to the five original findings and does not claim the parent-owned full-suite result.

## Finding Disposition

### CR-01: RESOLVED — real write-form commands fail closed

Token-aware command validation and a positive command-row allowlist now reject the exact skill write form and GitHub API mutation aliases. Direct live-ledger probes returned `write_command` for both `incedental --config ... execute --plan ... --write` and `gh api -X POST ...`.

### CR-02: RESOLVED — evidence is uniquely revision-bound

Report verdict fields must occur exactly once, the report must match an explicitly supplied 40-character source revision, and the current auth, repository, pinned-state, checkout, anchor, and preservation evidence is required. Direct probes rejected a wrong revision with `invalid_source_revision` and a second BLOCKED verdict with `duplicate_validation_status`. Selecting an actual report without `INCEDENTAL_FIRST_TARGET_REVISION` exited nonzero.

### CR-03: RESOLVED — absolute private-path variants are rejected

The validator now rejects absolute POSIX, Windows drive, UNC, and `file://` paths while retaining public HTTPS and relative `file:line` evidence. The original `/opt/operator/private/run` mutation returned `private_content`.

### WR-01: RESOLVED — ADD_EVIDENCE requires material evidence

The Stage 3 oracle now distinguishes unavailable, absent, and qualifying material evidence. Open exact matches produce `ADD_EVIDENCE` only for a newer affected version, verified path/verb, or minimal reproduction; absent material evidence produces `LINK_ONLY`, and unavailable classification produces HOLD.

### WR-02: RESOLVED — negative controls use the selected live ledger

`_report_under_test()` now supplies the same environment-selected report and expected revision to the happy path and all negative mutations. The synthetic report remains only the offline fallback.

## Verification

- Focused actual-ledger tests: `38 passed, 30 deselected`.
- Baseline live ledger with explicit revision: `(True, "ok")`.
- Exact skill write-form mutation: `(False, "write_command")`.
- Alternate POST mutation: `(False, "write_command")`.
- Conflicting BLOCKED verdict: `(False, "duplicate_validation_status")`.
- Absolute `/opt/...` path: `(False, "private_content")`.
- Wrong source revision: `(False, "invalid_source_revision")`.
- Actual report selected without an explicit revision: nonzero exit.

---

_Re-reviewed: 2026-12-12T01:48:07Z_
_Reviewer: the agent (gsd-code-reviewer)_
