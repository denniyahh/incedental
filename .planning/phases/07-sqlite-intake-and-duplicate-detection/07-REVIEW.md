---
phase: 07-sqlite-intake-and-duplicate-detection
reviewed: 2026-12-13T17:29:32Z
depth: deep
files_reviewed: 7
files_reviewed_list:
  - src/incedental/intake.py
  - src/incedental/intake_db.py
  - src/incedental/intake_match.py
  - src/incedental/intake_store.py
  - tests/test_intake_cli.py
  - tests/test_intake_db.py
  - tests/test_intake_matching.py
findings:
  critical: 1
  warning: 2
  info: 0
  total: 3
  necessity: 0
status: issues_found
---

# Phase 07 code review

## Summary

The deep review covered changes since `cb8d748` through `eb8a396` and the pending matching and test edits. The five earlier findings remain documented in `07-REVIEW-FIX.md`. The current edits address two additional cases, a second revision-only occurrence and a supplied diagnostic code when the linked issue has none. The committed matching modules returned pending on the second revision-only occurrence. The added tests passed in the working tree as part of the orchestrator's 69 intake tests. Neither edit resolves the findings below.

## Narrative Findings (AI reviewer)

### CR-03: Equivalent link rows let contradictory evidence attach to an issue

**BLOCKER**

**File:** `src/incedental/intake_store.py:223-250,308-315` and `src/incedental/intake_match.py:237-250`

**Issue:** A single issue can have distinct repository spellings for the same link. The contradiction check skips multiple rows, while the resolver sees one unique issue ID. A conflicting target then attaches to the wrong issue. On disposable SQLite stores, both the working tree and the matching modules loaded from `eb8a396` returned pending with one link for `example/lib#17`. Adding only the alias `https://github.com/example/lib.git` for the same issue and number changed a fresh submission with the same conflicting target to recurrence. This violates D-07 and persists the incorrect association.

**Fix:** Deduplicate normalized reference candidates by issue ID before both checks. Test conflicting and consistent submissions with two aliases of one issue, plus the existing ambiguity case with two distinct issues.

### WR-04: Malformed repository URLs escape the JSON result contract

**WARNING**

**File:** `src/incedental/intake_match.py:70-73` and `src/incedental/intake.py:209-215,438-451`

**Issue:** Validation accepts a nonempty repository string. With `https://[` the CLI exited 1 with a traceback ending in `ValueError: Invalid IPv6 URL`. The same check with `example/lib` exited 0. The committed matching modules also raised the exception. Callers lose the structured result for an unresolved reference.

**Fix:** Handle URL parsing errors in `normalize_repository` and return the existing unresolved sentinel. Exercise the CLI with a malformed reference and assert a pending receipt, no attachment and empty stderr.

### WR-05: Linux path expectations fail on macOS

**WARNING**

**File:** `tests/test_intake_db.py:270-286,479-552` and `src/incedental/intake_db.py:38-50`

**Issue:** Three tests unconditionally require Linux XDG or home paths. With an isolated home and absolute XDG path, selecting the Darwin branch in a Linux Python process returned the intended Library/Application Support path. Selecting Linux returned the XDG path. Neither test logic nor path selection differs at HEAD. A native macOS run remains unverified.

**Fix:** Explicitly select Linux in the XDG unit test. Branch subprocess expectations by platform and check that Darwin ignores XDG and respects the explicit database override.
