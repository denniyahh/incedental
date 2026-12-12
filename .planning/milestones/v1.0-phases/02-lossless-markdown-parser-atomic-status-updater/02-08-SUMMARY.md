---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 08
subsystem: parser
tags: [python, atomic-write, os-replace, fsync, symlink, file-mode, cli]
requires:
  - phase: 02-lossless-markdown-parser-atomic-status-updater
    provides: "plan_status_updates, apply_status_updates dry run, conflict codes (02-05..02-07)"
provides:
  - "write_atomically(path, new_data) and LogWriteError in src/incedental/parser.py"
  - "apply_status_updates(profile, updates, *, write)"
  - "apply-status --write flag; LogWriteError exits 1 with a cannot-write diagnostic"
affects: [02-09, phase-5-execute]
actuals:
  tokens: 4138
  tasks: 2
  commits: 2
plan_head_before: 6999edd9d053f28a04ba393132f0b885781aa0b1
plan_head_after: ab38896e48d2415d1ea500c8e4054e3a19ea690f
tech-stack:
  added: []
  patterns:
    - "Atomic replace: resolve(strict=True) -> mkstemp in target dir -> write -> flush -> fchmod -> fsync -> os.replace -> directory fsync"
    - "os/tempfile called as module attributes so tests can monkeypatch the failure points"
key-files:
  created:
    - tests/test_atomic_write.py
  modified:
    - src/incedental/parser.py
    - src/incedental/cli.py
key-decisions:
  - "write is a required keyword on apply_status_updates (only caller is the CLI), so a library caller must choose dry run or write explicitly"
  - "Unchanged bytes skip the replace entirely (same inode), compared against the bytes read, BOM included"
  - "A directory-fsync failure after the replace also surfaces as LogWriteError (exit 1); the new bytes are already in place then"
patterns-established:
  - "Write tests run the CLI in-process through _main(argv), which turns argparse SystemExit into its exit code"
requirements-completed: [PARSE-04]
coverage:
  - id: D1
    description: "--write replaces only the targeted Status line, prints dry_run false, exits 0"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_atomic_write.py#test_write_replaces_status_line_and_reports_not_dry_run"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_write_keeps_crlf_and_untouched_bytes"
        status: pass
    human_judgment: false
  - id: D2
    description: "Symlinked log: link kept, real file updated, temp created in the real file's directory"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_atomic_write.py#test_write_keeps_symlink_and_updates_real_file"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_temp_file_is_created_in_the_target_directory"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_raw_replace_onto_symlink_clobbers_it"
        status: pass
    human_judgment: false
  - id: D3
    description: "Mode bits kept, setuid included (0o4640)"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_atomic_write.py#test_write_keeps_mode_with_setuid_bit"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_fresh_temp_file_mode_is_0o600"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_write_after_chmod_clears_setuid_on_this_host"
        status: pass
    human_judgment: false
  - id: D4
    description: "Failed replace exits 1 with the cannot-write diagnostic, original bytes intact, no temp left; success leaves no temp"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_atomic_write.py#test_failed_replace_leaves_original_and_no_temp"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_successful_write_leaves_no_temp_file"
        status: pass
    human_judgment: false
  - id: D5
    description: "Conflicts, unchanged bytes and a rerun after a write change nothing"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_atomic_write.py#test_conflict_with_write_changes_nothing"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_write_with_no_byte_change_does_not_replace"
        status: pass
      - kind: unit
        ref: "tests/test_atomic_write.py#test_rerun_after_write_reports_cas_mismatch_and_changes_nothing"
        status: pass
    human_judgment: false
duration: 3min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 08: Atomic --write Summary

**`apply-status --write` replaces only the targeted Status lines through a same-directory mkstemp + fchmod-after-write + fsync + os.replace + directory fsync, keeping symlinks, setuid mode bits, CRLF and untouched bytes, and exits 1 with the original file intact when the replace fails.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-06T16:52:29Z
- **Completed:** 2026-12-06T16:55:33Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- `write_atomically` resolves the symlink, writes the temp in the real file's directory, restores the mode after the data (so setuid survives), fsyncs, replaces and fsyncs the directory; any failure before the replace removes the temp.
- `apply-status --write` writes only when there are no conflicts and the bytes change; the D-28 object reports `dry_run: false`.
- I/O failures map to `incedental: log {path}: cannot write: {reason}`, exit 1, empty stdout.

## TDD Cycle

- **RED** (`fba9eb6`, `test(02-08):`, tests only): target run `10 failed, 3 deselected` (exit 1); control run `3 passed, 10 deselected` (exit 0); ruff, ruff format and mypy --strict clean on the module. Machine check: pytest `--junitxml` report classified by `check tdd-red-evidence` as `RED_EVIDENCE_OK` (format junit, 10 tests, 10 fail, target `test_write_keeps_symlink_and_updates_real_file`). Semantic assessment: every target executed and failed on its planned assertion because argparse rejects `--write` (exit 1 where 0 or 2 was expected; the failed-replace test failed first on its stderr assertion). No collection, import or fixture fault. Evidence kept in the ignored `.gsd/tdd-evidence/02-08/`.
- **GREEN** (`ab38896`, `feat(02-08):`): `13 passed`; full gate `321 passed`, ruff check, ruff format --check and mypy --strict src tests all exit 0.
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED — --write tests with must-trip controls** - `fba9eb6` (test)
2. **Task 2: GREEN — write_atomically and the --write flag** - `ab38896` (feat)

## Files Created/Modified
- `tests/test_atomic_write.py` - 10 targets plus 3 controls (raw replace clobbers a symlink, mkstemp is 0o600, write after chmod clears setuid)
- `src/incedental/parser.py` - `LogWriteError`, `_fsync_directory`, `write_atomically`, `apply_status_updates(..., *, write)`
- `src/incedental/cli.py` - `--write` flag, `LogWriteError` → exit 1

## Decisions Made
- `write` is a required keyword argument, so a library caller (Phase 5 `execute`) must choose dry run or write explicitly.
- The no-op check compares the planned bytes with the bytes read (BOM included, since `ParseResult.lines` keeps it), so an unchanged plan leaves the inode alone.
- A directory-fsync failure after the replace also surfaces as `LogWriteError`; by then the new bytes are in place.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
Ready for 02-09. The VALIDATION row for the re-read guard (`stale_file`, `hard_links`) is not part of this plan and is not implemented here.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
