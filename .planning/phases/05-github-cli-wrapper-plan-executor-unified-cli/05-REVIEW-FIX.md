---
phase: 05-github-cli-wrapper-plan-executor-unified-cli
fixed_at: 2026-12-11T11:38:13Z
review_path: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-REVIEW.md
iteration: 2
findings_in_scope: 8
fixed: 8
skipped: 0
status: all_fixed
---

# Phase 05 Code Review Fix Report

All eight findings were repaired on the isolated Phase 05 branch. The initial signed fix tip was `f785a7fa26fd49da55a60f156bb3891dd8a9a009`. The source review examined `06373d8fa3f2448293f6cf8c888161b60ea076db` and was recorded at the repair branch base `f28547717ead5984c03553f98da2ebc9f6e66086`. The signed commits reference issue #28.

## Fixed Issues

### CR-01: A profile status-field change redirects an approved write

**Files modified:** `src/incedental/execution_plan.py`, `docs/SPEC.md`, `tests/fixtures/approved-plan.json`

**Commit:** `721fdb1`

**Status:** fixed

The digest now seals an explicit decoded `status_label`. Both CLI modes require the explicit label and reject mismatches before a post or rewrite. Operators must review and reseal unbound local envelopes with a fresh approval ID. The producer fixture and specification use an explicit `status_label`.

### CR-02: The configured spelling of a private log path can escape the outbound guard

**Files modified:** `src/incedental/executor.py`, `docs/SPEC.md`

**Commit:** `c144a2d`

**Status:** fixed

The outbound scan rejects the expanded profile path and its approved canonical target. On the reviewed code, the neutral configured symlink spelling alone allowed preview, write and one fake post. The canonical-path rejection and the clean payload both passed their controls.

### CR-03: Related references can make a mirror match the wrong upstream issue

**Files modified:** `src/incedental/github.py`, `src/incedental/cli.py`, `src/incedental/executor.py`, `src/incedental/execution_plan.py`, `tests/test_execute_fork.py`, `tests/test_fork_mirrors.py`, `docs/SPEC.md`

**Commits:** `00e6e16`, `f785a7f`

**Status:** fixed

Discovery and reuse prioritize a valid standalone `Upstream:` declaration. Malformed or conflicting declarations make the lookup indeterminate. Mirrors without a declaration retain legacy matching. Approval loading rejects an extra malformed declaration before effects and agrees with the recovery verifier on the sole canonical header.

### CR-04: Unlaunchable arguments pass preview and leave unrecoverable post intents

**Files modified:** `src/incedental/github.py`, `docs/SPEC.md`

**Commit:** `bd045e3`

**Status:** fixed

The runner checks UTF-8 argument bytes, serialized labels, environment strings, the executable name and pointer overhead against the runtime limits before any post. Both a late oversized UTF-8 element and a late combined environment overflow blocked the batch. The reduced-stack control accepted the same command after removing the environment padding. [Linux execve limits](https://man7.org/linux/man-pages/man2/execve.2.html)

### CR-05: A successful checkpoint can push the log beyond its own read limit

**Files modified:** `src/incedental/executor.py`, `src/incedental/parser.py`, `tests/test_execute_remote.py`, `docs/SPEC.md`

**Commit:** `b785efc`

**Status:** fixed

Preflight checks each cumulative checkpoint size in approval order and uses the longest supported issue number for an unassigned URL. The atomic writer rejects an oversized result with the same cap. The tests cover cumulative growth, a temporary oversize before a later smaller rewrite, and an exactly fitting direct replacement.

### CR-06: Recovery can confirm a remote effect without durably recording it

**Files modified:** `src/incedental/executor.py`, `tests/test_execute_remote.py`, `tests/test_execute_fork.py`, `docs/SPEC.md`

**Commit:** `9df2ba7`

**Status:** fixed

A write retry durably saves a newly verified upstream or fork URL under the lock. Preview leaves the journal unchanged. Both retry controls show that a later CAS conflict preserves the identity and that the next retry can resume through direct verification when paginated discovery fails.

### CR-07: A retry can fail verification while its receipt says every cluster completed

**Files modified:** `src/incedental/executor.py`, `docs/SPEC.md`

**Commit:** `1f1a48b`

**Status:** fixed

A journaled row becomes completed after local checkpoint verification. A conflict receives a row-level reason and retains the confirmed remote URL. The regression changes the completed status, observes the partial row and corrected counts, then restores the status and retries with zero repeated posts.

### WR-01: An unlocked preflight can reject a concurrently completed copy of the same approval

**Files modified:** `src/incedental/executor.py`, `tests/test_execute_remote.py`, `docs/SPEC.md`

**Commit:** `3ecf5ca`

**Status:** fixed

After a preliminary local failure, the writer compares journal progress and log metadata with the initial snapshot. An advance sends the invocation through one bounded lock and fresh validation. An unchanged invalid snapshot returns with no sidecars. Controls cover another process completing the identical approval and an independent log-only advance.

## Verification

The gates ran in the isolated worktree using the existing locked virtual environment and the isolated checkout’s Python source. The [evidence directory](../../../.gsd/tdd-evidence/05-05-review/) holds captured logs, JUnit results, exit codes and commit IDs.

- The baseline on `f285477` reproduced 16 expected failures with eight passing controls. The CR-02 three-case run isolated the configured spelling before the broad baseline. The signed regression-only commits are `0e8f2cf` and `d11fcf4`.
- Additional pre-fix controls reproduced combined environment overflow, a log-only advance and two malformed mirror declaration cases.
- The final targeted run passed 35 tests with exit 0.
- The full locked offline suite passed 741 tests with four opt-in skips and exit 0. The skips cover the live advisory-service and standalone scanner tests.
- Ruff lint, Ruff formatting, mypy, AST parsing, `git diff --check`, and the offline lock check passed on the final fix tip.
- Graphify refreshed the isolated branch’s code graph and resolved the changed snapshot, transport-budget and mirror functions.

Live GitHub service behavior and repository permissions remain unverified.


## Integrated re-review repairs

Independent re-review of `f785a7f` found four remaining cases. The signed RED commit `441d230` reproduced eight failures with ten passing controls. The integrated repair tip is `cc9c9aa928ca78155392bd118948c6c1f32e45a9`.

| Finding | Follow-up | Verified behavior |
| --- | --- | --- |
| CR-01 | `b88bda4` | Preview and write require a sealed status label. Explicit default and custom labels succeed only when they match the loaded profile. |
| CR-03 | `39e581e` | Literal headers inside recognized Markdown fences are inert for matching and approval. A malformed declaration in prose still blocks reuse or create. |
| CR-07 | `d167c43` | A later unresolved effect preserves an earlier independently verified checkpoint in the receipt. A stale earlier checkpoint reports the conflict. |
| WR-01 | `cc9c9aa` | An approval completed by another process before the provisional target read is revalidated under lock. An unchanged closed target still rejects without sidecars. |

The final committed tree passed 752 tests, with four opt-in skips. All 46 targeted controls, Ruff, mypy, lockfile validation and the Graphify code refresh passed. [Final test and exit evidence](../../../.gsd/tdd-evidence/05-05-review/rereview-evidence.md)
