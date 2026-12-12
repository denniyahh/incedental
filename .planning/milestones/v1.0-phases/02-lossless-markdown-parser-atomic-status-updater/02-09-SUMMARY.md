---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 09
subsystem: parser
tags: [atomic-write, compare-and-swap, hard-links, fsync, tdd]
requires:
  - phase: 02-08
    provides: write_atomically same-directory temp + os.replace, LogWriteError, apply-status --write
provides:
  - write-time stale_file guard (whole-byte re-read of the resolved target before os.replace)
  - hard_links refusal (before any temp, and again in the pre-replace re-read)
  - WriteConflict mapped to one Conflict per update (applied_count 0, empty diff)
  - LogWriteError.replaced and the "replaced, but syncing its directory failed" stderr line
affects: [apply-status, phase-02-verification]
actuals:
  tokens: 3753
  tasks: 2
  commits: 2
plan_head_before: 8acec467282aedf60da0b256eb46333be712ebc0
plan_head_after: e92a44c716062572d2234b4f0a39830e848283d9
tech-stack:
  added: []
  patterns:
    - "Write-time guard raises WriteConflict; apply_status_updates turns it into per-update Conflict records"
key-files:
  created:
    - tests/test_write_guards.py
  modified:
    - src/incedental/parser.py
    - src/incedental/cli.py
key-decisions:
  - "Pre-replace re-read checks bytes first (stale_file), then st_nlink (hard_links); when both change, stale_file is reported"
  - "Directory fsync moved outside the temp-cleanup block so a post-replace failure carries replaced=True"
patterns-established:
  - "Write guards as exceptions carrying a ConflictReason, translated to the D-34 conflict payload by the caller"
requirements-completed: [PARSE-04]
coverage:
  - id: D1
    description: "A log changed between read and replace (directly or through a symlinked log_path) yields stale_file, exit 2, no write, no temp left"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_write_guards.py#test_log_changed_after_read_is_a_stale_file_conflict"
        status: pass
      - kind: unit
        ref: "tests/test_write_guards.py#test_stale_check_reads_the_resolved_target_through_a_symlink"
        status: pass
      - kind: unit
        ref: "tests/test_write_guards.py#test_unmodified_log_is_replaced"
        status: pass
    human_judgment: false
  - id: D2
    description: "A log with more than one hard link is refused with hard_links, including a link added during the temp fsync"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_write_guards.py#test_hard_linked_log_is_refused"
        status: pass
      - kind: unit
        ref: "tests/test_write_guards.py#test_hard_link_added_during_temp_fsync_is_refused"
        status: pass
      - kind: unit
        ref: "tests/test_write_guards.py#test_single_link_log_is_written"
        status: pass
    human_judgment: false
  - id: D3
    description: "A directory fsync failure after the replace exits 1 with the replaced-but-unsynced message"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_write_guards.py#test_directory_sync_failure_after_replace_is_reported_as_replaced"
        status: pass
    human_judgment: false
duration: 3min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 09: Write-Time Guards Summary

**apply-status --write now re-reads the resolved log just before os.replace and refuses with stale_file when its bytes changed or hard_links when it has more than one link, and reports a post-replace directory fsync failure as "replaced, but syncing its directory failed".**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-06T16:56:48Z
- **Completed:** 2026-12-06T16:59:01Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- Concurrent edits between plan and replace are refused (`stale_file`, detail `log changed on disk after it was read`), also through a symlinked log_path; the original bytes and directory listing are untouched.
- Hard-linked logs are refused (`hard_links`, detail `log has N hard links; replacing it would split them`) before any temp exists, and a link added while the temp is written or synced is caught by the pre-replace re-read.
- Write-time conflicts are reported once per update in the batch with applied_count 0 and an empty unified_diff, exit 2.
- A directory fsync failure after a successful replace exits 1 with a message that says the bytes were replaced.

## TDD Cycle

- **RED** (`98131c4`, `test(02-09):`, tests only): target run `5 failed, 2 deselected` (exit 1); control run `2 passed, 5 deselected` (exit 0); ruff, ruff format and mypy --strict clean on the module. Machine check: pytest `--junitxml` report classified by `check tdd-red-evidence` as `RED_EVIDENCE_OK` (format junit, 5 tests, 5 fail, target `test_log_changed_after_read_is_a_stale_file_conflict`). Semantic assessment: every target executed and failed on its planned assertion: four got exit 0 (Plan 08 replaced the log with no stale or link check) where 2 was expected, and the directory-sync test failed on its stderr assertion (`cannot write` instead of `replaced, but ...`). No collection, import or fixture fault. Evidence kept in the ignored `.gsd/tdd-evidence/02-09/`.
- **GREEN** (`e92a44c`, `feat(02-09):`): `tests/test_write_guards.py` 7 passed; full gate `uv run pytest -q` 328 passed, ruff check clean, ruff format --check clean, mypy --strict clean (exit 0).
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED — stale-file, hard-link and directory-sync tests** - `98131c4` (test)
2. **Task 2: GREEN — re-read guard, hard-link refusal, replaced-but-unsynced reporting** - `e92a44c` (feat)

## Files Created/Modified
- `tests/test_write_guards.py` - 5 target tests and 2 must-pass controls, patches through monkeypatch only
- `src/incedental/parser.py` - `WriteConflict`, `LogWriteError.replaced`, `write_atomically(path, planned_against, new_data)` with early and pre-replace link checks and byte re-read; `apply_status_updates` maps `WriteConflict` to per-update conflicts
- `src/incedental/cli.py` - replaced-but-unsynced stderr line, exit 1

## Decisions Made
- In the pre-replace re-read, bytes are compared first, then `st_nlink`; if both changed, `stale_file` is reported. Either refusal leaves the file untouched, so the order only selects the reason.
- The directory fsync sits after the temp-cleanup block, so an `OSError` there is the only path that sets `replaced=True`.
- The window between the re-read and `os.replace` remains (no locking, D-29, accepted in the plan).

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Last plan of Phase 2; every Phase 2 test file passes in one `uv run pytest -q` run (328 passed). Ready for phase verification.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
