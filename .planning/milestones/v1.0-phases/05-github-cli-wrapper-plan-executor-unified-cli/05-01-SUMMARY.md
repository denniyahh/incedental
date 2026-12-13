---
phase: 05-github-cli-wrapper-plan-executor-unified-cli
plan: "01"
subsystem: execution
tags: [approval, link-only, atomic-write, journal, cli]
requires:
  - phase: 02-lossless-markdown-parser-atomic-status-updater
    provides: exact status comparisons and atomic updates
  - phase: 04-issue-template-renderer-fail-closed-pii-guard
    provides: logical string scanning
provides: [approved-plan-loader, local-executor, per-approval-journal]
affects: [05-02, 05-03]
tech-stack:
  added: []
  patterns: [digest-bound-approval, bounded-flock, durable-checkpoint]
key-files:
  created:
    - src/incedental/execution_plan.py
    - src/incedental/executor.py
    - src/incedental/journal.py
    - tests/test_execute.py
  modified:
    - src/incedental/cli.py
    - src/incedental/parser.py
    - tests/test_cli.py
key-decisions:
  - "Use one stable lock for the resolved log and one journal per approval ID."
  - "Represent progress as a completed prefix with an optional pending checkpoint at the end."
  - "Use a five-second lock deadline and the existing 16 MiB approved-input cap for journal records."
requirements-completed: [GHUB-02, GHUB-03]
plan_head_before: fbddc88a63a4b141729aa5690c0411324878ae99
plan_head_after: a8449f5cc991b27984bcb97b8a377b60a7f07d02
commits: 10
actuals:
  tokens: 13063
  tasks: 2
  commits: 10
duration: "14 min from corrective RED verification through GREEN"
completed: 2026-12-11
status: complete
---

# Phase 05 Plan 01 — Local approved LINK_ONLY execution

**Digest-bound LINK_ONLY approvals preview without filesystem changes and apply one recoverable status checkpoint per cluster through the normal CLI.**

## Executor and journal interfaces

- `load_approved_plan(path, profile)` returns a frozen `ApprovedPlan` with ordered clusters. Version 1 requires an integer schema version, all fields including nullable `fork_repo`, an exact canonical log path, a content digest and disjoint selections. The digest covers the decoded document with only `approval_digest` excluded using sorted compact JSON and ASCII escaping.
- `execute_plan(profile, plan, write=...)` produces a versioned receipt with one row per approved cluster in approval order. A validated execution failure raises `ExecutionError` with its receipt. The CLI prints that receipt and exits 2. Receipts distinguish completed, partially applied, failed and unattempted clusters. LINK_ONLY uses the logical string scanner with an empty outbound set.
- `approval_lock(log_path, timeout=5.0)` acquires the stable owner-only sidecar lock. `read_state(log_path, approval_id)` reads an existing per-approval record without creating files. `commit_state(log_path, approval_id, state)` durably replaces that record while the caller holds the lock. Current records store only the schema version, approval digest and ordered checkpoint states.
- Before any write, the executor preflights every selected anchor and validates the destination. It repeats the checks under the lock, persists each local intent, applies the cluster with `apply_status_updates(..., require_canonical=True)`, then saves completion. Recovery verifies exact statuses before resuming and keeps the log inode when the pending replacement is already visible.

## Task commits

| Task | Commits |
| --- | --- |
| LINK_ONLY CLI tracer | `cd3afb9`, `1284d09`, `1e1064c`, `13f9d15` |
| Checkpoint recovery baseline | `35bd649`, `0b13cb4` |
| Corrective tests and production changes across both tasks | `6e1c2be` RED, `7d58ec9` GREEN |
| Approval ID binding for empty selections | `1231d32` RED, `a8449f5` GREEN |

## TDD evidence

The corrective test-only commit followed a baseline run against `0b13cb4` with pytest exit 1, 23 failed and 11 passed. The untouched JUnit XML is at `.gsd/tdd-evidence/05-01/corrective-red.xml` with SHA-256 `e12963a1e74be670260ac0ca9c7c03bacf108a63905c72cb00c4d50f564ac411`.

| Target | Machine result | Observed assertion or timeout |
| --- | --- | --- |
| `test_execute_reports_one_row_per_cluster_in_approval_order` | `RED_EVIDENCE_OK` | Two approved clusters produced three rows because one selected two anchors. |
| `test_same_approval_retry_after_status_replace` | `RED_EVIDENCE_OK` | Exact final bytes and a changed inode preceded an unhandled completion-write exception. |
| `test_execute_rechecks_target_during_checkpoint` | `RED_EVIDENCE_OK` | The CLI succeeded after the bound path became a symlink inside the updater read. |
| `test_execute_hard_links_are_refused_before_sidecars` | `RED_EVIDENCE_OK` | The CLI reported a generic destination mismatch where the test required the `hard_links` reason. |
| `test_execute_preview_during_lock_and_bounded_second_writer` | `RED_EVIDENCE_OK` | The second CLI process exceeded the seven-second test deadline while the first writer held the lock. |

The initial GREEN execution-module run passed 34 tests. The lock-removal control bypassed only the second process's lock acquisition and reproduced an exit 0 during the first writer's held checkpoint. The normal control returned a busy failure, preserved preview and retry inode checks, and completed with one replacement.

The empty-selection digest control against `7d58ec9` initially exited 0 for a previously recorded approval ID with changed content. Its JUnit report at `.gsd/tdd-evidence/05-01/empty-red.xml` returned `RED_EVIDENCE_OK` with SHA-256 `002a24fed1bda78b560052763a9a3f5d19177b6685a1b56e8e72a3ef630be608`. The final executor checks an existing record without acquiring a lock or creating state for a fresh empty approval.

## Verification

- Targeted execute and CLI suite passed 43 tests.
- Targeted execution, status-update, atomic-write and write-guard suite passed 68 tests.
- The full locked offline pytest suite passed 623 tests on the final implementation tree. Four optional advisory-service and scanner controls were skipped. The signed commit hook ran its staged Gitleaks scan successfully.
- Ruff lint and formatting checks and mypy passed. Direct `python -m incedental` checks confirmed that help works without a profile, a missing plan argument exits 1, and profile validation precedes plan access.
- Graphify refreshed the current branch's code graph.

## Deviations from Plan

- **Rule 3.** The original tracer commit `1e1064c` depended on an unstaged journal module. Commit `13f9d15` added that dependency.
- **Rule 1.** The original recovery test raised after saving completion. The corrective RED injects failure before persisting completion and proves the retry can finish from the saved intent without another replacement. The GREEN commit also corrects preflight ordering, receipt granularity and checkpoint serialization.
- **Rule 2.** The in-updater retarget control required an opt-in canonical-path check in `parser.py`, beyond the original file list. The existing `apply-status` symlink and write-guard cases passed.

## Self-Check: PASSED

- All seven plan source and test files exist in the verified tree, and all ten task commits are ancestors of the measured GREEN head.
