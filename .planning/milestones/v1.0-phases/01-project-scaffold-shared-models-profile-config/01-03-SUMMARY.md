---
phase: 01-project-scaffold-shared-models-profile-config
plan: 03
subsystem: config
tags: [profile, schema, validation, tdd]
status: complete
requires: [01-02]
provides:
  - collect-all profile schema validation behind load_profile
  - REQUIRED_KEYS / OPTIONAL_KEYS constants in incedental.config
affects: [01-04, 01-05]
tech-stack:
  added: []
  patterns:
    - json.loads object_pairs_hook (_ProfileObject) recording duplicate keys
    - per-key checker table (_VALUE_CHECKS) appending to one problem list
key-files:
  created:
    - tests/test_config_schema.py
  modified:
    - src/incedental/config.py
decisions:
  - "Schema problems are ordered: root type, duplicate keys (root, fields, fork_labels), unknown keys, missing required keys, then per-key type/empty-string problems in REQUIRED_KEYS + OPTIONAL_KEYS order"
  - "A duplicated key keeps collect-all behaviour: the hook records it and the validator reports it; no exception is raised from the hook"
metrics:
  duration: 6min
  completed: 2026-12-04
requirements: [CONF-01, CONF-02]
actuals:
  tokens: 3712
  tasks: 2
  commits: 2
plan_head_before: 2728c8c76025c9ca9de461e7f25bdd68f4c1d7fd
plan_head_after: 7ab3438f1a6a4aab51b08772b8a5cd670275eb30
---

# Phase 01 Plan 03: Profile Schema Shape Summary

`load_profile` now rejects a non-object root, unknown, duplicate and missing keys, wrong JSON types and empty strings, reporting every problem in one `ProfileError` that the CLI prints one line each with exit 2.

## RED

- `tests/test_config_schema.py`: 32 must-trip tests (`test_rejects_*`) and 4 must-pass controls (`test_accepts_*`), each must-trip asserting `ProfileError.problems ==` an exact tuple.
- `uv run pytest tests/test_config_schema.py -q -k rejects` exited 1 with 32 failed; `-k accepts` exited 0 with 4 passed.
- Failure reasons (from the JUnit report): 16 `DID NOT RAISE ProfileError` (unknown/duplicate keys, wrong types, empty strings accepted or last duplicate kept), 6 `KeyError` (missing required keys) and 10 `TypeError` / `KeyError` from non-object roots and wrong container types; the CLI test failed on `exit 1 == 2`. These are the reasons the plan predicted.
- Classifier: `check tdd-red-evidence` on the pytest JUnit XML record returned `RED_EVIDENCE_OK` (`target_test_failed`, target `test_rejects_unknown_top_level_key`, 32 tests, 32 fail).
- Semantic assessment: every target test executed and failed on the absence of the planned behaviour; no collection, import or fixture fault.

## GREEN

- `src/incedental/config.py`: `_ProfileObject(dict[str, object])` built by `object_pairs_hook` with `duplicate_keys`; `_json_type_name` (bool tested before number); `_check_string`, `_check_string_or_null`, `_check_string_array`, `_object_checker` and the `_VALUE_CHECKS` table; `_key_problems` (duplicates, unknown, missing) and `_schema_problems` (root, then keys, then values). `load_profile` raises `ProfileError(problems)` when any are found, then builds `Profile` exactly as Plan 02 did.
- Gate: `uv run pytest -q` 67 passed; `ruff check`, `ruff format --check` and `mypy --strict src tests` clean.
- Negative control: with `object_pairs_hook` removed, both duplicate-key tests failed on their `problems ==` assertion; restored, they pass.
- CLI check: `python -m incedental --config <file> parse` on `{}` printed six `required key is missing` lines with exit 2, and on `[]` printed `(root): expected a JSON object, got array` with exit 2 (the 01-02 KeyError/TypeError crash is gone).

## REFACTOR

None; GREEN code needed no clean-up.

## Commits

| Task | Phase | Commit | Message |
|------|-------|--------|---------|
| 1 | RED | 35dde35 | test(01-03): add failing profile schema tests |
| 2 | GREEN | 7ab3438 | feat(01-03): enforce profile schema with collect-all reporting |

## TDD Gate Compliance

RED commit `35dde35` precedes GREEN commit `7ab3438`; RED evidence classified `RED_EVIDENCE_OK`.

## Deviations from Plan

- The validator returns the problem tuple and `load_profile` keeps the Plan 02 `Profile` construction (on the `Any` value from `json.loads`), instead of a validator that itself returns `Profile`. Same behaviour; avoids casts or `Any` annotations (ruff ANN401) in a separate builder.
- `test_rejects_profile_reporting_every_problem_at_once` asserts the exact three-line tuple in the deterministic order, which is stricter than the planned "length 3 and contains".

## Self-Check: PASSED
