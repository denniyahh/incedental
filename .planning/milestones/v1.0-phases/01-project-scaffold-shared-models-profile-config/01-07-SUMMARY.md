---
phase: 01-project-scaffold-shared-models-profile-config
plan: 07
subsystem: config
tags: [profile, loader, exit-codes, expanduser, nul-byte, tdd, gap-closure]
status: complete
requires: [01-06]
provides:
  - Path.expanduser ValueError (NUL byte or unencodable char in a ~user name) mapped to "<key>: cannot expand ~ to a home directory"
  - one real-process test asserting exit 2, empty stdout, exact one-line stderr, no traceback for log_path "~a\x00b/x"
affects: [phase-06-agent-skill]
actuals:
  tokens: 488
  tasks: 2
  commits: 2
plan_head_before: 87adc8706074bd6df08b5fa04942f14e2aef15a8
plan_head_after: 8834869044df392db8fad31953cc40bd6fdd458d
tech-stack:
  added: []
  patterns:
    - one except clause for RuntimeError and ValueError from expanduser; problem string never built from the value or exception
key-files:
  created: []
  modified:
    - src/incedental/config.py
    - tests/test_cli.py
key-decisions:
  - "Kept ruff format's PEP 758 form 'except RuntimeError, ValueError:' over the plan's parenthesised form; the parenthesised form fails ruff format --check (target py315)"
requirements-completed: [CONF-02, CONF-03]
coverage:
  - id: D1
    description: "log_path '~a\\x00b/x' exits 2 with 'log_path: cannot expand ~ to a home directory', empty stdout, no traceback, path not echoed"
    requirement: CONF-02
    verification:
      - kind: integration
        ref: "tests/test_cli.py#test_nul_byte_in_tilde_path_exits_2_without_traceback"
        status: pass
    human_judgment: false
  - id: D2
    description: "unknown-user RuntimeError message unchanged (control)"
    requirement: CONF-03
    verification:
      - kind: unit
        ref: "tests/test_config_paths.py#test_rejects_tilde_for_unknown_user"
        status: pass
    human_judgment: false
duration: 3min
completed: 2026-12-04
---

# Phase 1 Plan 07: expanduser ValueError gap closure Summary

`_absolute_path` now catches `ValueError` alongside `RuntimeError` from `Path.expanduser`, so a `~user` path holding a NUL byte or a lone surrogate exits 2 with one `<key>: cannot expand ~ to a home directory` line instead of exit 1 and a traceback (closes 01-REVIEW CR-01).

## TDD Gate Compliance

- **RED** `5c55b7a` `test(01-07): add failing test for NUL byte in ~user path`: `uv run pytest tests/test_cli.py -q -k nul_byte` exited 1, `1 failed`, failure `E assert 1 == 2` with the child's stderr ending `ValueError: embedded null byte`. Control: `-k "not nul_byte"` gave 26 passed, exit 0; `mypy --strict tests` clean.
- **GREEN** `8834869` `fix(01-07): map expanduser ValueError to a profile error`: commit gated on exit codes of full `pytest` (126 passed), `ruff check .`, `ruff format --check .`, `mypy --strict src tests`. `-k nul_byte` gives 1 passed; `test_config_paths.py -k unknown_user` gives 1 passed (control).
- **REFACTOR**: none needed.

Surrogate probe output: `None ['log_path: cannot expand ~ to a home directory']`.

## Commits

| Task | Commit | Files |
|------|--------|-------|
| 1 RED | 5c55b7a | tests/test_cli.py |
| 2 GREEN | 8834869 | src/incedental/config.py |

## Deviations from Plan

**1. [Rule 3 - Blocking] PEP 758 except form instead of the parenthesised form**
- **Found during:** Task 2
- **Issue:** the plan's artifact `contains: "except (RuntimeError, ValueError)"` and its `rg` check conflict with its own gate: ruff format (target py315) rewrites the clause to `except RuntimeError, ValueError:` and `ruff format --check` exits 1 on the parenthesised form (checked by piping the parenthesised variant through `ruff format --check --stdin-filename`). Same situation as 01-06.
- **Fix:** kept the formatter's output; semantics are identical, the RED test turned green. `rg -c "except RuntimeError, ValueError:" src/incedental/config.py` prints 1.
- **Commit:** 8834869

WR-01, WR-02 and IN-01 to IN-06 (including IN-03, NUL without `~`) remain open and untouched, per the operator's fix-now scope.

## Self-Check: PASSED
- FOUND: src/incedental/config.py, tests/test_cli.py
- FOUND: 5c55b7a, 8834869 (ancestors of HEAD)
