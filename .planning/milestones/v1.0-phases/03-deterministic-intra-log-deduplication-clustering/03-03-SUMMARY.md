---
phase: 03-deterministic-intra-log-deduplication-clustering
plan: "03"
subsystem: clustering
tags: [python, clustering, pytest]
requires:
  - phase: 03-02
    provides: Deterministic recurrence groups and newest-member selection
provides:
  - Local verification priority based on the newest member and the profile's numeric threshold
affects: [04]
tech-stack:
  added: []
  patterns: [Numeric tuple comparison after grouping]
key-files:
  created: []
  modified: [src/incedental/cluster.py, src/incedental/cli.py, tests/test_cluster.py, tests/test_cli.py]
key-decisions: []
requirements-completed: [CLUST-03]
coverage:
  - id: D1
    description: The CLI emits the priority hint for a known newest version strictly below the configured threshold and preserves membership, IDs, display order and log bytes when the threshold is omitted.
    requirement: CLUST-03
    verification:
      - kind: integration
        ref: tests/test_cli.py#test_cluster_version_threshold_from_profile
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_version_equal_threshold
        status: pass
      - kind: unit
        ref: tests/test_cluster.py#test_cluster_version_compares_newest
        status: pass
      - kind: unit
        ref: tests/test_cluster.py#test_cluster_version_breaks_date_tie_by_source_position
        status: pass
      - kind: unit
        ref: tests/test_cluster.py#test_cluster_version_without_threshold
        status: pass
    human_judgment: false
actuals:
  tokens: 2407
  tasks: 1
  commits: 2
commits: 2
plan_head_before: 5a26f8c33abbdc054f8f7d8ac32296c017be46f8
plan_head_after: ccf1eb2f5780e104d79e9391f48e30679f5213b7
duration: 5min
completed: 2026-12-09
status: complete
---

# Phase 3 Plan 03 summary for numeric version priority

The `cluster` command emits `check-fixed-on-base-first` when the newest member's numeric version is below the profile threshold. An equal, greater or unknown version and an omitted threshold yield `false` and `null` in the age fields.

## Task commits

- `ff88bca` records the CLI regression and parsed-entry controls.
- `ccf1eb2` passes the profile threshold to the cluster renderer and compares numeric triples after grouping.

## Verification

- **RED** ran `UV_NO_CACHE=1 NO_COLOR=1 timeout 55 uv run --locked --no-sync pytest -q -p no:cacheprovider tests/test_cli.py::test_cluster_version_threshold_from_profile --junitxml=.gsd/tdd-evidence/03-03/red.xml --basetemp=.gsd/tdd-evidence/03-03/red-tmp`. Pytest exited 1. The fresh JUnit report contained only the named test, which successfully invoked the CLI and reached `newest 1.9.0 must trigger fixed-on-base priority`. Its actual hint was `None`. GSD returned `RED_EVIDENCE_OK` with `passed: true`. The same report with the equal-version target returned `INVALID_RED` and `no_target_test_failure`.
- **Passing control** ran `test_cluster_version_equal_threshold` before threshold wiring. It exited 0 with `false` and `null` in the age fields for `1.22.0` under a `1.22.0` threshold.
- **GREEN** passed 10 version cases, all 108 cluster and CLI cases, and all 418 project tests. JUnit confirmed each reported count. Ruff lint and format checks and strict mypy passed. The integration fixture verified identical ordered membership and IDs with and without the threshold and byte-identical log contents across both calls.
- **Source-position control** removed the heading-line tie-breaker in an isolated test process. The assertion compared `1.22.0` with the expected `1.9.0` and failed. Both same-date fixtures passed with the tie-breaker enabled.

## Deviations from plan

Verification reused the existing locked environment with `UV_NO_CACHE=1` and `--no-sync`.

## Self-Check: PASSED
