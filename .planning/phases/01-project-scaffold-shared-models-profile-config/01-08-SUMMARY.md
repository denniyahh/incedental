---
phase: 01-project-scaffold-shared-models-profile-config
plan: 08
subsystem: config
tags: [profile, loader, exit-codes, int-digit-limit, futurewarning, backstop, tdd, gap-closure]
status: complete
requires: [01-07]
provides:
  - min_version_for_active part longer than the int digit limit reported as "min_version_for_active: must be a numeric version X.Y.Z" (exit 2)
  - pii_patterns entry with ambiguous set syntax ("[[a]") reported as "pii_patterns[i]: does not compile (ambiguous syntax)" under any warning filter (exit 2)
  - validation backstop mapping an unhandled ValueError, RecursionError or Warning during the schema/path checks to "(root): could not be validated" (exit 2)
affects: [phase-06-agent-skill]
actuals:
  tokens: 2287
  tasks: 2
  commits: 2
plan_head_before: 27b5b62e0f103f1ab96c8dfed0b37da6b0a85a74
plan_head_after: 99075703838a2357ad7397f9b8f12ec62af3bac6
tech-stack:
  added: []
  patterns:
    - FutureWarning promoted to an error inside warnings.catch_warnings around re.compile, so the verdict ignores the caller's filters
    - one narrow backstop (ValueError, RecursionError, Warning) around the schema and path checks only; Profile construction and file read stay outside
key-files:
  created: []
  modified:
    - src/incedental/config.py
    - tests/test_cli.py
key-decisions:
  - "CR-01 closed by catching ValueError in _parse_version rather than bounding VERSION_PATTERN, so every version that loaded before still loads"
  - "WR-03 closed by promoting FutureWarning to a pattern problem inside the loader, so one profile is valid or invalid regardless of PYTHONWARNINGS"
requirements-completed: [CONF-01, CONF-02, CONF-03]
coverage:
  - id: D1
    description: "4301-digit version part exits 2 with the version problem line, empty stdout, no traceback (child pinned to the default int digit limit)"
    requirement: CONF-02
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_oversized_version_part_exits_2_without_traceback"
        status: pass
    human_judgment: false
  - id: D2
    description: "[[a] exits 2 with exactly one ambiguous-syntax line under PYTHONWARNINGS=error and with PYTHONWARNINGS unset"
    requirement: CONF-02
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_nested_set_pattern_exits_2_under_warnings_as_errors"
        status: pass
      - kind: integration
        ref: "tests/test_cli.py#test_nested_set_pattern_exits_2_with_one_line_under_default_warnings"
        status: pass
    human_judgment: false
  - id: D3
    description: "backstop: ValueError, RecursionError, FutureWarning in either seam exit 2 with one (root) line; TypeError still propagates"
    requirement: CONF-03
    verification:
      - kind: unit
        ref: "tests/test_cli.py#test_unexpected_error_in_validation_exits_2"
        status: pass
      - kind: unit
        ref: "tests/test_cli.py#test_unexpected_type_error_in_validation_propagates"
        status: pass
    human_judgment: false
duration: 4min
completed: 2026-12-04
---

# Phase 1 Plan 08: version digit limit, nested-set pattern and validation backstop Summary

An over-long `min_version_for_active` part and an ambiguous `[[a]` pattern now exit 2 with one `<key path>: <problem>` line instead of exit 1 with a traceback (closes 01-REVIEW CR-01 and WR-03), and any other ValueError, RecursionError or warning-as-error escaping validation becomes the single line `(root): could not be validated`.

## TDD Gate Compliance

- **RED** `e289989` `test(01-08): add failing tests for version limit, nested set, backstop`: `uv run pytest tests/test_cli.py -q -k "oversized_version_part or nested_set_pattern or unexpected_error"` exited 1 with `9 failed, 28 deselected`. `--tb=line -rN` evidence: 3 lines `AssertionError: assert 1 == 2` (the three real-process tests), and `ValueError=2`, `RecursionError=2`, `FutureWarning=2` lines `<cls>: backstop-probe` (the six backstop cases). Control `-k "not (...)"`: 28 passed, exit 0, including the TypeError control. `mypy --strict tests`, `ruff check tests`, `ruff format --check tests` exit 0.
- **GREEN** `9907570` `fix(01-08): reject oversized versions and nested sets, add backstop`: commit gated on exit codes of full `uv run pytest -q` (136 passed), `ruff check .`, `ruff format --check .`, `mypy --strict src tests`. New selection with the TypeError control: `10 passed`. Specific-wins / exit-1 control selection (`missing_profile_file or directory_as_profile or oversized_integer or deeply_nested or nul_byte`): `6 passed`.
- **REFACTOR**: none needed.

Probe outputs: `uv run python -I -W ignore` on `_regex_problem` printed `(' (ambiguous syntax)', None)`; `_parse_version` printed `(None, (1, 22, 0))`; both exit 0.

## Edits (src/incedental/config.py)

1. `_parse_version`: `int()` unpacking inside try; ValueError returns None (int digit limit).
2. `_regex_problem`: `re.compile` under `warnings.catch_warnings(action="error", category=FutureWarning)`; FutureWarning returns `" (ambiguous syntax)"`. Problem string never built from the pattern or warning text.
3. `UNVALIDATED_PROBLEM` constant; `load_profile` wraps only the `_schema_problems` and `_path_values` calls in `except (ValueError, RecursionError, Warning)` raising `ProfileError((UNVALIDATED_PROBLEM,))`; docstring sentence added.

## Commits

| Task | Commit | Files |
|------|--------|-------|
| 1 RED | e289989 | tests/test_cli.py |
| 2 GREEN | 9907570 | src/incedental/config.py |

## Deviations from Plan

None - plan executed exactly as written. (The backstop clause keeps parentheses: `except (...) as exc` requires them, and `ruff format --check` accepted it.)

## Self-Check: PASSED
- FOUND: src/incedental/config.py, tests/test_cli.py
- FOUND: e289989, 9907570 (ancestors of HEAD)
