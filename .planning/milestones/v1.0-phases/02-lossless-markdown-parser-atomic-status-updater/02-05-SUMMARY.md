---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 05
subsystem: parser
tags: [python, stdlib, difflib, cli, apply-status, dry-run, cas]

requires:
  - phase: 02-04
    provides: parse_log with status_line/status_raw per entry and LF-only byte lines
provides:
  - "ConflictReason (all eight D-34 codes), StatusUpdate, Conflict, ApplyResult"
  - "load_updates, plan_status_updates, render_diff, apply_status_updates, apply_output"
  - "apply-status --updates PATH dry run printing the D-28 object"
affects: [02-06, 02-07, 02-08, phase-06-skill]

actuals:
  tokens: 5040
  tasks: 2
  commits: 2
plan_head_before: 4c282f4e16aaec51564d4f08f6f594f7d8367258
plan_head_after: d071b02bb3f58b38a468c5e751f5ad002dbed7e6

tech-stack:
  added: []
  patterns:
    - "Status rewrite splices bytes: prefix through ':**', one space, new status, original ending"
    - "Unified diff post-processed with the GNU no-newline marker for lines lacking a final newline"

key-files:
  created:
    - tests/test_apply_status.py
  modified:
    - src/incedental/models.py
    - src/incedental/parser.py
    - src/incedental/cli.py
    - tests/conftest.py
    - tests/test_cli.py

key-decisions:
  - "Any conflict empties the dry-run plan (applied_count 0, unified_diff empty) so the preview equals what --write would do (D-27)"
  - "Diff headers carry the log basename only, never the full path (T-2-15)"

patterns-established:
  - "apply-status exit codes: 0 no conflicts, 2 conflicts or log parse error, 1 usage or unreadable --updates"

requirements-completed: [PARSE-03]

coverage:
  - id: D1
    description: "apply-status dry run prints {schema_version, dry_run, applied_count, conflicts, unified_diff} with the pinned basename diff and exits 0"
    requirement: PARSE-03
    verification:
      - kind: integration
        ref: "tests/test_apply_status.py#test_dry_run_prints_diff_object_and_exits_0"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_dry_run_twice_gives_identical_stdout"
        status: pass
    human_judgment: false
  - id: D2
    description: "Dry run leaves log bytes, st_mtime_ns and the directory listing unchanged, and succeeds on a 0o444 log"
    requirement: PARSE-03
    verification:
      - kind: integration
        ref: "tests/test_apply_status.py#test_dry_run_leaves_log_bytes_and_mtime_unchanged"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_dry_run_succeeds_on_read_only_log"
        status: pass
    human_judgment: false
  - id: D3
    description: "Diff marks a changed last line without newline, has no marker for a middle-line target, and keeps CRLF"
    requirement: PARSE-03
    verification:
      - kind: integration
        ref: "tests/test_apply_status.py#test_diff_marks_last_line_without_newline"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_middle_line_target_has_no_no_newline_marker"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_rewritten_line_keeps_crlf_ending_in_diff"
        status: pass
    human_judgment: false
  - id: D4
    description: "cas_mismatch and unknown_anchor conflicts exit 2 with applied_count 0 and an empty diff"
    requirement: PARSE-03
    verification:
      - kind: integration
        ref: "tests/test_apply_status.py#test_cas_mismatch_by_one_trailing_space_is_a_conflict"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_unknown_anchor_is_a_conflict"
        status: pass
    human_judgment: false
  - id: D5
    description: "Missing --updates exits 1 (usage); unreadable or NUL-byte --updates path exits 1 with cannot read; log parse error exits 2 with no stdout"
    requirement: PARSE-03
    verification:
      - kind: integration
        ref: "tests/test_apply_status.py#test_apply_status_requires_updates"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_missing_updates_file_exits_1"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status.py#test_updates_path_with_nul_byte_exits_1"
        status: pass
      - kind: integration
        ref: "tests/test_apply_status.py#test_log_parse_error_in_apply_status_exits_2"
        status: pass
    human_judgment: false

duration: 3 min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 05: apply-status dry run Summary

**`apply-status --updates` dry run: exact-string CAS against status_raw, byte-spliced Status rewrite keeping bullet, label and LF/CRLF ending, and a basename-headed unified diff with GNU no-newline markers, printed as the D-28 JSON object without opening the log for writing**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-06T16:39:34Z
- **Completed:** 2026-12-06T16:42:32Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Operator can preview exactly which Status lines a batch would change; output order `schema_version, dry_run, applied_count, conflicts, unified_diff`.
- Byte-exact CAS and anchor lookup stop the whole batch on any conflict (exit 2, empty diff).
- difflib's missing no-EOL marker (RESEARCH Pitfall 3) is corrected; the pinned diffs for both newline cases match.
- The dry run only reads the log: bytes, mtime and directory listing unchanged; a 0o444 log succeeds.

## TDD Gates

- **RED** `b96d78d`: 13 targets failed on their planned assertions (subprocess runs exit 1 with argparse `unrecognized arguments: --updates`; the missing-`--updates` case reached the stub and lacked the required-argument message; the in-process NUL-path test raised `SystemExit: 1`). Summary `13 failed`; existing suite 267 passed. JUnit XML evidence classified `RED_EVIDENCE_OK` (target_test_failed, 13/13 fail). Semantic assessment: every target executed and failed for the intended reason; no collection, import or fixture fault.
- **GREEN** `d071b02`: `13 passed`; full gate `279 passed`, ruff check, ruff format --check and mypy --strict clean.
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED - dry-run end-to-end tests** - `b96d78d` (test)
2. **Task 2: GREEN - updates, CAS plan, diff, dry-run output and CLI wiring** - `d071b02` (feat)

## Files Created/Modified
- `src/incedental/models.py` - ConflictReason, StatusUpdate, Conflict, ApplyResult
- `src/incedental/parser.py` - load_updates, plan_status_updates, render_diff, apply_status_updates, apply_output, NO_NEWLINE_MARKER
- `src/incedental/cli.py` - `--updates` on apply-status, `_run_apply_status`, dispatch
- `tests/conftest.py` - `write_updates` fixture
- `tests/test_apply_status.py` - 13 dry-run tests
- `tests/test_cli.py` - apply-status dropped from the stub list; malformed-profile test passes `--updates`

## Decisions Made
- Followed the plan: any conflict empties the plan; headers use the basename only.
- An entry without a Status line currently reports `cas_mismatch` (its status_raw is null, so it never equals the expected text); Plan 06/07 owns `no_status_line`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Middle-line test fixture lacked a final newline**
- **Found during:** Task 2 (GREEN run)
- **Issue:** The RED fixture appended `- **Version:** 1.0.0` with no trailing newline, so the unchanged context line at EOF correctly carried the no-newline marker and the test could never pass for the behaviour it names.
- **Fix:** The fixture line ends with `\n`; the assertion now reads the parsed `unified_diff` and also checks the rewritten line is present.
- **Files modified:** tests/test_apply_status.py
- **Verification:** 13 passed; the last-line case still asserts the pinned marker diff (the must-trip partner).
- **Committed in:** d071b02

**2. [Rule 3 - Blocking] ruff PTH208 in the RED test**
- **Found during:** Task 1
- **Fix:** `os.listdir` replaced by `tmp_path.iterdir()` before the RED commit.
- **Committed in:** b96d78d

---

**Total deviations:** 2 auto-fixed (1 bug in own test, 1 lint). **Impact:** none on scope.

## Issues Encountered
- `load_updates` does no validation by plan design: a malformed `--updates` file (bad JSON, missing keys) still ends in a traceback until Plan 06 adds the collect-all D-33 validator.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Ready for 02-06 (updates validation) and later `--write` (02-08, which adds the must-trip control for the read-only checks).

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
