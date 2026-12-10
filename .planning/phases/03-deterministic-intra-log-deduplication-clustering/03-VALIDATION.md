---
phase: "03"
slug: "deterministic-intra-log-deduplication-clustering"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-09"
---

# Phase 03 Validation Strategy

| Property | Value |
| --- | --- |
| Framework | pytest via the locked uv environment |
| Configuration | `pyproject.toml` |
| Targeted run | The task-specific commands below |
| Full run | `uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src tests` |

Run the matching targeted cases after each task and the full suite after each wave. Before phase verification, also run Ruff lint and format checks and strict mypy. Record observed runtime during execution.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 03-01-01 | 01 | 1 | CLUST-01 | T-03-01, T-03-02, T-03-03, T-03-04, T-03-05 | Reconcile upstream/status partitions, exercise empty and invalid logs, and use local-only sentinels that trip on deliberate calls | CLI and integration | `uv run --locked pytest tests/test_cli.py -q -k test_cluster_` | Existing file, new cases in task RED | Passed (15 cases) |
| 03-02-01 | 02 | 2 | CLUST-02 | T-03-06, T-03-07 | Match normalized recurrences, separate unrelated and alias-only incidents, verify the cutoff and bridge removal, and preserve stable IDs | Unit and CLI | `uv run --locked pytest -q tests/test_cluster.py tests/test_cli.py -k 'test_clustering_ or test_cluster_output_repeats_across_hash_seeds'` | New test file and CLI cases in task RED | Passed (67 cases) |
| 03-03-01 | 03 | 3 | CLUST-03 | T-03-08 | Compute hint from newest date and position using strict numeric precedence, with absent/unknown inputs untagged | Unit and CLI | `uv run --locked pytest -q tests/test_cluster.py tests/test_cli.py -k 'test_cluster_version_'` | Files available after 03-02-01, new cases in task RED | Passed (10 cases) |

## Wave 0 Requirements

The existing pytest harness and `tests/conftest.py` fixtures are the scaffold. In each task's RED step, add the new synthetic cases and capture the target assertion failure and the corresponding passing control before making the production change. For the CLI tracer, run `uv run pytest tests/test_cli.py -q -k "prints_entry_json or parse_missing_log or parse_directory_log or non_utf8_log"` as the inherited parser control. Missing imports, zero tests, timeouts and fixture errors do not establish RED.

## RED evidence procedure

Each wave has a separate plan ID and one behavior-adding task. This lets its own `test(03-NN)` commit and approved RED evidence precede a same-plan `feat(03-NN)` or `fix(03-NN)` commit. Follow the installed `references/execute-mvp-tdd.md` and `references/tdd.md`.

| Plan | Singular pytest report command from the worktree root | Intended assertion message |
| --- | --- | --- |
| 03-01 | `uv run --locked pytest -q tests/test_cli.py::test_cluster_emits_singleton_json_from_module --junitxml=.gsd/tdd-evidence/03-01/red.xml` | `cluster module entry point must exit 0` |
| 03-02 | `uv run --locked pytest -q tests/test_cluster.py::test_clustering_joins_worktree_recurrence --junitxml=.gsd/tdd-evidence/03-02/red.xml` | `worktree recurrence must yield one two-member cluster` |
| 03-03 | `uv run --locked pytest -q tests/test_cli.py::test_cluster_version_threshold_from_profile --junitxml=.gsd/tdd-evidence/03-03/red.xml` | `newest 1.9.0 must trigger fixed-on-base priority` |

1. Use the new tests from the current slice only. From its worktree root, create `.gsd/tdd-evidence/<plan-id>/` and put `*` in `.gsd/tdd-evidence/.gitignore` if the file is absent. Confirm `git check-ignore -q` for `red.xml`, `red-console.txt` and `record.json` in that plan directory. Before running, verify the output paths are unused or clear only known files from your own previous attempt.
2. Record the start time. Run the table command with the prepared locked environment, capturing stdout/stderr in `red-console.txt` and preserving the real exit code. If the sandbox makes the uv cache read-only, use `UV_NO_CACHE=1` and add `--no-sync` after `uv run` once the environment is available. Confirm pytest exited 1 and the fresh `red.xml` contains exactly one executed target testcase with a failure carrying the planned message. Its modification time must be newer than the run start.
3. Write `record.json` in the same ignored directory with `command`, `exitCode`, `output` set to the complete unchanged JUnit XML text, `targetTest` set to the exact XML testcase name, `targetFile`, `expected`, `actual`, `reportPath`, `runStartedAt` and `reportModifiedAt`. Run `gsd_run check tdd-red-evidence .gsd/tdd-evidence/<plan-id>/record.json --raw` from the same root, using the installed launcher. Require exit 0, verdict `RED_EVIDENCE_OK`, and `passed: true`. The local wrong-target control returned exit 0 with `INVALID_RED`. Confirm the exact planned assertion and record `semanticAssessment` in the record and summary. Console output is supporting evidence, and the classifier receives JUnit XML.
4. Run the plan's passing control, record its exit, and commit the failing test under the current plan scope before implementation. Keep the ignored record through the executor gate. After acceptance checks, record the command, target, assertion, observed actual result, classifier verdict, and passing control in the summary. Remove the evidence files and temporary paths you created after the gate and summary have consumed them. Preserve any preexisting paths and verify the paths removed are gone.

## Manual-Only Verifications

The three phase requirements have planned automated verification on synthetic inputs.

## Validation Sign-Off

The three task selectors exited 0 at `1be2be7`, with 15 CLI partition/input cases, 67 grouping/determinism cases, and 10 version-priority cases. The locked project environment also passed 445 tests, Ruff lint and formatting, and strict mypy. Each plan summary records its intended RED assertion, accepted classifier result, passing control, and signed RED and GREEN commits. The tests use synthetic logs.

The adjacent-label quote fix adds regression coverage for headings and summaries, including path-only separation and genuine recurrence. The focused re-review independently exercised both cases through the CLI.

## Source Coverage Audit

| Source | ID | Coverage | Task |
| --- | --- | --- | --- |
| GOAL | Roadmap Phase 3 | Deterministic local partition and recurrence groups with verification hints | 03-01 through 03-03 |
| REQ | CLUST-01 | Repository-scoped linked entries, truly open unlinked entries and other counts | 03-01-01 |
| REQ | CLUST-02 | Normalized keys, lexical Union-Find, stable IDs and hot-file control | 03-02-01 |
| REQ | CLUST-03 | Newest-member numeric comparison and explicit priority hint | 03-03-01 |
| RESEARCH | CLI, output and security | Reused bounded parser, schema version 1, synthetic controls, inert paths, local-only output and unchanged log | 03-01-01 |
| RESEARCH | Grouping and display | Conservative path aliases, precomputed token sets with third-checkout aliases removed, inclusive half-score, two shared tokens, transitive links and deterministic evidence | 03-02-01 |
| RESEARCH | Version | Most recent date, later line on ties, profile threshold and parser-normalized tuple comparison | 03-03-01 |
| CONTEXT | D-35 | Linked status precedence, matched URL and shorthand, non-open count | 03-01-01 |
| CONTEXT | D-36 | Missing and blank keys yield singleton groups | 03-02-01 |
| CONTEXT | D-37 | Key normalization and path-distinction controls | 03-02-01 |
| CONTEXT | D-38 | Heading and summary lexical rule with recurrence, hot-file, third-checkout and bridge tests | 03-02-01 |
| CONTEXT | D-39 | Versioned JSON, zero result, current CLI syntax and local review material | 03-01 through 03-03 |
| CONTEXT | D-40 | Digest of sorted anchors and deterministic evidence and ordering | 03-01-01 and 03-02-01 |
| CONTEXT | D-41 | Date/position selection, strict numeric threshold and untagged unknowns | 03-03-01 |

## Validation Audit 2026-12-10

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

## Validation Audit 2026-12-10

| Metric | Count |
|---|---|
| Gaps found | 1 |
| Resolved | 0 |
| Escalated | 1 |

## Validation Audit 2026-12-10

| Metric | Count |
|---|---|
| Gaps found | 1 |
| Resolved | 1 |
| Escalated | 0 |
