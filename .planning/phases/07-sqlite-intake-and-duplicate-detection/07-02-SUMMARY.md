---
phase: 07-sqlite-intake-and-duplicate-detection
plan: "02"
subsystem: database
tags: [sqlite, migration, concurrency, recovery, privacy, tdd]
requires:
  - phase: 07-01
    provides: screened SQLite intake, immutable receipts, and writer-locked matching
provides:
  - atomic additive v1-to-v2 SQLite migration with stable IDs and receipt bytes
  - private database, journal, WAL, and shared-memory path validation
  - process-safe schema snapshots, writer serialization, busy retry, and crash recovery
affects: [07-03, 07-04, 08-agent-lookup-and-upstream-decision-history]
actuals:
  tokens: 7265
  tasks: 1
  commits: 2
plan_head_before: 7524ac33baf53571f9425a02927735b64be529dc
plan_head_after: b8ab9b949323caefba70518ce562c0dca94cfc8f
tech-stack:
  added: []
  patterns: [transactional-schema-ladder, snapshot-schema-identity, private-sidecar-validation]
key-files:
  created:
    - tests/test_intake_db.py
  modified:
    - src/incedental/intake_db.py
    - src/incedental/intake_store.py
key-decisions:
  - "Keep receipt JSON at schema version 1 while advancing SQLite storage independently to database schema version 2."
  - "Read application ID, user version, and table inventory in one SQLite snapshot so concurrent initialization cannot combine metadata from different commits."
  - "Migrate supported v1 stores during open before replay inspection, while leaving empty version-zero stores for definitive initialization under the intake writer lock."
patterns-established:
  - "Each schema version validates its required table set before an additive migration executes inside BEGIN IMMEDIATE."
  - "Database and existing SQLite sidecars must be owned regular single-link 0600 files under an owned 0700 parent."
requirements-completed: [DUP-01, DB-01]
coverage:
  - id: D1
    description: Populated v1 stores upgrade atomically to v2 without changing stable IDs, private evidence, or receipt bytes
    requirement: DB-01
    verification:
      - kind: integration
        ref: tests/test_intake_db.py#test_v1_store_upgrades_atomically_preserving_rows_and_receipt
        status: pass
      - kind: integration
        ref: tests/test_intake_db.py#test_failed_v2_statement_rolls_back_v1_schema_and_data
        status: pass
    human_judgment: false
  - id: D2
    description: Unsafe database, parent, hard-link, symlink, and SQLite sidecar paths fail closed while private modes hold from first use
    requirement: DB-01
    verification:
      - kind: integration
        ref: tests/test_intake_db.py#test_unsafe_paths_fail_closed_preserving_bytes
        status: pass
      - kind: integration
        ref: tests/test_intake_db.py#test_private_modes_hold_under_permissive_umask_with_live_journal
        status: pass
    human_judgment: false
  - id: D3
    description: Concurrent and interrupted writers recover to one canonical issue with distinct observations and exact retry receipts
    requirement: DUP-01
    verification:
      - kind: integration
        ref: tests/test_intake_db.py#test_fresh_key_processes_serialize_matching_and_preserve_evidence
        status: pass
      - kind: integration
        ref: tests/test_intake_db.py#test_killed_uncommitted_writer_leaves_no_partial_rows
        status: pass
      - kind: integration
        ref: tests/test_intake_db.py#test_busy_timeout_is_retryable_after_lock_release
        status: pass
    human_judgment: false
duration: 18min
completed: 2026-12-13
status: complete
---

# Phase 07 Plan 02: Private SQLite Upgrade and Recovery Summary

**Transactional SQLite v2 migration now preserves v1 records and receipts while private-path checks and snapshot-consistent locking recover safely from concurrent, busy, and killed writers.**

## Performance

- **Duration:** 18 min
- **Started:** 2026-12-13T14:18:09Z
- **Completed:** 2026-12-13T14:35:56Z
- **Tasks:** 1
- **Files modified:** 3

## Accomplishments

- Added an additive database schema v2 with issue links, applicability-scoped guidance, processing state and pending backfill/trigger, and authorization history without changing existing IDs or receipt bytes.
- Made schema identification snapshot-consistent and migrations transactional, rejecting newer, unidentified, incomplete, foreign, or unsafe stores without applying metadata or DDL.
- Proved private creation, live-journal modes, crash rollback, bounded busy retry, exact replay, and two-process recurrence serialization with a stale-read negative control.

## Task Commits

1. **Task 1 RED: schema, privacy, and recovery controls** — `e4fc052` (`test`)
2. **Task 1 GREEN: transactional database v2 migration** — `b8ab9b9` (`feat`)

No REFACTOR commit was needed; Ruff formatting already accepted the GREEN implementation.

## Files Created/Modified

- `src/incedental/intake_db.py` — database schema ladder, v2 DDL, required-table checks, private sidecars, snapshot identity, and bounded transactions.
- `src/incedental/intake_store.py` — independent receipt schema contract and one-snapshot replay inspection for database v2.
- `tests/test_intake_db.py` — frozen v1 fixture plus migration, refusal, permissions, location, interruption, busy-lock, and concurrent-process controls.

## TDD Gate Compliance

- **RED:** `test_v1_store_upgrades_atomically_preserving_rows_and_receipt` executed through pytest JUnit and failed at the planned `DATABASE_SCHEMA_VERSION == 2` behavior (the pre-implementation database version was 1). `.gsd/tdd-evidence/07-02/red-task1.json` returned `RED_EVIDENCE_OK`; semantic inspection confirmed the target assertion failed with no collection, import, setup, or fixture fault.
- **GREEN:** the exact plan gate passed with 47 tests after database v2 migration, private-sidecar validation, snapshot reads, recovery, and compatibility behavior were implemented. Signed commit `b8ab9b9` descends from signed RED commit `e4fc052`.
- **REFACTOR:** none required; Ruff format and strict mypy passed on the GREEN code.

## Verification

- Exact plan gate: **47 passed**, exit 0 in 16.79 seconds.
- Concurrent fresh-key negative/positive control: the stale-read control creates two issues; production serialization produced exactly one issue and two evidence-bearing observations in **20/20** repeated process races, with exact receipt replay for both keys.
- Full integrated suite: **908 passed, 4 skipped, 51 subtests passed**, exit 0 in 146.06 seconds. The four skips are existing opt-in controls: two require `INCEDENTAL_TEST_PIP_AUDIT=1`, and two require `INCEDENTAL_TEST_GITLEAKS=1`.
- Ruff lint: **passed**. Ruff format check: **53 files already formatted**. Strict mypy: **no issues in 47 source files**.
- Migration fixture: database schema **1 → 2**; retained **1 issue, 1 observation, 1 publishable text**, backfilled **1 pending processing-state row**, and preserved the exact original receipt bytes.
- Killed-writer control: reopened database contained **0 partial issues**. Concurrent recurrence control: **1 issue, 2 observations, 2 distinct private evidence values**.

## Decisions Made

- Receipt format and database schema versions are independent. Storage moved to v2 while public and stored receipt JSON remains at v1, preserving exact replay compatibility.
- Preliminary schema checks use one read transaction; definitive initialization and migration use `BEGIN IMMEDIATE`. This prevents mixed pre/post-commit metadata during creator races.
- Existing v1 stores migrate before replay inspection. Empty version-zero stores remain empty through preliminary inspection and initialize only under the definitive writer transaction.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Decoupled receipt format from database schema version**
- **Found during:** Task 1 GREEN exact gate
- **Issue:** Reusing `SCHEMA_VERSION = 2` changed existing CLI receipts from schema 1 to 2, breaking immutable replay compatibility in four Plan 01 controls.
- **Fix:** Added `DATABASE_SCHEMA_VERSION = 2` and kept the receipt format explicitly at version 1 in `intake_store.py`.
- **Files modified:** `src/incedental/intake_db.py`, `src/incedental/intake_store.py`
- **Verification:** The previously failing receipt controls and all 47 plan tests pass.
- **Committed in:** `b8ab9b9`

**2. [Rule 1 - Bug] Made concurrent schema identity reads snapshot-consistent**
- **Found during:** Full integrated suite after the initial GREEN gate
- **Issue:** One initializer could read application ID and user version before another process committed, then read the table inventory afterward, producing an impossible mixed identity and `unsupported_schema` (907 passed, 1 failed control).
- **Fix:** Wrapped all preliminary schema identity fields and replay lookup in one read transaction before the definitive writer transaction.
- **Files modified:** `src/incedental/intake_db.py`, `src/incedental/intake_store.py`
- **Verification:** The race passed 20/20 forced repetitions, the 47-test plan gate passed, and the full 908-test suite passed.
- **Committed in:** `b8ab9b9`

---

**Total deviations:** 2 auto-fixed bugs. **Impact on plan:** Both fixes preserve the approved compatibility and concurrency contracts; no feature scope was added.

## Issues Encountered

- The first full-suite run correctly failed the new concurrency control after 907 other tests passed. The mixed-snapshot cause was removed and the complete suite passed on rerun.

## Known Stubs

None.

## User Setup Required

None — migration and recovery use only Python's standard-library SQLite support.

## Next Phase Readiness

Plan 07-03 can populate issue links, applicability, guidance, processing state, and authorization history on a stable v2 store. No unresolved database, privacy, or concurrency blocker remains.

## Self-Check: PASSED

All three key files and this summary exist. Signed commits `e4fc052` and `b8ab9b9` are ancestors of HEAD; the RED/GREEN order is valid. The exact plan gate, static checks, repeated race control, and full integrated suite passed on the recorded current head.

---
*Phase: 07-sqlite-intake-and-duplicate-detection*
*Completed: 2026-12-13*
