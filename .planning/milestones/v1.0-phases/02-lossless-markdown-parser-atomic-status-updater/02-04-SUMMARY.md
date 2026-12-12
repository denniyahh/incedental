---
phase: 02-lossless-markdown-parser-atomic-status-updater
plan: 04
subsystem: parser
tags: [python, regex, json, tdd]
requires:
  - phase: 02-lossless-markdown-parser-atomic-status-updater
    provides: "Plan 03 version_raw and per-entry line spans"
provides:
  - "IncidentEntry.version_package and version_norm (D-22)"
  - "IncidentEntry.inline_urls and upstream_refs (D-23)"
affects: [02-07, phase-3-clustering]
actuals:
  tokens: 3568
  tasks: 2
  commits: 2
plan_head_before: c3b7e182cb1943b27ac3492038382df64f80518a
plan_head_after: 7b6cd5e5de6ccddded85733a2e5da775e5275cdf
tech-stack:
  added: []
  patterns:
    - "Upstream-ref patterns built from re.escape(profile.upstream_repo) once per parse, passed to each entry"
    - "Digit runs bounded to 1-9 in the patterns, so int() never meets the digit limit"
key-files:
  created: [tests/test_parser_values.py]
  modified: [src/incedental/parser.py]
key-decisions:
  - "_upstream_refs takes the already regex-escaped repo; parse_log escapes profile.upstream_repo once"
  - "A JSON Version value that decodes to a non-object (list, number) gives null package and norm"
patterns-established:
  - "Value extraction runs over every line of the entry, heading included (texts[start:end])"
requirements-completed: [PARSE-01, PARSE-02]
coverage:
  - id: D1
    description: "version_package and version_norm from JSON, backtick JSON, @org/pkg X.Y.Z (mid-string, trailing note) and bare X.Y.Z; unknown, notes, empty, backtick-only and deeply nested JSON give nulls"
    requirement: PARSE-02
    verification:
      - kind: unit
        ref: "tests/test_parser_values.py (version tests, 13)"
        status: pass
    human_judgment: false
  - id: D2
    description: "inline_urls in first-appearance order, de-duplicated, heading included, trailing ).,  trimmed, stopping before a backtick"
    requirement: PARSE-01
    verification:
      - kind: unit
        ref: "tests/test_parser_values.py (inline URL tests, 5)"
        status: pass
    human_judgment: false
  - id: D3
    description: "upstream_refs sorted and unique from issue URLs and owner/name#N for the profile repo, case-insensitive; pull URLs, other repos, path-prefixed shorthand, #0, letter-suffixed and over-nine-digit numbers excluded"
    requirement: PARSE-01
    verification:
      - kind: unit
        ref: "tests/test_parser_values.py (upstream ref tests, 10)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Real log, read-only: incedental parse reports 206 entries; status kinds open 155, upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1, missing 4"
    requirement: PARSE-01
    verification: []
    human_judgment: true
    rationale: "Operator-only check: the real incident log may not be read by the executor or copied into the repo (D-30)"
duration: 3min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 04: Version, URL and Upstream-Ref Extraction Summary

**Every entry now carries version_package and version_norm from the four real-log Version shapes, its http(s) URLs in order, and the sorted issue numbers it cites for the configured upstream repo; no Version, URL or issue text can raise a traceback.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-06T16:35:53.488Z
- **Completed:** 2026-12-06T16:38:35.507Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `_version_parts`: backtick unwrap, empty guard, JSON decode catching `ValueError` and `RecursionError`, `PACKAGE_VERSION_PATTERN` search, first-word fallback; `VERSION_TOKEN_PATTERN` fullmatch keeps the token verbatim.
- `_inline_urls`: `URL_PATTERN` over heading and body lines, `rstrip(").,")`, `dict.fromkeys` de-duplication.
- `_upstream_refs`: issue-URL and shorthand patterns with `re.IGNORECASE`, `[1-9][0-9]{0,8}\b` numbers and a `(?<![\w./-])` lookbehind.

## TDD

- **RED** `18d4ed2`: 16 targets failed on their planned assertions (null package/norm, empty inline_urls, empty upstream_refs); summary `16 failed, 12 deselected`; 12 controls `12 passed, 16 deselected`; existing suite 239 passed. JUnit XML evidence classified `RED_EVIDENCE_OK` (target_test_failed, 16/16 fail). Semantic assessment: every target executed and failed for the intended reason; no collection, import or fixture fault.
- **GREEN** `7b6cd5e`: `tests/test_parser_values.py` 28 passed; full suite 267 passed; ruff check, ruff format --check and mypy --strict clean.
- **Negative control:** with `URL_TRAILING_CHARS` set to empty, `_inline_urls` returns the three URLs with their `,` `.` `)` kept, so the trim test is the one that proves the trim.
- **REFACTOR:** none needed.

## Task Commits

1. **Task 1: RED - version, URL and upstream-ref tests** - `18d4ed2` (test)
2. **Task 2: GREEN - version parts, inline URLs, upstream refs** - `7b6cd5e` (feat)

## Files Created/Modified

- `src/incedental/parser.py` - version, URL and upstream-ref extraction wired into `_entry`
- `tests/test_parser_values.py` - 28 tests (16 targets, 12 controls)

## Decisions Made

- `_upstream_refs(texts, repo)` receives the regex-escaped repo; `parse_log` computes `re.escape(profile.upstream_repo)` once.
- A JSON Version value that is not an object gives null package and norm.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## Pending Human Check

Real log, read-only (D-30): with a profile whose log_path is the operator's incident log, run `uv run incedental --config PROFILE parse` and confirm entry_count 206 and status_kind counts open 155, upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1, missing 4. Not run by the executor: project rules forbid it reading that log.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Every PARSE-01 parse field is populated. Ready for 02-05.

---
*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Completed: 2026-12-06*

## Self-Check: PASSED
