---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 03
subsystem: parser
tags: [python, markdown, state-machine, tdd]
requires:
  - phase: 02-lossless-markdown-parser-atomic-status-updater
    provides: "Plan 02 fence tracking, entry boundaries and unique anchors"
provides:
  - "IncidentEntry.fields, extra_fields, multi-line status_raw and version_raw populated"
  - "D-19 continuation state machine; fences owned by the open field"
  - "D-20 duplicate mapped label error and shared profile label error (exit 2)"
affects: [02-04, 02-07, phase-3-clustering]
actuals:
  tokens: 5444
  tasks: 2
  commits: 2
plan_head_before: 3734a58201c14e4e58bfb0d0dcff47129a5e8084
plan_head_after: f838f8e1b0bee7bad0d75b4c970bdb5962da7f7c
tech-stack:
  added: []
  patterns:
    - "Per-entry field accumulator (_EntryFields) closed as each labelled bullet ends"
    - "Scan problems returned as (line, text) pairs and merged with field problems in line order"
key-files:
  created: [tests/test_parser_fields.py]
  modified: [src/incedental/parser.py]
key-decisions:
  - "Blank line means only spaces and tabs (matches the indentation definition); other Unicode whitespace is text"
  - "_scan_entries returns its problems instead of raising, so entry and field problems are raised together sorted by line"
  - "The shared-label check runs before UTF-8 decoding, so no line is read"
patterns-established:
  - "Field state machine: FIELD starts, blank pends, top-level bullet ends, indented joins, unindented joins only with nothing pending"
requirements-completed: [PARSE-01, PARSE-02]
coverage:
  - id: D1
    description: "Mapped labelled bullets are emitted by role; unmapped labels go to extra_fields, repeated ones joined"
    requirement: PARSE-01
    verification:
      - kind: unit
        ref: "tests/test_parser_fields.py#test_mapped_fields_are_emitted_by_role, test_unmapped_labelled_bullet_goes_to_extra_fields, test_repeated_unmapped_label_values_are_joined, test_label_of_unmapped_role_goes_to_extra_fields"
        status: pass
    human_judgment: false
  - id: D2
    description: "D-19 continuation rules, multi-line status_raw and fenced blocks inside a field"
    requirement: PARSE-02
    verification:
      - kind: unit
        ref: "tests/test_parser_fields.py (continuation, multi_line_status, fenced_block tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Duplicate mapped label in one entry and a label shared by two roles exit 2 with exact text"
    requirement: PARSE-02
    verification:
      - kind: unit
        ref: "tests/test_parser_fields.py#test_duplicate_status_label_in_one_entry_is_an_error, test_label_shared_by_two_roles_is_an_error, test_shared_label_problem_ignores_profile_key_order"
        status: pass
      - kind: integration
        ref: "tests/test_parser_fields.py#test_duplicate_mapped_label_exits_2_in_real_process"
        status: pass
    human_judgment: false
duration: 5min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 03: Labelled Fields and Continuation Summary

**Every labelled bullet is now read with the D-19 continuation rules into fields by role, extra_fields, multi-line status_raw and version_raw; a repeated mapped label or a profile label shared by two roles exits 2.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-12-06T16:30:00Z
- **Completed:** 2026-12-06T16:34:27Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Field state machine replaces the "first Status bullet" lookup; a fence opener is classified like any line and its body joins the field still open.
- `fields` (by role), `extra_fields` (repeated labels joined with `\n`), multi-line `status_raw` and `version_raw` are populated and wrapped in `MappingProxyType`.
- D-20: `line M: duplicate field "{label}" in entry {anchor} (first at line N)`; shared label: `profile fields: roles {roles} share the label "{label}"`, roles in `FieldRole` order whatever the profile key order.

## TDD Cycle

- **RED** `d667089`: 15 targets failed on their planned assertions (None or {} instead of values, single-line status_raw, `DID NOT RAISE InputError`, real process returncode 0); summary `15 failed, 5 deselected`; 5 controls `5 passed, 15 deselected`; existing suite 219 passed. JUnit XML evidence classified `RED_EVIDENCE_OK` (target_test_failed, 15/15 fail). Semantic assessment: every target executed and failed for the intended reason; no collection, import or fixture fault.
- **GREEN** `f838f8e`: `tests/test_parser_fields.py` 20 passed; full suite 239 passed; ruff check, ruff format --check and mypy --strict src tests clean.
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED tests** - `d667089` (test)
2. **Task 2: GREEN field state machine** - `f838f8e` (feat)

## Files Created/Modified

- `tests/test_parser_fields.py` - 15 target and 5 control tests for fields, continuation, status and D-20.
- `src/incedental/parser.py` - `TOP_LEVEL_BULLET_PATTERN`, `DUPLICATE_FIELD_PROBLEM`, `SHARED_LABEL_PROBLEM`, `_Field`, `_Fences`, `_EntryFields`, `_label_roles`, `_next_field_state`, `_collect_fields`; `_scan_entries` now also returns fence openers and its problems.

## Decisions Made

- A blank line is one holding only spaces and tabs, consistent with "indented = starts with a space or tab".
- `_scan_entries` returns (line, problem) pairs; `parse_log` merges them with field problems and raises one `InputError` sorted by line (Plan 02 contract kept: the existing line-order test still passes).
- The shared-label check runs first in `parse_log`, before UTF-8 decoding.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 02-04 (version package and normalised version from `version_raw`). PARSE-01/PARSE-02 stay open until the sibling plans that also declare them finish.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
