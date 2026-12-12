---
phase: 05-github-cli-wrapper-plan-executor-unified-cli
plan: "03"
subsystem: execution
tags: [github-cli, mirrors, approval, recovery, cli]
requires:
  - phase: 05-02
    provides: Scoped GitHub reads, frozen subprocess payloads and recoverable upstream effects
  - phase: 05-01
    provides: Digest-bound approvals, per-log serialization and atomic status checkpoints
provides:
  - Exhaustive read-only fork mirror discovery with explicit ambiguity and unavailable results
  - Approved fork reuse and creation with durable recovery and exact payload validation
  - Tested Phase 06 approval producer and receipt contract
affects: [06]
tech-stack:
  added: []
  patterns: [scoped-pagination, marker-reconciliation, per-approval-journal]
key-files:
  created: [tests/test_fork_mirrors.py, tests/test_execute_fork.py, tests/fixtures/approved-plan.json]
  modified: [src/incedental/cli.py, src/incedental/execution_plan.py, src/incedental/executor.py, src/incedental/github.py, docs/SPEC.md, tests/test_cli.py]
key-decisions:
  - "Report incomplete mirror inventory with missing set to null and a fixed reason. Report distinct competing canonical issue URLs in issue-number order."
  - "Record fork creates and reuses in the existing approval journal. Reconcile a pending create by marker and its canonical upstream line."
  - "If a verified earlier fork issue is absent from the later inventory, confirm it by direct read before deciding whether an additional create is authorized."
requirements-completed: [GHUB-01, GHUB-02, GHUB-03]
plan_head_before: 02be4355c7781a70c97439251491f8a092247e3c
plan_head_after: 06373d8fa3f2448293f6cf8c888161b60ea076db
commits: 6
actuals:
  tokens: 22135
  tasks: 3
  commits: 6
duration: "20 min"
completed: 2026-12-11
status: complete
---

# Phase 05 Plan 03 — Fork mirrors and approval producer contract

**The CLI resolves exact fork mirrors across all issue pages and safely resumes approved fork creates before checkpointing incident statuses.**

## Contracts for Phase 06

- `check-fork-mirrors --upstream-numbers CSV` uses positive signed 64-bit IDs and preserves first-request order. It returns unique mirrors, confirmed missing IDs, competing candidates or an unavailable result. Omitting the fork emits a skipped report without invoking `gh`.
- A cluster can bind `ENSURE_MIRROR` to the configured fork, selected label group, exact ordered labels, title, body template and a unique operation marker. The executor validates the selected parsed incident dates, approved destinations, payload and transport before posting. The only template substitution is the verified upstream issue URL. Existing fork labels come from a scoped paginated read. [GitHub repository labels API](https://docs.github.com/en/rest/issues/labels#list-labels-for-a-repository)
- Preview distinguishes `create`, `reuse`, `skip` and `pending_upstream_identity`. It identifies a planned earlier create for the same upstream issue. A write repeats mirror discovery before deciding whether to post and prevents duplicates when the issue inventory lags a confirmed create. A confirmed reuse is journaled and its reference rechecked on retry.
- A pending fork create requires one exact marker in the approved repository and the canonical upstream URL line. A generic mirror cannot settle the pending attempt. The existing atomic updater checkpoints the cluster only after its approved upstream and fork steps succeed.
- The specification documents the local approval fields, select-and-seal digest recipe, payload-only Stage 4 scan, structured receipt and retry process. The producer test independently materializes the fixture and runs both public entry points. [Approval producer contract](../../../docs/SPEC.md#version-1-approval-producer-contract) [Synthetic fixture](../../../tests/fixtures/approved-plan.json)

## Task commits

| Task | RED | GREEN |
| --- | --- | --- |
| Discover exact fork mirrors through the CLI | `9715828` | `5c8ec6d` |
| Ensure approved fork mirrors with recovery | `a0c9e83` | `de38afa` |
| Verify and document the Phase 06 producer contract | `707cb81` | `06373d8` |

## TDD evidence

The actual JUnit reports under `.gsd/tdd-evidence/05-03/` each returned `RED_EVIDENCE_OK`. Each report includes a passing harness or upstream-only control.

| Test | Semantic RED result | Report SHA-256 |
| --- | --- | --- |
| `test_mirror_cli_finds_closed_match_on_later_page` | At `02be435`, the public command rejected the required CSV option and exited `1` instead of returning the later-page match. | `79212c41869cc272d90003427598897a5151090c7a92bd311931060fb5c88966` |
| `test_fork_cli_previews_and_creates_once` | At `5c8ec6d`, preview rejected the fork approval fields and exited `2` before it could report the deferred fork decision. | `5ee7370a135ff5cae39f07035d7884b1e33398f4fc31c1491060581bb4b08206` |
| `test_producer_mixed_contract_through_both_entry_points` | At `de38afa`, the test failed its explicit assertion that the producer fixture ships with the contract. | `1c51c62d3900296e4a963920ebb424c120727ecf87f6bc05950b5adf2b1c2363` |

## Verification

- At `06373d8`, the locked offline full suite passed with 709 tests and four existing opt-in tests skipped. The command exited `0` in 86.03 seconds. Ruff lint, Ruff formatting, mypy and `git diff --check` passed at that commit.
- The mirror tracer passed 25 tests. The fork, mirror and upstream execution run passed 84 tests, and the producer run passed three tests. The producer controls retained unselected statuses, rejected unsealed payload drift and blocked the same private log path when added to an outgoing body. Preview accepted the private path in the local envelope.
- Three isolated failing controls detected removal of later pages, replacement of marker reconciliation with generic mirror matching, and removal of the fallback read when a confirmed mirror was absent from inventory. The committed files were unchanged during these controls.
- Graphify confirmed that the CLI and executor share the mirror resolver, and the producer test opened the checked-in fixture at runtime. GSD artifact verification passed 5/5. Its literal key-link check reported 0/3 because the Python imports and constructed fixture path lack literal repository-relative references.
- All GitHub behavior was exercised offline with fake `gh`. Live repository permissions and current fork inventory remain unverified.

## Deviations from Plan

- Task 2 extended Task 1's offline executable in `tests/test_fork_mirrors.py` to simulate scoped fork issue and label reads, create requests and lost replies. This kept both commands on the same fake GitHub transport.

## Self-Check: PASSED

All nine plan files exist. The six signed task commits are ancestors of the verification head. The full-suite exit status and the commit recorded with it match the documented result.
