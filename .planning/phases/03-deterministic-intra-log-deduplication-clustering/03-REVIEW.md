---
phase: 03-deterministic-intra-log-deduplication-clustering
reviewed: 2026-12-09T23:43:36Z
depth: deep
files_reviewed: 4
files_reviewed_list:
  - src/incedental/cli.py
  - src/incedental/cluster.py
  - tests/test_cli.py
  - tests/test_cluster.py
findings:
  critical: 3
  warning: 1
  info: 0
  total: 4
  necessity: 0
status: issues_found
---

# Phase 03 Code Review

## Narrative Findings (AI reviewer)

### Summary

Reviewed `25ad6b2` against `0ef6a23` and traced the CLI through profile loading, bounded log reads, parsing, partitioning, scoring, and version priority. All 108 cases in the two scoped test files passed. Paired parsed-log probes reproduced false merges and false splits that change the membership used for downstream verification.

### Critical Issues

### CR-01: Worktree suffix removal truncates artifact names containing “in”

**Severity:** BLOCKER

**File:** `src/incedental/cluster.py:15`

**Issue:** When applied at line 44, the suffix pattern starts at the first matching ` in ` and lets its path prefix consume the rest of the artifact. With identical recurrence text, `src/check in tests/runner.py in /sample/.worktrees/review` grouped with the distinct artifact `src/check` and split from its actual alias `src/check in tests/runner.py`. Removing the internal ` in ` made the suffix and bare forms group, as expected under D-37.

**Fix:** Identify the separator using the trailing checkout path and validate the suffix as a complete path before removing it. Cover the equivalent aliases and the distinct truncated path in separate tests.

### CR-02: Artifact mention masking changes recurrence evidence at quote boundaries

**Severity:** BLOCKER

**File:** `src/incedental/cluster.py:60`

**Issue:** The quoted branch passes an entire quoted sentence into path normalization. The permissive worktree prefix then discards prose preceding the path. Two summaries consisting of `"cursor rollback drops checkpoint at /sample/.worktrees/release-review/src/runner.py"` yielded separate singletons. Quoting only the path produced a two-member cluster. If the quotes instead enclose the path followed by distinct words such as `blocked` and `delayed`, the path remains in both token sets and joins the incidents through shared checkout tokens. Moving the closing quote immediately after the path kept them separate. A backtick path immediately after `artifact:` also remained in the score because the bare span consumed the opening backtick. Adding a space after the label kept that pair separate.

**Fix:** Mask only the span that resolves to the artifact path. Recognize inline code spans next to punctuation, constrain path-prefix recognition, and scan the contents of a quote for path mentions when the full contents are prose. Add controls that preserve genuine recurrence words and exclude evidence consisting only of the checkout alias.

### CR-03: Markdown code spans break equivalent Artifact fields

**Severity:** BLOCKER

**File:** `src/incedental/cluster.py:40`

**Issue:** The parser preserves the backticks around a Markdown Artifact value. The checkout-prefix substitution consumes the opening backtick on an absolute worktree path and keeps the closing backtick. For the equivalent relative path it keeps both, so the paths land in different buckets despite identical recurrence text. The same parsed-log pair grouped when the field values omitted the backticks.

**Fix:** Unwrap a complete, paired Markdown code span around an Artifact field before applying path normalization. Test both mixed formatting and matching formatting while keeping distinct paths separate.

### Warnings

### WR-01: The configured-input test misses reads through builtins.open

**Severity:** WARNING

**File:** `tests/test_cli.py:477`

**Issue:** The test patches `os.open` and `io.open` only. An injected read of the fixture's unconfigured artifact through `builtins.open` let the test pass. The same read through `Path.open` failed with `io.open blocked unconfigured path`.

**Fix:** Install the same path and mode guard for `builtins.open` inside the scoped monkeypatch. Assert that an unconfigured read through it raises the expected diagnostic.
