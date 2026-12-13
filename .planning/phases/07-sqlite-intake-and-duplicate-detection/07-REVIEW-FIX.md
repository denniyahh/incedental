---
phase: 07-sqlite-intake-and-duplicate-detection
fixed_at: 2026-12-13T18:35:11Z
review_path: .planning/phases/07-sqlite-intake-and-duplicate-detection/07-REVIEW.md
iteration: 2
findings_in_scope: 8
fixed: 8
skipped: 0
status: all_fixed
---

# Phase 07: Code Review Fix Report

## Iteration 1 (#36)

**Fixed at:** 2026-12-13T16:19:45Z
**Source review:** `.planning/phases/07-sqlite-intake-and-duplicate-detection/07-REVIEW.md`
**Iteration:** 1

**Summary:**

- Findings in scope: 5
- Fixed: 5
- Skipped: 0
- Implementation head: `7ec11b37f3fa92162fa0093c478e82ecbc9a69ed`
- Tracking issue: `#36`

## Fixed Issues

### CR-01: Incomplete explicit references can attach despite contradictory identity

**Status:** fixed: requires human verification
**Files modified:** `src/incedental/intake_store.py`, `tests/test_intake_matching.py`
**Commit:** `e88b160`
**Applied fix:** Compare each supplied target, ecosystem, operation, diagnostic component,
condition, and code independently against the uniquely referenced issue. Missing dimensions remain
neutral; any supplied conflict leaves the observation pending as an unresolved reference.
**Negative control:** `test_linked_reference_rejects_each_supplied_identity_conflict` failed in all
three target-only, operation-only, and code-only cases before the fix (`3 failed`).
**Passing evidence:** The three conflict cases and the covered consistent-reference controls passed
after the fix.

### CR-02: Version independence bypasses explicit revision conflicts

**Status:** fixed: requires human verification
**Files modified:** `src/incedental/intake_match.py`, `tests/test_intake_matching.py`
**Commit:** `c8d5fe6`
**Applied fix:** Evaluate each issue or applicability coordinate independently. Version-independent
evidence covers only the version dimension; a supplied revision must match the same issue or
applicability coordinate. Guidance uses the same revision-aware applicability rule.
**Negative control:** Both fingerprint and reference variants of
`test_version_independence_does_not_cover_conflicting_revisions` returned `recurrence` before the
fix (`2 failed`).
**Passing evidence:** Matching independent revisions recur with scoped guidance, conflicting
revisions stay pending through both routes, and separately covered revisions recur without guidance
from another revision.

### WR-01: Complete revision-only failures can never create a canonical issue

**Status:** fixed: requires human verification
**Files modified:** `src/incedental/intake_match.py`, `src/incedental/intake_store.py`,
`tests/test_intake_cli.py`
**Commit:** `368d9c0`
**Applied fix:** Use one shared predicate that accepts a nonempty dependency version or dependency
revision for complete distinct evidence and pending-reason selection. The earlier unknown-coordinate
fixture now omits both coordinates.
**Negative control:** `test_log_revision_only_creates_and_replays_exact_receipt` returned `pending`
instead of `created` before the fix (`1 failed`).
**Passing evidence:** A revision-only report creates an issue, persists the revision with a null
version, and exact replay returns byte-identical receipt output without a second observation.

### WR-02: Preliminary replay lookup creates a database before derived provenance is screened

**Status:** fixed: requires human verification
**Files modified:** `src/incedental/intake.py`, `src/incedental/intake_db.py`,
`src/incedental/intake_store.py`, `tests/test_intake_cli.py`
**Commit:** `f30ac78`
**Applied fix:** Add an existing-only private-store open path using SQLite `mode=rw`, with no file
creation or migration. Absent stores now proceed through Git discovery and derived-value screening
before the definitive serialized open. Supported v1 stores remain inspectable and still migrate in
the writer path; schema and submission keys are rechecked under `BEGIN IMMEDIATE`.
**Negative control:** After isolating the expected safe rejection field,
`test_derived_provenance_rejection_does_not_create_database` failed because the rejected submission
left the database present (`1 failed`).
**Passing evidence:** The derived-provenance rejection leaves no database. Existing-key replay and
conflict avoid Git, the equal/conflicting concurrent initializer control passes, and the v1 atomic
migration control preserves rows and receipt bytes.

### WR-03: The stale-read negative control does not exercise the production race

**Status:** fixed: requires human verification
**Files modified:** `tests/test_intake_db.py`
**Commit:** `7ec11b3`
**Applied fix:** Reuse one two-worker production assertion for the normal serialized CLI path and a
Unix subprocess fixture. The fixture preselects deterministic stale candidates behind an explicit
two-worker barrier and monkeypatches only the subprocess-local candidate selector; production code
contains no test hook.
**Negative control:** The previous manual control passed while disconnected from intake. Removing
only the stale-candidate injection from the replacement control made it fail with `DID NOT RAISE`
because the real serialized path correctly produced one issue (`1 failed`).
**Passing evidence:** With production behavior, the two workers yield `created` plus `recurrence`
for one issue. With deterministic stale selection, both yield `created`, two issues are persisted,
and the identical production assertion is proven to fail (`2 passed` for the paired controls).

## Verification

Verification ran in the isolated review-fix worktree
`.claude/worktrees/rf-07-203917-1797177852`, using
`/var/home/denniyahh/Github/incedental/.venv/bin/python` with `PYTHONPATH=$PWD/src` and that virtual
environment first on `PATH`.

- Focused intake bundle: `64 passed in 21.14s`.
- Full integrated suite at implementation head `7ec11b3`, bounded by 300 seconds:
  `928 passed, 4 skipped, 51 subtests passed in 182.39s` (exit 0; no retry used).
- `ruff check .`: `All checks passed!` (exit 0).
- `ruff format --check .`: `56 files already formatted` (exit 0).
- `mypy --strict src tests`: `Success: no issues found in 50 source files` (exit 0).
- `git diff --check`: passed before every atomic commit.
- All five commits report a good Git ED25519 signature and contain `Refs #36` plus the exact
  `Co-Authored-By: Codex GPT-5.6-sol <noreply@openai.com>` trailer.

---

_Fixed: 2026-12-13T16:19:45Z_
_Fixer: the agent (gsd-code-fixer)_
_Iteration: 1_

## Iteration 2 (#37)

Quick task 261213-if4 addressed all three remaining findings.

## Fixed Issues

### CR-03: Equivalent link rows let contradictory evidence attach to an issue

**Status:** fixed
**Commit:** `8235688`
**Evidence:** Deduplicate normalized links by issue ID. The conflicting target recurred only with duplicate links on the parent. Both spellings now leave it pending and preserve matching guidance for confirmed reports.

### WR-04: Malformed repository URLs escape the JSON result contract

**Status:** fixed
**Commit:** `8235688`
**Evidence:** Reject unparseable URLs and invalid ports. CLI controls now persist and replay pending receipts where the parent raised ValueError or attached incorrectly.

### WR-05: Linux path expectations fail on macOS

**Status:** fixed
**Commit:** `8235688`
**Evidence:** Check platform-specific database paths. The old Linux assertion failed with Darwin selected. Six location and override cases passed on native Darwin.
