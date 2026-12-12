---
phase: 01-project-scaffold-shared-models-profile-config
plan: 09
subsystem: config
tags: [profile, paths, tdd, gap-closure]
status: complete
requires: [01-05, 01-08]
provides:
  - Field-specific CLI validation for dot-only and dot-prefixed tilde paths
  - Explicit POSIX root home expansion with empty-home rejection
plan_head_before: c295290c82862f797de646ff67c03d46cf532e9e
requirements-completed: [CONF-01, CONF-02, CONF-03]
key-files:
  modified:
    - src/incedental/config.py
    - tests/test_profile_edge_inputs.py
    - tests/test_config_paths.py
---

# Phase 01 plan 09 summary

Closed the profile path regressions tracked in [issue #11](https://github.com/denniyahh/incedental/issues/11) on the current Phase 02 code.

| Case | RED | GREEN |
|---|---|---|
| Dot-only values for both fields and dot-prefixed tilde with empty HOME | `cff4b47` produced pytest exit 1 and five assertion failures. Four cases exited 1 instead of 2. The remaining case reported an expansion error instead of a relative-path error. | `04b9ecb` passed all five cases with the exact diagnostics and empty stdout. |
| Explicit POSIX root HOME | `728f697` produced pytest exit 1. The child loader returned exit 1 with expansion errors for both fields. The four ordinary-home, empty-home and absolute-path controls passed. | `f852827` accepted the root paths and validated the unchanged controls in the full suite. |

Ruff lint and format checks, strict mypy, and all 350 pytest cases passed on Python 3.15.2. GSD's Phase 01 TDD review accepted the test and fix commit order without a deviation.

The configured external review remained pending after automatic approval review rejected sending the private diff and test files to external providers.
