---
phase: 07-sqlite-intake-and-duplicate-detection
reviewed: 2026-12-13T15:59:38Z
depth: deep
files_reviewed: 10
files_reviewed_list:
  - README.md
  - src/incedental/cli.py
  - src/incedental/intake.py
  - src/incedental/intake_db.py
  - src/incedental/intake_match.py
  - src/incedental/intake_store.py
  - tests/test_intake_acceptance.py
  - tests/test_intake_cli.py
  - tests/test_intake_db.py
  - tests/test_intake_matching.py
findings:
  critical: 2
  warning: 3
  info: 0
  total: 5
  necessity: 0
status: issues_found
---

# Phase 07: Code Review Report

**Reviewed:** 2026-12-13T15:59:38Z
**Depth:** deep
**Files Reviewed:** 10
**Status:** issues_found

## Summary

The deep review traced CLI validation and screening through SQLite initialization, replay, matching, applicability, guidance, and persistence. Two matching paths can confirm the wrong canonical issue: incomplete reports with a contradictory explicit reference are accepted, and version-independent evidence overrides a conflicting supplied revision. A revision-only complete report also cannot create a canonical issue, rejected derived provenance leaves an unintended empty database, and the claimed concurrency regression control is disconnected from production behavior.

Isolated SQLite probes reproduced all three matching outcomes: a mismatched target plus a unique reference returned `recurrence`, a revision-only distinct report returned `pending`, and a conflicting revision returned `recurrence` when a version-independent row existed. No source files were modified.

## Narrative Findings (AI reviewer)

The five direct-review findings are grouped by severity below.

## Critical Issues

### CR-01: Incomplete explicit references can attach despite contradictory identity

**Classification:** BLOCKER
**File:** `src/incedental/intake_store.py:306-319`
**Issue:** `_reference_contradicted` checks consistency only when the caller supplied all three of operation, diagnostic component, and diagnostic condition. If any one is absent, a unique applicable reference is treated as consistent even when another supplied identity field contradicts the issue. For example, a report targeting `other-lib`, omitting operation/diagnostic, and referencing an `example-lib` issue is returned as a confirmed recurrence. The same bypass applies to a supplied conflicting operation or diagnostic code when other technical fields are absent. This violates the D-07 requirement that all supplied evidence be consistent and can attach private observations and issue-specific guidance to the wrong issue.
**Fix:** Compare every supplied identity dimension independently. Missing evidence should be neutral, but any supplied target, ecosystem, operation, diagnostic component/condition, or code that conflicts with the referenced issue must mark the reference contradictory. Carry that consistency result on the reference candidate (or compare against the loaded issue row) before `resolve_match`, and add controls for mismatched target-only, operation-only, and code-only references.

### CR-02: Version independence bypasses explicit revision conflicts

**Classification:** BLOCKER
**File:** `src/incedental/intake_match.py:105-127`
**Issue:** `version_applies` returns `True` immediately for any `version_independent` applicability row without checking a supplied dependency revision against either the issue or the applicability evidence. A strong fingerprint for an issue recorded at `rev-one` therefore confirms a report at conflicting `rev-two` when any version-independent row exists; `_guidance` uses the same function, so revision-inapplicable guidance can also be emitted. The Phase 07 contract requires every supplied version/revision dimension to be covered and no stored dimension to conflict.
**Fix:** Evaluate version and revision dimensions separately. `version_independent` may relax missing/different version coverage, but a supplied revision must still match the issue revision or an explicit applicability revision; likewise, explicit stored revision conflicts must prevent applicability. Add both fingerprint and reference tests combining version-independent evidence with matching and conflicting revisions, plus a guidance-scope control.

## Warnings

### WR-01: Complete revision-only failures can never create a canonical issue

**Classification:** WARNING
**File:** `src/incedental/intake_match.py:173-190`
**Issue:** `complete_distinct_evidence` requires `dependency_version` specifically, while the approved contract permits a known dependency version **or revision**. `_pending_reason` repeats the same version-only check at `src/incedental/intake_store.py:133-144`. A report with a known target, operation, specific technical diagnostic, and `dependency_revision` but no version is therefore persisted as `pending` with `uncertain_version` instead of creating a distinct issue.
**Fix:** Treat either nonempty coordinate as sufficient:

```python
has_coordinate = (
    _clean(observation.get("dependency_version")) is not None
    or _clean(observation.get("dependency_revision")) is not None
)
```

Use the same predicate for pending-reason selection and distinct-evidence classification, and add a revision-only creation/replay test.

### WR-02: Preliminary replay lookup creates a database before derived provenance is screened

**Classification:** WARNING
**File:** `src/incedental/intake.py:403-424`
**Issue:** `run_log` unconditionally calls `open_intake_db` for the preliminary replay lookup. `_prepare_path` creates the database when absent, so a first submission leaves a zero-byte database behind before Git discovery and derived-provenance screening. An isolated control that returned a Git-derived repository containing a blocked token produced `screening_rejected` while `db.exists()` remained true. The plan requires an absent store to skip preliminary lookup and perform discovery/screening before the serialized initialization path; rejected fields should not create intake state.
**Fix:** Add a non-creating existing-store inspection path (or test existence with safe metadata validation and open read-only). If the database is absent, perform Git discovery and screen derived values first, then create/open it only for the definitive writer transaction. Recheck key/schema under `BEGIN IMMEDIATE` to preserve the current race behavior. Add a first-submission derived-provenance rejection test asserting that no database exists.

### WR-03: The stale-read negative control does not exercise the production race

**Classification:** WARNING
**File:** `tests/test_intake_db.py:395-412`
**Issue:** `test_stale_read_control_would_create_duplicate_canonical_issues` manually reads a count twice and inserts two unrelated issue rows. It never runs `submit_observation`, never bypasses the production serialization point, and never applies the same outcome assertions as the concurrent CLI test. Consequently it will continue to pass if candidate lookup moves outside the writer transaction, so it does not establish that serialization caused the one-issue result. The positive process test also has no barrier proving both workers reached the intended stale-read boundary.
**Fix:** Introduce a test-only synchronization seam around candidate read/issue insert. Run the same two-worker scenario once with lookup serialized and once with the lock deliberately released between lookup and insert; assert the production outcome passes in the former and the identical assertion fails in the latter. Remove the seam after each test and coordinate workers with explicit events/files rather than scheduler timing.

---

_Reviewed: 2026-12-13T15:59:38Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: deep_
