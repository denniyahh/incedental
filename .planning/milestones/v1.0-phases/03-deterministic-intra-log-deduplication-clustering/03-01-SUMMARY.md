---
phase: 03-deterministic-intra-log-deduplication-clustering
plan: "01"
subsystem: cli
tags: [python, markdown, clustering, pytest]
requires:
  - phase: 02-lossless-markdown-parser-atomic-status-updater
    provides: Bounded log reads and parsed incidents with stable anchors and scoped upstream references
provides:
  - Schema-versioned local cluster CLI output and deterministic singleton IDs
affects: [03-02, 03-03]
tech-stack:
  added: []
  patterns: [Bounded parser reuse, sorted membership fingerprint]
key-files:
  created: [src/incedental/cluster.py]
  modified: [src/incedental/cli.py, tests/test_cli.py]
key-decisions: []
patterns-established:
  - Share bounded read, validation, and JSON emission between parse and cluster
  - Build cluster objects from ordered membership so later plans reuse the same renderer
requirements-completed: [CLUST-01]
coverage:
  - id: D1
    description: Both CLI entry points emit versioned cluster output and partition by scoped reference before status.
    requirement: CLUST-01
    verification:
      - kind: integration
        ref: tests/test_cli.py#test_cluster_emits_singleton_json_from_module
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_emits_singleton_json_from_console
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_partitions_entries_by_parsed_reference_then_status
        status: pass
    human_judgment: false
  - id: D2
    description: The command keeps parsed paths inert, preserves the log, and shares parse diagnostics at input boundaries.
    requirement: CLUST-01
    verification:
      - kind: integration
        ref: tests/test_cli.py#test_cluster_opens_only_configured_inputs_and_starts_no_external_work
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_reads_locally_and_preserves_log
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_log_errors_match_parse
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_accepts_log_at_cap
        status: pass
      - kind: integration
        ref: tests/test_cli.py#test_cluster_emits_zero_result_for_empty_log
        status: pass
    human_judgment: false
actuals:
  tokens: 4139
  tasks: 1
  commits: 2
commits: 2
plan_head_before: 0ef6a23c876058e1fe42ba8aad34dc66d0748e3e
plan_head_after: 9c84e2bd58d73f4a415b9be702cfcafb7d16c098
duration: 6min
completed: 2026-12-09
status: complete
---

# Phase 3 Plan 01 summary for the local cluster CLI

`incedental --config <profile> cluster` emits one schema-version 1 JSON object with repository-scoped linked incidents, open singleton candidates, and a count of other entries.

## Task commits

- `93bfab0` adds the failing CLI tracer and synthetic contract tests.
- `9c84e2b` wires cluster output into the bounded parse route and completes the local I/O controls.

## Verification

- **RED** ran `UV_NO_CACHE=1 uv run --locked --no-sync pytest -q tests/test_cli.py::test_cluster_emits_singleton_json_from_module --junitxml=.gsd/tdd-evidence/03-01/red.xml --basetemp=.gsd/tdd-evidence/03-01/red-tmp`. Pytest exited 1. The fresh JUnit report contained one testcase and the assertion `cluster module entry point must exit 0`. GSD returned `RED_EVIDENCE_OK` with `passed: true`. A record naming a different target returned `INVALID_RED` with `no_target_test_failure`.
- **Semantic assessment.** The module testcase reached the intended exit-code assertion. The registered cluster stub exited 1 and printed `incedental: cluster: not implemented yet`.
- **Passing control.** All five inherited parse cases passed before implementation with exit 0.
- **GREEN.** All 11 cluster cases passed. After the signed implementation commit, all 16 selected cluster and parse cases passed with exit 0.
- **Wave gate.** The verified source tree passed all 367 pytest cases in 14.32 seconds, Ruff lint and format checks, and strict mypy. The staged checks and signed commits also passed the active gitleaks hook.
- **Local boundaries.** The synthetic run read only the configured profile and log under the scoped guards. Deliberate reads of an artifact path, attempted writes, a process launch, and socket creation each produced their intended guard message. The log metadata and byte checks passed, and the scratch append changed the bytes as expected.

## Deviations from plan

The test guard needed to accept the arguments `os.fdopen` forwards in Python 3.15. The GREEN commit forwards those arguments and raises explicit guard messages so pytest assertion rewriting cannot change the control text. The tests ran from the existing locked environment with `--no-sync` and `UV_NO_CACHE=1`.

## Next plans

Plan 03-02 adds recurrence grouping. Plan 03-03 supplies the profile version threshold for priority hints.

## Self-Check: PASSED
