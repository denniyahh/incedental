---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 01
subsystem: parser
tags: [python, parser, cli, json, utf-8, lossless]
requires:
  - phase: 01
    provides: "Profile loading (load_profile, Profile.fields), CLI skeleton with _escaped and exit codes"
provides:
  - "incedental parse: schema_version 1 JSON with anchor, line span and Status per dated entry"
  - "parser.py: read_input, split_lines (LF-only), normalize_heading, heading_hash, parse_log, parse_output, InputError, InputReadError"
  - "models.py: StatusKind, IncidentEntry, ParseResult"
  - "tests/conftest.py: write_log, loaded_profile and the 40-line synthetic sample_log fixtures"
affects: [02-02, 02-03, 02-04, 02-05, 02-06, 02-07, 02-08, 02-09]
actuals:
  tokens: 6443
  tasks: 2
  commits: 3
plan_head_before: 09239670a00305e9dc220dd2f4ff09bc92eef880
plan_head_after: 03ccd458e40bca4a7e5ae4620834271d4d15ed97
tech-stack:
  added: []
  patterns:
    - "Lines are kept as original bytes (ending included); matching runs on a decoded copy with only LF/CRLF removed"
    - "Input failures mirror the profile split: InputReadError exits 1, InputError problems exit 2, all through _escaped"
key-files:
  created:
    - src/incedental/parser.py
    - tests/test_parser_lines.py
  modified:
    - src/incedental/models.py
    - src/incedental/cli.py
    - tests/conftest.py
    - tests/test_cli.py
    - tests/test_profile_hardening.py
    - tests/test_profile_edge_inputs.py
key-decisions:
  - "A leading U+FEFF is stripped from line 1's matching text only; the line bytes keep it so reassembly stays byte-exact"
  - "Entry ends are paired with heading starts so a log with no dated heading yields zero entries instead of a zip error"
patterns-established:
  - "Parse payload key order fixed: schema_version, log_path, entry_count, entries; entry fields in the plan's order"
requirements-completed: [PARSE-01]
coverage:
  - id: D1
    description: "incedental parse prints the one-entry tracer log as schema_version 1 JSON through python -m and the console script"
    requirement: PARSE-01
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_parse_prints_entry_json_through_module_entrypoint"
        status: pass
      - kind: integration
        ref: "tests/test_cli.py#test_parse_prints_entry_json_through_console_script"
        status: pass
    human_judgment: false
  - id: D2
    description: "Unreadable log exits 1, non-UTF-8 log exits 2 naming the byte offset, neither writes stdout"
    requirement: PARSE-01
    verification:
      - kind: unit
        ref: "tests/test_cli.py#test_parse_missing_log_exits_1"
        status: pass
      - kind: unit
        ref: "tests/test_cli.py#test_parse_directory_log_exits_1"
        status: pass
      - kind: integration
        ref: "tests/test_cli.py#test_parse_non_utf8_log_exits_2_without_traceback"
        status: pass
    human_judgment: false
  - id: D3
    description: "LF-only line model; LF, CRLF, BOM and no-final-newline logs reassemble byte-for-byte, a dropped line is detected"
    requirement: PARSE-01
    verification:
      - kind: unit
        ref: "tests/test_parser_lines.py (14 tests)"
        status: pass
    human_judgment: false
duration: 5min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 01: Lossless parse tracer and line model Summary

**`incedental parse` reads the configured log as LF-only byte lines, finds dated `## YYYY-MM-DD` entries, anchors them with the D-18 sha256 recipe (golden `2026-01-15:6f6e4041`), reads the Status field into `status_raw`/`status_kind`, and prints schema_version 1 JSON; LF, CRLF, BOM and no-final-newline logs reassemble byte-for-byte from the emitted spans.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-12-06T16:20:36.187Z
- **Completed:** 2026-12-06T16:25:12.476Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments
- `parse` wired end to end: argparse → load_profile → read_input → parse_log → parse_output → one JSON line on stdout, exit 0.
- Unreadable log exits 1 (`cannot read: {reason}`); non-UTF-8 log exits 2 (`byte K: not valid UTF-8`), no traceback, empty stdout.
- Line model: split on LF only, endings kept, a lone trailing CR stays in `status_raw`; U+2028/VT/FS/CR inside a line do not split it.
- Losslessness proven on a 40-line synthetic sample (D-30) in LF, CRLF, BOM and no-final-newline forms, with a dropped-line negative control.

## Task Commits

1. **Task 1: End-to-end one-entry parse (tracer)** - `491fb81` (feat); RED observed first: both entry-point tests failed on returncode 1 (stub)
2. **Task 2: Line model and losslessness** - `edce2af` (test, RED), `03ccd45` (feat, GREEN)

## TDD Gate Compliance

- **RED (Task 2):** `test_bom_before_first_heading_is_found` failed on `assert 0 == 1` (entry count); 13 controls passed. JUnit evidence classified `RED_EVIDENCE_OK` (reason `target_test_failed`). Semantic assessment: the target ran and failed on its planned assertion because U+FEFF stopped HEADING_PATTERN matching line 1; no collection, import or fixture fault.
- **GREEN:** stripping one leading U+FEFF from line 1's matching text made all 14 pass; full suite 197 passed.
- **REFACTOR:** none needed.

## Files Created/Modified
- `src/incedental/parser.py` - read_input, split_lines, normalize_heading, heading_hash, parse_log, parse_output, InputError, InputReadError
- `src/incedental/models.py` - StatusKind, IncidentEntry, ParseResult
- `src/incedental/cli.py` - _report_input_failure, _run_parse; main keeps the Profile and dispatches parse
- `tests/conftest.py` - write_log, loaded_profile, sample_log fixtures
- `tests/test_parser_lines.py` - 14 line-model and losslessness tests
- `tests/test_cli.py` - TRACER_LOG and parse end-to-end tests replace the parse-stub tests
- `tests/test_profile_hardening.py`, `tests/test_profile_edge_inputs.py` - retargeted from the parse stub to real parse output

## Decisions Made
- Production code takes the heading match from the scan instead of re-matching under an `assert`, so `python -O` cannot change behaviour.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Empty log crashed parse_log with a zip length error**
- **Found during:** Task 1 (full-suite run before commit)
- **Issue:** With no dated heading, the end-line list still held one element, so `zip(..., strict=True)` raised `ValueError`; the retargeted size-cap test (empty log) exposed it.
- **Fix:** Pair end lines with heading starts so an empty heading list yields no entries.
- **Files modified:** src/incedental/parser.py
- **Verification:** `test_profile_at_size_cap_is_accepted` (entry_count 0) and `test_empty_log_has_no_lines_and_no_entries` pass.
- **Committed in:** 491fb81 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 bug). **Impact on plan:** required for correctness; no scope change.

## Known Stubs

Intentional per the plan (Plans 03 and 04 fill them without changing the shape):
- `src/incedental/parser.py` `_entry`: `version_raw`, `version_package`, `version_norm` are None; `fields` maps every role to None; `extra_fields`, `inline_urls`, `upstream_refs` are empty.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
Ready for 02-02 (fences, calendar check, duplicate anchors). Until then the sample's template heading on line 6 counts as an entry (8 entries).

## Self-Check: PASSED

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*
