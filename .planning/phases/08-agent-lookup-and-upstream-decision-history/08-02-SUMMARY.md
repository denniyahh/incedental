---
phase: 08-agent-lookup-and-upstream-decision-history
plan: "02"
subsystem: database
tags: [sqlite, cli, decision-history, privacy, tdd]

requires:
  - phase: 07-sqlite-intake-and-duplicate-detection
    provides: stable issue identity, private versioned SQLite storage, exact receipts, and scoped guidance
  - phase: 08-agent-lookup-and-upstream-decision-history
    provides: profile-optional local command routing and typed busy transaction handling from plan 01
provides:
  - atomic additive SQLite schema version 3 with immutable sourced decision snapshots
  - strict screened record-decision input and compact retry-safe JSON output
  - live applicability bindings invalidated by delete, update, and replacement without rewriting history
affects: [08-03, 08-04, 08-05, 08-06, 08-07]

actuals:
  tokens: 16156
  tasks: 1
  commits: 2
plan_head_before: 68e6798f89906b2d6e2ca89c240e43c60a36e7b0
plan_head_after: 7db5b674e40e41b309148398437a0d5da77faecd

tech-stack:
  added: []
  patterns:
    - validate and screen the complete caller document before opening an existing-only writer
    - separate immutable decision and guidance snapshots from revocable live applicability bindings
    - exact canonical payload retries return the original stable decision ID

key-files:
  created:
    - src/incedental/decisions.py
    - tests/test_decisions.py
  modified:
    - src/incedental/intake_db.py
    - src/incedental/cli.py
    - tests/test_intake_db.py
    - tests/test_intake_acceptance.py

key-decisions:
  - "A decision is authoritative only when a maintainer_statement is explicitly attested and cites a specific HTTPS GitHub statement locator; general locators and operator inference remain leads."
  - "Immutable event and guidance scope snapshots are separate from live ID-backed bindings; delete, in-place change, and SQLite replacement revoke only the affected bindings."

patterns-established:
  - "Decision writer: strict bounded JSON -> safe screening -> existing-only mode=rw -> one immediate migration-and-append transaction."
  - "Decision provenance: append-only sourced events and guidance retain snapshots while trigger-backed bindings represent current authority."

requirements-completed: ["AGT-04", "AGT-05", "HIS-01"]

coverage:
  - id: D1
    description: "A complete sourced decision appends under a stable ID, and an exact retry returns that original ID without another row."
    requirement: "HIS-01"
    verification:
      - kind: integration
        ref: "tests/test_decisions.py#test_record_decision_preserves_append_only_attribution_and_source"
        status: pass
    human_judgment: false
  - id: D2
    description: "Schema versions 1 and 2 upgrade atomically to version 3 while preserving issue identity, applicability, guidance, and exact receipt bytes."
    requirement: "AGT-04"
    verification:
      - kind: integration
        ref: "tests/test_decisions.py#test_decision_migration_preserves_old_rows_and_receipt_bytes"
        status: pass
      - kind: unit
        ref: "tests/test_decisions.py#test_failed_decision_migration_rolls_back_and_retries"
        status: pass
    human_judgment: false
  - id: D3
    description: "Rejected or inferred content cannot create authority, reserve identity, upgrade storage, persist a secret, or echo caller text."
    requirement: "AGT-05"
    verification:
      - kind: integration
        ref: "tests/test_decisions.py#test_rejected_decision_neither_persists_nor_echoes"
        status: pass
      - kind: unit
        ref: "tests/test_decisions.py#test_closure_and_inference_do_not_become_maintainer_rejection"
        status: pass
    human_judgment: false
  - id: D4
    description: "The profile-optional record-decision command records and replays issue-coordinate scope through compact ASCII JSON."
    requirement: "AGT-04"
    verification:
      - kind: e2e
        ref: "tests/test_decisions.py#test_record_decision_scopes_fresh_public_log"
        status: pass
    human_judgment: false
  - id: D5
    description: "Scoped event and guidance history remain immutable while deletion, update, and replacement revoke only live ID-backed authority."
    requirement: "HIS-01"
    verification:
      - kind: integration
        ref: "tests/test_decisions.py#test_scope_binding_tracks_revocation_without_rewriting_history"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-12-14
status: complete
---

# Phase 08 Plan 02: Sourced Upstream Decision History Summary

**Atomic SQLite v3 decision history with screened attributed input, immutable scope snapshots, retry-safe IDs, and independently revocable live bindings**

## Performance

- **Duration:** 20 min
- **Started:** 2026-12-14T17:50:39Z
- **Completed:** 2026-12-14T18:11:01Z
- **Tasks:** 1
- **Files modified:** 6

## Accomplishments

- Added a single-transaction v1/v2-to-v3 migration that preserves all prior rows and receipt bytes while adding sourced decision, scope, guidance, change, and binding tables.
- Added strict 256 KiB decision parsing, fixed allowlists, PII screening, attestation authority rules, canonical retry identity, and safe error/output streams.
- Proved issue-coordinate and applicability-ID scope, distinct guidance scope, exact replay, migration rollback, inference limits, and binding revocation under delete, update, and SQLite replacement.

## Task Commits

Each TDD gate was committed atomically:

1. **RED: Add failing sourced-decision controls** - `46d7aec` (test)
2. **GREEN: Add sourced upstream decision history** - `7db5b67` (feat)

## Files Created/Modified

- `src/incedental/decisions.py` - Strict input models, screening, scope/change validation, exact replay, and atomic append service.
- `src/incedental/intake_db.py` - Schema version 3 tables, indexes, migration stages, and binding invalidation triggers.
- `src/incedental/cli.py` - Profile-optional `record-decision` command and compact JSON dispatch.
- `tests/test_decisions.py` - Decision history, migration, privacy, attestation, command, and revocation controls.
- `tests/test_intake_db.py` - Current-schema assertions advanced to version 3 while retaining legacy fixtures.
- `tests/test_intake_acceptance.py` - Installed intake migration expectation advanced to version 3.

## Decisions Made

- Authority requires the conjunction of `maintainer_statement`, explicit offline attestation, and a specific HTTPS GitHub issue-comment or PR-review locator. Any missing element retains the event as a non-suppressing lead.
- Event/guidance scope snapshots never depend on the continued existence of an applicability row. A separate binding table tracks current authority and triggers revoke only bindings whose source identity was deleted, changed, or replaced.

## TDD Gate Compliance

- **RED:** `46d7aec` introduced all named controls. The classifier returned `RED_EVIDENCE_OK` for `test_record_decision_preserves_append_only_attribution_and_source` after the target executed and failed its planned assertion because `incedental.decisions` did not exist; collection and fixtures succeeded.
- **GREEN:** `7db5b67` implemented the service and schema after the RED commit.
- **Verification:** 69 planned tests passed; `ruff check .`, `ruff format --check .`, and `mypy src tests` passed. No refactor commit was needed.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The commit hook could not create a temporary uv cache file under the read-only home cache; rerunning the same normal hook with `UV_CACHE_DIR` in scratch preserved all checks.
- SSH signing required access to the existing host agent socket outside the filesystem sandbox; both task commits were signed and their signatures verified.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 08-03 can fold the append-only authoritative timeline and explicit change links into policy without treating legacy guidance as sourced history.
- Plan 08-05 can inspect stable decision IDs, dates, sources, attribution, immutable scopes, and retained guidance history.
- No blockers remain.

## Self-Check: PASSED

- All six plan-owned source/test files and this summary exist.
- RED `46d7aec` and GREEN `7db5b67` are ancestors of the current HEAD in the required order.
- Coverage classification accepted all five deliverables as fully automated and passing.

---
*Phase: 08-agent-lookup-and-upstream-decision-history*
*Completed: 2026-12-14*
