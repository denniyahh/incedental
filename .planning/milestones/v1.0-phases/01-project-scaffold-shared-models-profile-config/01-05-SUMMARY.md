---
phase: 01-project-scaffold-shared-models-profile-config
plan: 05
subsystem: config
tags: [profile, paths, containment, tilde, tdd, quality-gate]
status: complete
requires: [01-04]
provides:
  - ~ expansion, absolute-path rule and normalisation for log_path and local_checkout
  - lexical issue_template containment under local_checkout, stored as a normalised absolute path
  - ABSOLUTE_PATH_KEYS and TEMPLATE_PROBLEM constants in incedental.config
affects: [phase-02-apply-status, phase-04-render-template]
tech-stack:
  added: []
  patterns:
    - Path.expanduser then os.path.normpath; no resolve() and no filesystem access at load
    - os.path.normpath(checkout / value) before PurePath.is_relative_to, since pathlib keeps ".."
    - path problems appended to the same collect-all list after the schema problems
key-files:
  created:
    - tests/test_config_paths.py
  modified:
    - src/incedental/config.py
decisions:
  - "An unexpandable ~user prefix (Path.expanduser raises RuntimeError) is reported as '{key}: cannot expand ~ to a home directory' instead of escaping load_profile as a crash"
  - "Path problems are appended after all schema problems in one ProfileError; issue_template is checked only when local_checkout was accepted, so a bad checkout yields no cascading template problem"
metrics:
  duration: 6min
  completed: 2026-12-04
requirements: [CONF-01, CONF-02, CONF-03]
actuals:
  tokens: 3059
  tasks: 2
  commits: 2
plan_head_before: e31160e1b34d1c6a9d43592a9f92e949341e93fc
plan_head_after: 07af2ce5ba183e04761c850857680e989e9ef11b
---

# Phase 01 Plan 05: Profile Paths Summary

`load_profile` now expands a leading `~` in `log_path` and `local_checkout` against the running process's HOME, rejects paths that are still relative, collapses `.`/`..` without touching the filesystem, and accepts `issue_template` only as a relative path strictly inside `local_checkout`; the four CONF-03 gates pass on the finished phase.

## RED

- Commit `5a9e509` adds `tests/test_config_paths.py` (19 tests: 4 controls, 3 new-behaviour, 12 must-trip including 7 parametrised template cases).
- `uv run pytest tests/test_config_paths.py -q -k "rejects or expands or normalises"` exited 1: 15 failed, 0 errors. `-k accepts` exited 0: 4 passed.
- Failure reasons: 11 `DID NOT RAISE ProfileError` (relative paths, escaping/absolute/`~` templates, unknown-user `~`), 2 un-normalised `..` segments in the stored path, 1 child stdout still `~/logs/incidents.md`, 1 CLI exit 1 (parse stub) instead of 2. These are the reasons the plan predicted.
- Classifier: `check tdd-red-evidence` on the JUnit XML record returned `RED_EVIDENCE_OK` (`target_test_failed`, target `test_rejects_escaping_template_through_cli_with_exit_2`, 15 tests, 15 fail).
- Semantic assessment: every target executed and failed on an assertion for the planned behaviour; no collection, import or fixture fault.

## GREEN

- Commit `07af2ce`, `src/incedental/config.py`: helpers `_absolute_path` (expanduser, absolute check, normpath), `_contained_template` (rejects `~` prefix, absolute, equal-to-checkout and escaping values after normpath), `_path_values` (runs both only on non-empty string values); `load_profile` stores the returned paths.
- `test_expands_tilde_against_child_home` and its control `test_accepts_absolute_paths_regardless_of_home_in_child_process` both pass; the child gets `HOME` and `cwd` set on the subprocess only.
- Negative controls (each guard removed in place, the matching tests run, source restored and compared byte-for-byte with `cmp`):
  - normpath removed from the containment join: 5 template tests fail.
  - `joined == checkout` removed: 3 fail (`.`, `./`, `a/..`).
  - `~` prefix check on the template removed: 1 fails (`~/x.yml`).
  - normpath removed from `_absolute_path`: the dot-segment test fails.
  - `expanduser` removed: the child HOME test and the unknown-user test fail.
- Phase gate (CONF-03): `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy --strict src tests` (Success, 11 files) and `uv run pytest -q` (122 passed) all exited 0.

## REFACTOR

None; GREEN code needed no clean-up.

## Commits

| Task | Phase | Commit | Message |
|------|-------|--------|---------|
| 1 | RED | 5a9e509 | test(01-05): add failing profile path tests |
| 2 | GREEN | 07af2ce | feat(01-05): expand, check and contain profile paths |

## TDD Gate Compliance

RED commit `5a9e509` precedes GREEN commit `07af2ce`; RED evidence classified `RED_EVIDENCE_OK`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `~user` with an unknown user would crash the loader**
- **Found during:** Task 1 (designing the expansion)
- **Issue:** `Path("~no-such-user/x").expanduser()` raises `RuntimeError`, which would escape `load_profile` as a traceback instead of a profile error with exit 2.
- **Fix:** `_absolute_path` catches `RuntimeError` and reports `{key}: cannot expand ~ to a home directory`; test `test_rejects_tilde_for_unknown_user` added in the RED commit.
- **Files modified:** src/incedental/config.py, tests/test_config_paths.py
- **Commits:** 5a9e509, 07af2ce

## Next-Phase Notes

- **Phase 4 render-template (threat T-1-16, transferred):** the load-time containment check is lexical only. Before reading the template, render-template must call `resolve(strict=True)` on both `issue_template` and `local_checkout` and repeat the `is_relative_to` containment check, so a symlink inside the checkout cannot point outside it.
- **Phase 2 apply-status:** `Profile.log_path` is absolute and normalised but not checked for existence; the subcommand must check it before writing (D-09).

## Self-Check: PASSED
