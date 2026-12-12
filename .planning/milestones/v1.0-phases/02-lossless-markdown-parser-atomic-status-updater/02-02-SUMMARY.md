---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 02
subsystem: parser
tags: [python, parser, commonmark, fences, anchors]

requires:
  - phase: 02-01
    provides: lossless line model, parse_log, heading_hash, InputError, parse CLI exit-2 path
provides:
  - CommonMark fence tracking (backtick/tilde, closer length and character, list-item fences)
  - D-17 undated-heading and D-31 unclosed-fence problems, all reported in line order
  - D-18 duplicate-anchor suffixes (-2, -3) keyed on the base anchor
affects: [02-03, apply-status, phase-05, phase-06]

actuals:
  tokens: 3540
  tasks: 2
  commits: 2
plan_head_before: a86fb141b5ed09d268d25e7871ff1b47f44e3c4a
plan_head_after: 7bebe36e6d44815005147bafc6abada280031e60

tech-stack:
  added: []
  patterns:
    - "Single pass _scan_entries returns headings with final anchors plus a frozenset of fenced line indices; field scans skip fenced lines"
    - "Fence matching on expandtabs(4) text only; bytes untouched"

key-files:
  created: [tests/test_parser_entries.py]
  modified: [src/incedental/parser.py]

key-decisions:
  - "Duplicate suffix counter keyed on the base anchor (date:hash), so anchors stay unique even on an 8-hex-digit collision"
  - "Fence opener and closer lines are fenced lines: never headings or field starts, but still inside the current entry's span"

patterns-established:
  - "Problem templates as module constants formatted with line=N; never quote heading text"

requirements-completed: [PARSE-01, PARSE-02]

coverage:
  - id: D1
    description: "Fenced ## headings and Status bullets are inert; sample log parses to 7 entries"
    requirement: PARSE-02
    verification:
      - kind: unit
        ref: "tests/test_parser_entries.py#test_heading_inside_backtick_fence_is_not_an_entry"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_status_bullet_inside_fence_is_not_the_status_line"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_sample_log_template_heading_is_not_an_entry"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_list_item_fence_ends_with_its_list_item"
        status: pass
    human_judgment: false
  - id: D2
    description: "Undated/non-calendar headings and unclosed fences exit 2 naming the line, all problems in line order"
    requirement: PARSE-02
    verification:
      - kind: integration
        ref: "tests/test_parser_entries.py#test_undated_heading_exits_2_in_real_process"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_all_entry_problems_are_reported_in_line_order"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_unclosed_list_item_fence_is_an_error"
        status: pass
    human_judgment: false
  - id: D3
    description: "Anchors unique (-2/-3 suffixes), normalisation-stable, golden-pinned a4eba87b"
    requirement: PARSE-01
    verification:
      - kind: unit
        ref: "tests/test_parser_entries.py#test_duplicate_heading_gets_numbered_suffix"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_anchor_hash_golden_vector"
        status: pass
      - kind: unit
        ref: "tests/test_parser_entries.py#test_nbsp_and_nfd_heading_give_same_anchor"
        status: pass
    human_judgment: false

duration: 3min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 02: Fence-Aware Entries and Anchor Suffixes Summary

**CommonMark fence tracking in parse_log (backtick/tilde, closer rules, list-item fences), D-17/D-31 exit-2 problems collected in line order, and -2/-3 duplicate-anchor suffixes**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-06T16:25:50Z
- **Completed:** 2026-12-06T16:28:58Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Lines inside fences (and the opener/closer lines) are never headings or field starts, so a fenced example Status bullet can never become a CAS-writable line (T-2-05).
- A `## ` heading without a valid leading YYYY-MM-DD date, or a fence open at EOF, raises one InputError with every problem in line order; the CLI exits 2 (T-2-06).
- Repeated base anchors get `-2`, `-3` suffixes in file order (T-2-07); `normalize_heading`/`heading_hash` unchanged.

## TDD Gate Compliance

- **RED** `4048563`: 13 targets failed on their planned assertions (list/tuple mismatches or `DID NOT RAISE InputError`; the real-process test got returncode 0), summary `13 failed, 9 deselected`; 9 controls `9 passed, 13 deselected`; existing suite 197 passed. JUnit XML evidence classified `RED_EVIDENCE_OK` (target_test_failed, 13/13 fail). Semantic assessment: every target executed and failed for the intended reason; no collection, import or fixture fault.
- **GREEN** `7bebe36`: `22 passed`; full gate 219 passed, ruff check/format clean, mypy --strict clean.
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED tests** - `4048563` (test)
2. **Task 2: GREEN fence state, D-17/D-31, anchor suffixes** - `7bebe36` (feat)

## Files Created/Modified
- `src/incedental/parser.py` - FENCE_OPEN/CLOSE/LIST_FENCE_OPEN patterns, `_fence_opener`, `_closes_fence`, `_ends_list_item`, `_is_calendar_date`, `_scan_entries`; `_status_field` skips fenced lines
- `tests/test_parser_entries.py` - 13 must-trip and 9 must-pass fence, boundary and anchor tests

## Decisions Made
- Heading scan moved into `_scan_entries`, which returns final anchors; `_entry` now takes the anchor and Status label instead of the match and profile.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
Ready for 02-03.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
