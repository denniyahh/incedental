---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 07
subsystem: parser
tags: [python, stdlib, apply-status, conflicts, cas]

requires:
  - phase: 02-05
    provides: plan_status_updates with unknown_anchor and cas_mismatch, any-conflict-empties-plan rule
  - phase: 02-06
    provides: load_updates rejects lone surrogates in --updates files
provides:
  - "plan_status_updates reports all six per-update conflict codes collect-all in D-34 order"
  - "private _new_status_is_valid (non-empty, single line by str.splitlines, UTF-8 encodable)"
  - "detail constants NO_STATUS_LINE_DETAIL, MULTILINE_STATUS_DETAIL, DUPLICATE_ANCHOR_DETAIL, INVALID_NEW_STATUS_DETAIL in parser.py"
affects: [02-08, 02-09, phase-05-execute, phase-06-skill]

actuals:
  tokens: 3550
  tasks: 2
  commits: 2
plan_head_before: 15885c29aae453a7253a43e634f5272c8ce57d79
plan_head_after: d6e902334b143a5f3bd0ed8ac9a144c39ae3f31f

tech-stack:
  added: []
  patterns:
    - "Per update, conflicts in fixed order: duplicate_anchor, invalid_new_status, then the first of unknown_anchor / no_status_line / multiline_status / cas_mismatch"

key-files:
  created:
    - tests/test_apply_status_conflicts.py
  modified:
    - src/incedental/parser.py

key-decisions:
  - "duplicate_anchor counts any earlier update with the same anchor, including one that itself conflicted; the detail names the first such index"
  - "plan_status_updates validates new_status itself (lone surrogate gives invalid_new_status), because Phase 5 execute calls it without the --updates file loader"

patterns-established:
  - "Entry checks live in _entry_conflict, per-update collection in _update_conflicts; plan_status_updates only orders, records first indices and splices"

requirements-completed: [PARSE-03, PARSE-04]

coverage:
  - id: D1
    description: "An entry without a Status line gives no_status_line and no line is inserted; a multi-line current status gives multiline_status"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_entry_without_status_line_is_a_no_status_line_conflict"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_multi_line_current_status_is_a_multiline_status_conflict"
        status: pass
    human_judgment: false
  - id: D2
    description: "A second update for an anchor gives duplicate_anchor naming the first update's index"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_second_update_for_the_same_anchor_is_a_duplicate_anchor_conflict"
        status: pass
    human_judgment: false
  - id: D3
    description: "new_status that is empty, whitespace only, holds LF / U+2028 / NEL, or is a lone surrogate from a library caller gives invalid_new_status instead of a traceback"
    requirement: PARSE-04
    verification:
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_new_status_with_newline_is_invalid"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_empty_new_status_is_invalid"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_whitespace_only_new_status_is_invalid"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_new_status_with_line_separator_is_invalid"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_new_status_with_next_line_control_is_invalid"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_lone_surrogate_new_status_from_library_caller_is_invalid"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every conflict in a batch is listed in index-then-check order; any conflict applies nothing; two valid updates change both lines"
    requirement: PARSE-03
    verification:
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_conflicts_are_listed_in_index_then_check_order"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_one_valid_and_one_unknown_anchor_apply_nothing"
        status: pass
      - kind: unit
        ref: "tests/test_apply_status_conflicts.py#test_two_valid_updates_change_both_lines"
        status: pass
    human_judgment: false

duration: 3min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 07: Status-Update Conflict Codes Summary

**plan_status_updates now reports duplicate_anchor, invalid_new_status, no_status_line and multiline_status alongside unknown_anchor and cas_mismatch, collect-all in D-34 order, and never splices a batch that has any conflict.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-06T16:48:50Z
- **Completed:** 2026-12-06T16:51:17Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- An entry with no Status line is a `no_status_line` conflict; no Status line is ever inserted.
- A current status spanning more than one line is a `multiline_status` conflict.
- A repeated anchor is a `duplicate_anchor` conflict with detail `anchor already updated by updates[j]`.
- `new_status` that is empty, whitespace only, holds any `str.splitlines` break, or cannot be encoded as UTF-8 is an `invalid_new_status` conflict; the library path no longer raises `UnicodeEncodeError`.

## TDD Gate Compliance

- **RED** (`8a0df89`, `test(02-07):`, tests only): target run `10 failed, 2 deselected` (exit 1); control run `2 passed, 10 deselected` (exit 0). Semantic assessment: every target executed and failed on its planned assertion: no_status_line got `cas_mismatch`; multiline, duplicate and the four CLI invalid-status cases exited 0 (update applied); the ordering test saw only `[(0, 'unknown_anchor')]`; the library surrogate case raised the planned `UnicodeEncodeError` in `_rewrite_status`. No collection, import or fixture fault. The GSD `tdd-red-evidence` classifier has no pytest adapter, so no machine RED record was made; the pytest output is kept in the ignored `.gsd/tdd-evidence/02-07/red.txt`.
- **GREEN** (`d6e9023`, `feat(02-07):`, `src/incedental/parser.py` only): `12 passed`; full gate `308 passed`, ruff check and format clean, `mypy --strict src tests` clean.
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED - conflict-code tests** - `8a0df89` (test)
2. **Task 2: GREEN - full per-update conflict checks** - `d6e9023` (feat)

## Files Created/Modified
- `tests/test_apply_status_conflicts.py` - 10 conflict-code targets and 2 D-27 controls, each conflict test asserting the log bytes unchanged
- `src/incedental/parser.py` - `_new_status_is_valid`, `_entry_conflict`, `_update_conflicts`; `plan_status_updates` collects all conflicts and splices only conflict-free updates

## Decisions Made
- duplicate_anchor fires for any earlier update with the same anchor, even one that itself conflicted (the plan's "an earlier update j used the same anchor"); the detail names the first.
- The splice still runs only for conflict-free updates, and `apply_status_updates` keeps Plan 05's rule that any conflict empties the plan.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
Ready for 02-08.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
