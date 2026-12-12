---
phase: 01-project-scaffold-shared-models-profile-config
plan: 02
subsystem: cli
status: complete
tags: [python, argparse, cli, exit-codes, profile, tdd]
requires:
  - "01-01: incedental.models ExitCode/FieldRole, pyproject console script incedental = incedental.cli:main"
provides:
  - "incedental.cli: SUBCOMMANDS (7 D-11 names), build_parser(), main(argv) -> int with the D-05 exit-code mapping"
  - "incedental.config: Profile (frozen, slots, 11 fields), ProfileError(problems), ProfileReadError(reason), load_profile(path)"
  - "python -m incedental entry point"
  - "tests/conftest.py fixtures: valid_profile_dict, write_profile, valid_profile_path"
affects: [01-03, 01-04, 01-05]
tech-stack:
  added: []
  patterns:
    - "ArgumentParser subclass overriding error() to exit 1; color=False on parser and every subparser"
    - "read_bytes -> decode('utf-8') -> json.loads, each failure mapped to a distinct typed error"
    - "domain module raises, cli.py alone prints and chooses the exit code"
key-files:
  created:
    - src/incedental/__main__.py
    - src/incedental/config.py
    - src/incedental/cli.py
    - tests/conftest.py
    - tests/test_cli.py
  modified: []
decisions:
  - "Usage errors exit 1 through _Parser.error; -h/--help keeps argparse's stdout + exit 0"
  - "Unreadable profile (OSError) exits 1 with 'cannot read: {strerror}'; non-UTF-8 and malformed JSON exit 2 with one D-14 line"
  - "load_profile reports the first JSON syntax error only (D-13); Plans 03-05 add the collect-all validation at the same function"
requirements-completed: [CONF-01, CONF-02, CONF-03]
duration: ~4 min (from first to last task commit timestamps plus setup)
completed: 2026-12-04
estimate:
  tokens: 75000
  tasks: 2
actuals:
  tokens: 3700
  tasks: 2
  commits: 4
plan_head_before: 54ee8ca7eb7a434ca16c3b4eae839389b1d3c000
plan_head_after: 36f09c10164b51f09b35b1e6503f855a2930b59c
---

# Phase 01 Plan 02: CLI Exit-Code Contract and Profile Loading Summary

argparse CLI with seven not-implemented subcommand stubs that load `--config` first, usage and unreadable-file errors on exit 1, malformed or non-UTF-8 profiles on exit 2 with one `incedental: profile {path}: ...` line, and colour-free stderr under `FORCE_COLOR`.

## What Was Built

- `src/incedental/cli.py`: `_Parser` (usage error → usage + `incedental: error: {message}`, exit 1), `build_parser()` with required `--config PATH` and required subcommands from `SUBCOMMANDS`, `main()` that loads the profile before dispatch and maps `ProfileReadError` → 1, `ProfileError` → 2 (one stderr line per problem), otherwise the stub line → 1. Nothing is written to stdout.
- `src/incedental/config.py`: `Profile` dataclass with the eleven fields; `load_profile` builds it from a well-formed document (FieldRole-keyed `MappingProxyType` for `fields`, tuple-valued `fork_labels`, tuple `pii_patterns`, `min_version_for_active` as a 3-int tuple, `issue_template` joined onto `local_checkout`).
- `src/incedental/__main__.py`: `raise SystemExit(main())`.
- Tests: 3 tracer subprocess tests (module entry, console script, missing-profile control) and 20 contract tests (7 parametrised stubs, ordering, three usage errors, two read errors, four decode errors, a real-process exit 2, ANSI check plus colour-positive control).

## Task Commits

| Task | Gate | Commit | Message |
|------|------|--------|---------|
| 1 (tracer) | RED | 63b7dc5 | test(01-02): add failing tracer tests for parse stub entry points |
| 1 (tracer) | GREEN | 240c2ee | feat(01-02): wire parse stub end to end through both entry points |
| 2 | RED | 6da82a2 | test(01-02): add failing CLI contract tests for exit codes and stderr |
| 2 | GREEN | 36f09c1 | feat(01-02): enforce CLI exit-code contract and seven subcommand stubs |

## TDD Gate Compliance

- Task 1 RED: the two stub tests failed on their stderr assertions (`ModuleNotFoundError` traceback instead of the stub line); the missing-profile control passed.
- Task 2 RED: 18 new tests failed against the Task 1 code; the `FORCE_COLOR` control and the `parse` stub case passed.
- GREEN: `ruff check`, `ruff format --check`, `mypy --strict src tests`, `pytest -q` all exit 0 (31 passed, whole suite).
- No REFACTOR commit: nothing to clean up.
- Tracer feedback gate: workflow is interactive with `human_verify_mode` end-of-phase and an automated-only `<verify>`; it re-ran green before expansion, so no checkpoint.

## Verification

- `uv run pytest tests/test_cli.py -q -k "exits_2 or exits_1 or force_color or ansi or stub"`: 23 passed.
- `uv run pytest tests/test_cli.py -q -k subcommand_stub_runs_after_profile_load`: 7 passed.
- Negative control on the colour guard: with `color=False` removed from `cli.py`, `test_usage_error_has_no_ansi_under_force_color` failed with `'\x1b[' not in '\x1b[1;34mu...'`; restored, it passes.

## Deviations from Plan

None - plan executed exactly as written.

## Known Stubs

| File | What | Reason |
|------|------|--------|
| src/incedental/cli.py (`main`) | All seven subcommands write `incedental: {name}: not implemented yet` and exit 1 | Intentional Phase 1 contract (D-11); later phases replace each handler. Not added to `.planning/WINDOWS.md` because they are the specified shape, not defects. |

## Next Phase Readiness

- A well-formed JSON profile missing a required key, or a non-object document such as `[]`, currently raises an uncaught `KeyError` (`{}`) or `TypeError` (`[]`) with a traceback (checked with `python -m incedental`); Plans 03-05 add the D-06–D-10/D-13/D-15 validation at `load_profile`, which must turn these into `ProfileError` problems (exit 2).

## Self-Check: PASSED

- FOUND: src/incedental/__main__.py, src/incedental/config.py, src/incedental/cli.py, tests/conftest.py, tests/test_cli.py
- FOUND: 63b7dc5, 240c2ee, 6da82a2, 36f09c1 (ancestors of HEAD)
