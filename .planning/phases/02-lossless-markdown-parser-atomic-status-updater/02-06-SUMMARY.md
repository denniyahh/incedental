---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 06
subsystem: parser
tags: [python, stdlib, json, cli, apply-status, validation]

requires:
  - phase: 02-05
    provides: load_updates, InputError, apply-status CLI mapping of InputError to exit 2 with escaped lines
provides:
  - "load_updates validates --updates files collect-all (D-33)"
  - "constants UPDATES_KEYS, UPDATE_ITEM_KEYS, SCHEMA_VERSION_PROBLEM in parser.py"
affects: [02-07, 02-08, phase-06-skill]

actuals:
  tokens: 3742
  tasks: 2
  commits: 2
plan_head_before: 4dbae9a7b63db671129cbc2b32224ae248d9be68
plan_head_after: 7cfa72f

tech-stack:
  added: []
  patterns:
    - "Decode failures raise one problem each; shape problems are collected: keys (duplicate, unknown, missing), schema_version, then each item's keys and field types"

key-files:
  created:
    - tests/test_updates_file.py
  modified:
    - src/incedental/parser.py

key-decisions:
  - "load_updates reuses config._ProfileObject and _json_type_name by import, so duplicate-key semantics are not forked"
  - "A lone surrogate in any updates item string is a file-level problem (D-33), checked by a UTF-8 encode"

patterns-established:
  - "--updates problems: exit 2, one escaped 'incedental: updates {path}: {problem}' line each, empty stdout"

requirements-completed: [PARSE-03, PARSE-04]

coverage:
  - id: D1
    description: "Malformed --updates files (not UTF-8, not JSON, NaN, deep nesting, over-long integer, non-object root) exit 2 with one exact problem line and no traceback"
    requirement: PARSE-03
    verification:
      - kind: integration
        ref: "tests/test_updates_file.py#test_updates_not_json_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_updates_not_utf8_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_updates_deep_nesting_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_updates_huge_integer_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_updates_nan_constant_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_updates_root_not_object_exits_2"
        status: pass
    human_judgment: false
  - id: D2
    description: "Schema problems are collected in a fixed order: top-level keys, schema_version (2 and true rejected), updates type, each item's keys and string fields, lone surrogates"
    requirement: PARSE-04
    verification:
      - kind: integration
        ref: "tests/test_updates_file.py#test_missing_and_unknown_top_level_keys_are_all_reported"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_update_item_key_problems_are_all_reported"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_duplicate_top_level_key_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_boolean_schema_version_exits_2"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_lone_surrogate_in_new_status_exits_2_without_traceback"
        status: pass
    human_judgment: false
  - id: D3
    description: "A control character in an unknown key reaches stderr as a backslash escape"
    verification:
      - kind: integration
        ref: "tests/test_updates_file.py#test_control_character_in_key_is_escaped_on_stderr"
        status: pass
    human_judgment: false
  - id: D4
    description: "Unreadable --updates exits 1; a valid empty updates array exits 0 with applied_count 0 and an empty diff"
    verification:
      - kind: integration
        ref: "tests/test_updates_file.py#test_unreadable_updates_file_exits_1"
        status: pass
      - kind: integration
        ref: "tests/test_updates_file.py#test_valid_updates_file_with_no_updates_exits_0"
        status: pass
    human_judgment: false

duration: 4min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 06: Collect-all --updates Validator Summary

**apply-status now rejects every malformed --updates file with exit 2 and one exact, escaped stderr line per problem (decode errors singly, schema problems collected), reusing the profile loader's duplicate-key object and type names.**

## Performance

- **Duration:** 4 min
- **Started:** 2026-12-06T16:43:38Z
- **Completed:** 2026-12-06T16:47:30Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- `load_updates` decodes with `object_pairs_hook=_ProfileObject` and a NaN/Infinity rejector; UTF-8, syntax, recursion and digit-limit failures each become one problem.
- Shape walk collects top-level duplicate/unknown/missing keys, `schema_version` (int, not bool, equal to 1), `updates` array type, and per-item keys, string types and lone surrogates; a ValueError/RecursionError backstop maps to `(root): could not be validated`.
- 17 real-subprocess tests in `tests/test_updates_file.py`.

## Task Commits

1. **Task 1: RED - hostile --updates files** - `eaee960` (test)
2. **Task 2: GREEN - collect-all validator** - `7cfa72f` (feat)

## TDD

- **RED:** 15 targets failed on the returncode or stdout assertion (exit 1 with traceback, or exit 0; the lone-surrogate case exited 2 but printed stdout). Controls (unreadable exits 1, empty updates exits 0) passed: `15 failed, 2 deselected` and `2 passed, 15 deselected`. Semantic assessment: every target executed and failed on the planned assertion; no collection, import or fixture fault. The GSD `tdd-red-evidence` classifier has no pytest adapter, so no machine RED record was made.
- **GREEN:** `17 passed`; full gate `296 passed`, ruff check, ruff format --check and mypy --strict all exit 0.
- **REFACTOR:** none.

## Files Created/Modified
- `src/incedental/parser.py` - collect-all `load_updates` with `_decode_updates`, `_updates_problems`, `_item_problems`, `_object_key_problems`, `_reject_updates_constant`
- `tests/test_updates_file.py` - hostile --updates file tests

## Decisions Made
- After validation succeeds, the narrowed document is read through `typing.cast` rather than `assert`, because ruff's S101 forbids asserts in src.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
Ready for 02-07.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED

Files and commits eaee960, 7cfa72f, 2d1e632 verified present.
