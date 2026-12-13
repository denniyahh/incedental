---
phase: 05-github-cli-wrapper-plan-executor-unified-cli
plan: "02"
subsystem: execution
tags: [github-cli, approval, recovery, journal, cli]
requires:
  - phase: 05-01
    provides: digest-bound approvals, per-log serialization and atomic status checkpoints
  - phase: 04-issue-template-renderer-fail-closed-pii-guard
    provides: fail-closed logical PII scanning
provides:
  - Pinned GitHub CLI adapter with complete issue listings and scoped comment reads
  - Recoverable issue creation and evidence comments
  - Ordered receipts for known upstream effects and incomplete local checkpoints
affects: [05-03, 06]
tech-stack:
  added: []
  patterns: [stdin-payloads, marker-reconciliation, per-approval-journal]
key-files:
  created: [src/incedental/github.py, tests/test_execute_remote.py]
  modified: [src/incedental/execution_plan.py, src/incedental/executor.py, tests/conftest.py, tests/test_execute.py]
key-decisions:
  - "Accept optional draft_labels for CREATE_NEW as an ordered list covered by the approval digest."
  - "Use safe_url for the verified issue and effect_url for the confirmed issue or comment effect."
  - "Retain a pending intent after an unusable response or launch error until the approved target yields one verified effect."
requirements-completed: [GHUB-02, GHUB-03]
plan_head_before: 1d43389d01590cd93e89c21366c59069b453e690
plan_head_after: cfc95739643ddf65b3900d4af5762246fee21c15
commits: 4
actuals:
  tokens: 19091
  tasks: 2
  commits: 4
duration: "23 min"
completed: 2026-12-11
status: complete
---

# Phase 05 Plan 02 — Recover approved upstream writes

**Approved issue creates and evidence comments can survive a lost GitHub response and reach one atomic status checkpoint without repeating the post.**

## Contracts for Plan 05-03

- `CREATE_NEW` takes a null `upstream_number`, exact `draft_title` and `draft_body`, optional ordered `draft_labels`, and an `upstream_operation_id`. `ADD_EVIDENCE` takes a positive approved issue number, exact `evidence_body` containing nonempty evidence before its marker, and an operation ID. IDs are unique across posts in the approval. Each body contains its exact standalone `<!-- incedental-op:ID -->` line and the approval digest covers the body as supplied.
- `github.prepare_create` and `github.prepare_comment` supply frozen argv and stdin bytes with logical PII scan subjects. The executor scans the variable arguments and logical values, checks strict UTF-8 and rejects NULs in argv before any post. The create adapter serializes labels as one CSV argument for GitHub CLI.
- `github.list_issues` returns deduplicated typed issues from every page and state. `github.read_issue` checks a concrete repository, issue number and issue type. `reconcile_create` and `reconcile_comment` verify a recorded identity or require one exact marker in the intended listing. Comment validation checks both the web URL and the API parent URL. [GitHub CLI API manual](https://cli.github.com/manual/gh_api), [GitHub issue comments API](https://docs.github.com/en/rest/issues/comments).
- The executor uses the existing private journal and lock. Its optional `upstream_effects` map binds an operation ID to the repository, action, approved target number and nullable effect URL. It saves intent before launch and verified identity before the status update or any later post. A fresh write reconciles saved effects before evaluating current statuses. An absent, ambiguous or unreadable match leaves the intent unresolved.
- `LINK_ONLY` verifies an existing open or closed issue with read-only calls. New evidence requires an open issue. Reconciliation retains a verified comment when its issue is later closed.
- Each receipt row carries an ordered outcome. `safe_url` holds the validated issue URL and `effect_url` holds the separately confirmed issue or comment URL. Known issue state appears as `upstream_state`. Fresh create previews use `safe_url: null` and `upstreamed ({upstream_url})`. Transport failures use a fixed reason and field position.

## Task commits

| Task | RED | GREEN |
| --- | --- | --- |
| Recover a lost create response | `321e4df` | `db9e392` |
| Recover scoped evidence and preserve ordered outcomes | `b40ddc3` | `cfc9573` |

## TDD evidence

Each unchanged JUnit report under `.gsd/tdd-evidence/05-02/` returned `RED_EVIDENCE_OK`. Each run also passed the direct fake GitHub process control.

| Target | Semantic RED result | Report SHA-256 |
| --- | --- | --- |
| `test_create_cli_recovers_post_after_lost_reply` | The fresh recovery invocation exited 2 because the baseline rejected the approved create fields. | `4c32bc8e2f0ba19aa7a1ff4eaa3f2f6eaf582411cbe972ebdac8b59e4b0e6a87` |
| `test_evidence_cli_recovers_comment_after_lost_reply` | The fresh recovery invocation exited 2 because the create-only baseline rejected the evidence fields. | `354dc4650b99eada79a47020151ba394635dbc525b42f3a0e3eb35e02504c55f` |
| `test_evidence_batch_preserves_order_after_cas_failure` | The create-only baseline rejected cluster two before execution and produced no ordered receipt. | `24779823a4c502b4d8670ed22c427ee6db7d3332d0c0148ad6a77675b10789cf` |

## Verification

- The committed create tracer passed 21 tests. The locked targeted execute and PII run passed 137 tests.
- The final locked offline pytest suite passed 668 tests with four existing opt-in checks skipped at `cfc9573`. Ruff lint, Ruff format and mypy passed.
- Removing only the uniqueness guard in a scratch copy made create recovery accept two matches. Removing only the API parent guard made recovery accept a comment whose API parent differed from the approved issue. Both tests failed at the expected safety assertion.
- Graphify refreshed the branch graph at `cfc9573` and confirmed the executor call paths. The GSD literal key-link check reported three missing references. Python imports and subprocess-level tests exercised those connections.
- The fake `gh` recorded argv, exact stdin bytes and simulated remote state. Its synthetic fixtures covered lost replies, remote scoping, duplicate and incomplete results, preflight rejection, concurrent approval copies, known partial outcomes and process restart. Actual repositories and credentials are outside this offline verification.

## Deviations from Plan

- The fake `gh` fixture in `tests/conftest.py` gained comment endpoints in Task 2 so issue and comment recovery use the same strict subprocess seam.

## Self-Check: PASSED

All six changed source and test files exist, and all four signed task commits are ancestors of the measured verification head.
