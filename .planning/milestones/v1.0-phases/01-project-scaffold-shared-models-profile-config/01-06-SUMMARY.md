---
phase: 01-project-scaffold-shared-models-profile-config
plan: 06
subsystem: config
tags: [profile, loader, exit-codes, recursion, int-digit-limit, tdd, gap-closure]
status: complete
requires: [01-05]
provides:
  - json.loads RecursionError mapped to ProfileError "(root): JSON nesting is too deep"
  - json.loads ValueError (int-string digit limit) mapped to ProfileError "(root): integer literal is too long"
  - re.compile RecursionError in _regex_problem mapped to "pii_patterns[i]: does not compile"
  - three real-process tests asserting exit 2, empty stdout, one stderr line, no traceback
affects: [phase-06-agent-skill]
actuals:
  tokens: 1246
  tasks: 2
  commits: 2
plan_head_before: a92e3a69b4c6cd766b5b967d71f3ec77e2c61a4c
plan_head_after: 9e08e483c737ab85d5c6e9891da005131784205f
tech-stack:
  added: []
  patterns:
    - except json.JSONDecodeError precedes except ValueError (JSONDecodeError subclasses ValueError)
    - child-process env pinned per test (PYTHONINTMAXSTRDIGITS), os.environ untouched
key-files:
  created: []
  modified:
    - src/incedental/config.py
    - tests/test_cli.py
key-decisions:
  - "Wording '(root): integer literal is too long' over CR-01's 'number literal': only integer literals hit the digit limit"
  - "Kept ruff format's PEP 758 form 'except OverflowError, RecursionError:' over the plan's parenthesised form; the format gate takes precedence"
requirements-completed: [CONF-02, CONF-03]
coverage:
  - id: D1
    description: "5001-digit integer profile exits 2 with '(root): integer literal is too long', no traceback"
    requirement: CONF-03
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_oversized_integer_profile_exits_2_without_traceback"
        status: pass
    human_judgment: false
  - id: D2
    description: "200000-deep nested profile exits 2 with '(root): JSON nesting is too deep', no traceback"
    requirement: CONF-03
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_deeply_nested_profile_exits_2_without_traceback"
        status: pass
    human_judgment: false
  - id: D3
    description: "pii_patterns entry with 1000 nested groups exits 2 with 'pii_patterns[0]: does not compile', pattern text absent"
    requirement: CONF-02
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_deeply_nested_pattern_exits_2_without_traceback"
        status: pass
    human_judgment: false
duration: 2min
completed: 2026-12-04
---

# Phase 1 Plan 06: Loader Crash Inputs Gap Closure Summary

**json.loads RecursionError/ValueError and re.compile RecursionError now become exit-2 ProfileErrors with one `<key path>: <problem>` line instead of an exit-1 traceback, closing both 01-VERIFICATION gaps (01-REVIEW CR-01, CR-02).**

## Performance

- **Duration:** 2 min (measured from the plan ledger, written at the RED commit; test authoring before it is not counted)
- **Completed:** 2026-12-04T23:54:37Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- RED: three real-process tests (`*_exits_2_without_traceback`) failed 3/3 on `assert 1 == 2` (the escaped exception exited 1); the 23 existing CLI tests passed as the control.
- GREEN: `load_profile` adds `except RecursionError` and `except ValueError` after the unchanged `except json.JSONDecodeError`; `_regex_problem` catches `OverflowError, RecursionError`. Three tests now pass 3/3.
- JSONDecodeError path unchanged: malformed, empty-file and BOM tests pass (5 passed); pattern tests in test_config_formats.py pass (6 passed).
- Full gate: pytest 125 passed, ruff check, ruff format --check and mypy --strict src tests all exit 0.

## Task Commits

1. **Task 1: RED — three real-process tests** - `d43a492` (test)
2. **Task 2: GREEN — map RecursionError and ValueError to ProfileError** - `9e08e48` (fix)

## Files Created/Modified

- `src/incedental/config.py` - two new except clauses in `load_profile`, widened clause in `_regex_problem`, docstring extended
- `tests/test_cli.py` - constants `OVERSIZED_INT_DIGITS`, `JSON_NESTING_DEPTH`, `REGEX_GROUP_DEPTH`, `PATTERN_MARKER`; helper `_default_int_digit_limit_env`; three tests

## Decisions Made

- Problem strings are fixed text plus `ROOT_PATH` or the entry index; nothing from the exception or the pattern is echoed (CONF-02).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] ruff S105 on the marker constant**
- **Found during:** Task 1
- **Issue:** a constant named `PATTERN_SECRET = "secretuser"` tripped ruff S105 (hardcoded password).
- **Fix:** renamed it `PATTERN_MARKER`; the value `secretuser` and the no-echo assertion are unchanged.
- **Files modified:** tests/test_cli.py
- **Committed in:** d43a492

**2. [Rule 3 - Blocking] ruff format rewrites the parenthesised except tuple**
- **Found during:** Task 2
- **Issue:** with the project's Python target, `ruff format` rewrites `except (OverflowError, RecursionError):` to the PEP 758 form `except OverflowError, RecursionError:`, so `ruff format --check` failed on the plan's literal form.
- **Fix:** kept the formatter's form (same semantics). The plan check `rg -c "except \(OverflowError, RecursionError\)"` therefore prints nothing; the equivalent check `rg -n "except OverflowError, RecursionError" src/incedental/config.py` finds line 195.
- **Files modified:** src/incedental/config.py
- **Committed in:** 9e08e48

---

**Total deviations:** 2 auto-fixed (both Rule 3). **Impact on plan:** naming and formatting only; behaviour as planned.

## TDD Gate Compliance

- RED `d43a492` `test(01-06):` touches tests/test_cli.py only; failing direction is `assert 1 == 2` x3 with pytest exit 1.
- GREEN `9e08e48` `fix(01-06):` touches src/incedental/config.py only and follows RED.
- REFACTOR: none needed.

## Issues Encountered

None.

## Next Phase Readiness

Both 01-VERIFICATION gaps are closed by passing tests; phase 1 is ready for re-verification.

## Self-Check: PASSED

- FOUND: src/incedental/config.py, tests/test_cli.py
- FOUND: d43a492, 9e08e48 (ancestors of HEAD)
