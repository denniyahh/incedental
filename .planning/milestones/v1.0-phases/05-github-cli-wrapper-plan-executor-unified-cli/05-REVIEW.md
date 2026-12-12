---
phase: 05-github-cli-wrapper-plan-executor-unified-cli
reviewed: 2026-12-11T11:11:30Z
reviewed_commit: 06373d8fa3f2448293f6cf8c888161b60ea076db
diff_base: fbddc88a63a4b141729aa5690c0411324878ae99
depth: deep
files_reviewed: 14
files_reviewed_list:
  - docs/SPEC.md
  - src/incedental/cli.py
  - src/incedental/execution_plan.py
  - src/incedental/executor.py
  - src/incedental/github.py
  - src/incedental/journal.py
  - src/incedental/parser.py
  - tests/conftest.py
  - tests/fixtures/approved-plan.json
  - tests/test_cli.py
  - tests/test_execute.py
  - tests/test_execute_fork.py
  - tests/test_execute_remote.py
  - tests/test_fork_mirrors.py
findings:
  critical: 7
  warning: 1
  info: 0
  total: 8
  necessity: 0
status: issues_found
---

# Phase 05 Code Review Report

**Reviewed commit** `06373d8fa3f2448293f6cf8c888161b60ea076db`

**Depth** Deep

**Files reviewed** 14

**Status** Issues found

## Summary

Phase 05 can rewrite an unapproved log field, reuse a mirror whose declared upstream differs from the requested issue, and lose a verified recovery identity. Two predictable transport or checkpoint failures can escape full-batch preflight. The review traced the CLI through approval decoding, PII scanning, GitHub transport, mirror resolution, journal transitions and parser writes.

The phase recorded 709 passing offline tests with four opt-in skips at the reviewed commit. This review ran targeted offline checks using synthetic logs and the existing fake `gh`. The GitHub service and repository permissions remain unverified.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: A profile status-field change redirects an approved write

**Severity:** BLOCKER

**File:** `src/incedental/execution_plan.py:201-215`

**Issue:** Approval binds the profile name, repositories and log path. The status label stays outside the digest even though the current `profile.fields` mapping determines which line `parse_log` identifies as the status (`src/incedental/parser.py:329-349`) and the executor later rewrites (`src/incedental/executor.py:619-627`). With both `Status` and `State` set to `open` in a synthetic entry, preview succeeded under `Status`. Changing only `fields.status` to `State` let the same approval post and return exit `0` after rewriting `State`. The original `Status` stayed open. The unchanged-profile control rewrote the approved line.

**Fix:** Bind the exact status label or an equivalent stable field identity in the sealed approval. Validate it against the loaded profile before preview and writes. Update the producer contract and add a mapping-drift control that asserts zero posts and no change to either line.

### CR-02: The configured spelling of a private log path can escape the outbound guard

**Severity:** BLOCKER

**File:** `src/incedental/executor.py:301-309`

**Issue:** The approval loader supports a profile path that resolves through a symlink (`src/incedental/execution_plan.py:207-215`). All calls to `_scan_outbound` supply `plan.log_path`, so the explicit private-path check covers only the canonical spelling. The configured spelling is also the log's identity. Outside the scanner's built-in private directory patterns, it can pass in an outbound title, label or body. This follows from the source paths and the scanner's built-in roots (`src/incedental/pii.py:15-50`).

**Fix:** Apply the explicit guard to both the expanded profile path and its approved canonical target. Exercise both spellings in the ordinary execute path using a neutral synthetic symlink and verify that the approval envelope can still carry its local path.

### CR-03: Related references can make a mirror match the wrong upstream issue

**Severity:** BLOCKER

**File:** `src/incedental/github.py:274-285`

**Issue:** The producer requires a standalone `Upstream:` line and fork recovery verifies it as the mirror target (`src/incedental/executor.py:392-399`). Discovery and reuse instead count every qualified mention in the title and body. The offline mirror CLI reported one fork issue as the mirror for both #12 and #24 when its declared target was #12 and the body also mentioned #24. Removing only the related reference restored #24 to `missing`. Since both execution paths use that resolver (`src/incedental/executor.py:597`, `src/incedental/executor.py:652`), `ENSURE_MIRROR` can reuse the wrong fork issue and mark a cluster complete.

**Fix:** Use a valid canonical `Upstream:` declaration as the mirror's authoritative target across discovery and reuse. Fail closed on conflicting declarations. Apply the existing legacy reference rules to issues without a canonical declaration.

### CR-04: Unlaunchable arguments pass preview and leave unrecoverable post intents

**Severity:** BLOCKER

**File:** `src/incedental/github.py:104-136`

**Issue:** Argument preparation checks UTF-8 and NUL but accepts titles and individual serialized arguments larger than the OS permits. A second synthetic title exceeding Linux's per-argument byte limit passed preview. The write posted the first cluster, saved the second intent and failed the second launch with `gh_launch_failed`. The identical retry returned `operation_not_found` because no second child process could start. Shortening only the title let both fake posts finish. The late intent is saved at `src/incedental/executor.py:718-730`, and `_run` reports every launch `OSError` under a single reason (`src/incedental/github.py:167-180`).

**Fix:** Enforce documented byte limits for every variable argv element and the combined command under the supported runtime before the first post. Preserve the existing no-repeat behavior after a possibly successful request. Add a late oversized title or serialized-label control that blocks the entire batch at preflight.

### CR-05: A successful checkpoint can push the log beyond its own read limit

**Severity:** BLOCKER

**File:** `src/incedental/executor.py:513-520`

**Issue:** The executor preflights status edits but discards the prospective lines. The updater caps its input and replaces it with unchecked output (`src/incedental/parser.py:862-875`). A two-cluster offline check with a reduced cap at the starting log length accepted preview, sent both fake upstream posts and failed the second checkpoint with `log_unreadable`. The first checkpoint had made the log too large for the executor to reopen. The production cap is 64 MiB. Raising only the test cap let both checkpoints complete.

**Fix:** Validate the projected byte size after each cluster in approval order before starting mutations. Use a conservative bound for a new issue number and recheck actual output size before replacement. Keep the input and output limits consistent so a supported log remains readable after a successful checkpoint.

### CR-06: Recovery can confirm a remote effect without durably recording it

**Severity:** BLOCKER

**File:** `src/incedental/executor.py:840-846`

**Issue:** `_reconcile_remote` recovers unique marked issues and comments into memory (`src/incedental/executor.py:444-464`). The executor saves the recovered URL only once `_execute_checkpoints` runs (`src/incedental/executor.py:737-738`). If preflight, target verification or fork lookup fails first, a verified effect is lost from the journal. After a simulated lost create response and a local status conflict, the retry receipt contained the confirmed `effect_url` while the durable journal still recorded `url: null`. Removing the conflict allowed completion with one total post. A later retry may lose previously established proof if the paginated inventory is incomplete or has become ambiguous.

**Fix:** Persist each newly verified remote identity under the lock as soon as reconciliation establishes it. Keep preview read-only and preserve confirmed entries if later reconciliation or preflight fails. Add a lost-reply retry case where a separate validation failure leaves the known URL durable.

### CR-07: A retry can fail verification while its receipt says every cluster completed

**Severity:** BLOCKER

**File:** `src/incedental/executor.py:852-859`

**Issue:** Reconciliation marks journaled checkpoints `completed` before current log verification (`src/incedental/executor.py:463-464`). If an already-completed row fails its local CAS, the final error handler preserves its completed row and omits its reason. In an offline run, changing the only completed status made the identical retry exit `2` with `preflight/cas_mismatch`, `completed: 1`, `failed: 0` and no row-level error. Restoring the status allowed a zero-post retry. Receipt consumers can see the batch error but cannot reliably identify the cluster requiring attention.

**Fix:** Mark a row completed only after its current checkpoint is verified. Where the original remote result was confirmed, keep its URL on the error row and report the verification failure with the cluster ID and reason. Keep counts consistent with those row outcomes.

## Warnings

### WR-01: An unlocked preflight can reject a concurrently completed copy of the same approval

**Severity:** WARNING

**File:** `src/incedental/executor.py:819-843`

**Issue:** With an empty initial progress snapshot, write mode performs CAS preflight before acquiring the per-log lock. Another process can checkpoint the identical approval after that read, leaving the second process to compare its stale progress against the updated log. An offline scheduling control let the other CLI finish immediately after the first progress read. The waiting CLI then returned `cas_mismatch`. A fresh invocation succeeded against the same journal, and there was one total post.

**Fix:** If preliminary CAS fails, check whether the journal or log snapshot advanced during preflight. When either changed, refresh progress and revalidate under the per-log lock before deciding. Preserve preflight rejection without sidecars for an unchanged invalid snapshot. Extend the concurrency test to cover an approval that finishes between the first journal read and CAS preflight.
