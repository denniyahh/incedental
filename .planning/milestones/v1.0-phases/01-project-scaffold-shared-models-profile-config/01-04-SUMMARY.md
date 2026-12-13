---
phase: 01-project-scaffold-shared-models-profile-config
plan: 04
subsystem: config
tags: [profile, validation, formats, regex, privacy, tdd]
status: complete
requires: [01-03]
provides:
  - field-role, owner/name repo, X.Y.Z version and pii regex checks inside the collect-all validator
  - REQUIRED_FIELD_ROLES, REPO_PATTERN, VERSION_PATTERN constants in incedental.config
affects: [01-05, phase-04-pii-scanner, phase-05-gh-filing]
tech-stack:
  added: []
  patterns:
    - _all_of(type check, format check) composes checkers in _VALUE_CHECKS; format checks skip values of the wrong type
    - fullmatch for every format regex; [0-9] instead of \d for ASCII-only digits
key-files:
  created:
    - tests/test_config_formats.py
  modified:
    - src/incedental/config.py
decisions:
  - "Format checks run only on values of the right type (non-empty strings, lists, objects), so a wrong-type value yields one problem, not two"
  - "Field-role checks run whenever fields is an object, independent of label types; unknown roles in document order, then missing required roles in REQUIRED_FIELD_ROLES order"
  - "re.compile OverflowError (oversized repeat count) is reported like re.error, as 'pii_patterns[i]: invalid regular expression: the repetition number is too large'"
metrics:
  duration: 5min
  completed: 2026-12-04
requirements: [CONF-01, CONF-02]
actuals:
  tokens: 3201
  tasks: 2
  commits: 2
plan_head_before: 8a090ce30960f1665597062e38fa4abc569588ed
plan_head_after: e9a05d9ef34a3e0cdd0ee553572f2c8f6dc46f5c
---

# Phase 01 Plan 04: Profile Value Formats Summary

`load_profile` now rejects unknown or missing field roles (exact code-point match, no case folding), non-owner/name repositories, non-ASCII or non-X.Y.Z versions and uncompilable pii regexes, all in the same collect-all report the CLI prints with exit 2; a bad regex is named by index only.

## RED

- `tests/test_config_formats.py`: 24 must-trip cases (`test_rejects_*`) and 9 must-pass controls (`test_accepts_*`), each must-trip asserting `ProfileError.problems ==` an exact tuple (the combined case asserts length 3 plus containment, as planned).
- `uv run pytest tests/test_config_formats.py -q -k rejects` exited 1 with 24 failed; `-k accepts` exited 0 with 9 passed.
- Failure reasons (JUnit report): 16 `DID NOT RAISE ProfileError` (repos, `01.2.3`, `1.2.3\n`, the Arabic-Indic digit, missing roles, bad regexes accepted), 3 `ValueError ... is not a valid FieldRole` (unknown, case, homoglyph role), 4 `ValueError` from the old `_parse_version` (`1.2`, `v1.2.3`, `1.2.3-rc1`, combined case), and the CLI test on `exit 1 == 2`. These are the reasons the plan predicted.
- Classifier: `check tdd-red-evidence` on the JUnit XML record returned `RED_EVIDENCE_OK` (`target_test_failed`, target `test_rejects_uncompilable_pattern_by_index`, 24 tests, 24 fail).
- semanticAssessment: every target test executed and failed on the absence of the planned behaviour; no collection, import or fixture fault.

## GREEN

- `src/incedental/config.py`: constants `REQUIRED_FIELD_ROLES`, `REPO_PATTERN`, `VERSION_PATTERN`; helpers `_all_of`, `_check_field_roles`, `_check_repo`, `_check_version`, `_regex_problem`, `_check_patterns`; `_parse_version` now returns `None` on no match and is reused by the check and by `load_profile`. Regex problems are built from `exc.msg` and `exc.pos` only.
- Gate: `uv run pytest -q` 102 passed; `ruff check`, `ruff format --check` and `mypy --strict src tests` clean.
- Negative controls (each mutation applied, the named tests run, source restored and compared byte-for-byte):
  - `\d` instead of `[0-9]` in VERSION_PATTERN: the Arabic-Indic version case fails.
  - `key.casefold()` in the role check: the case-only role test fails.
  - `.`/`..` repo-name rule removed: both `owner/.` and `owner/..` cases fail.
  - `OverflowError` branch removed: the oversized-repeat test fails.
  - `str(exc)` instead of `exc.msg`/`exc.pos`: the multi-line pattern test fails on the `(line 2, column 1)` suffix (a single-line pattern cannot tell the two apart).

## REFACTOR

None; GREEN code needed no clean-up.

## Commits

| Task | Phase | Commit | Message |
|------|-------|--------|---------|
| 1 | RED | 8cb1efd | test(01-04): add failing profile value format tests |
| 2 | GREEN | e9a05d9 | feat(01-04): enforce profile value formats in collect-all validator |

## TDD Gate Compliance

RED commit `8cb1efd` precedes GREEN commit `e9a05d9`; RED evidence classified `RED_EVIDENCE_OK`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Oversized repeat count crashed the regex check**
- **Found during:** Task 2
- **Issue:** `re.compile("x{4294967296}")` raises `OverflowError`, not `re.error`, so the planned `except re.error` would let it escape `load_profile` as an uncaught exception instead of a CONF-02 validation problem.
- **Fix:** `_regex_problem` also catches `OverflowError` and reports its fixed message; new test `test_rejects_pattern_with_oversized_repeat_count` (also asserts the pattern text is absent).
- **Files modified:** src/incedental/config.py, tests/test_config_formats.py
- **Commit:** e9a05d9

**2. [Rule 2 - Missing test] Multi-line pattern pins the no-`str(exc)` rule**
- **Found during:** Task 2 negative controls
- **Issue:** the planned tests could not distinguish `str(exc)` from `exc.msg` + `exc.pos`, so the plan's D-14 wording rule was untested.
- **Fix:** `test_rejects_multiline_pattern_without_line_suffix`.
- **Commit:** e9a05d9

## Threat Flags

| Flag | File | Description |
|------|------|-------------|
| threat_flag: info-disclosure | src/incedental/config.py | Some `re.error` messages quote fragments of the pattern: `(?P=privatename)` gives `unknown group name 'privatename'`; also `bad escape \q`, `bad character range z-a`, `redefinition of group name 'n'`. The full entry text never appears, but a group name or 2-3 characters can. Built exactly as the plan specifies (`exc.msg`); whether P3 should also forbid fragments is an open operator decision. |

## Self-Check: PASSED

- FOUND: tests/test_config_formats.py, src/incedental/config.py
- FOUND: 8cb1efd, e9a05d9 (ancestors of HEAD)
