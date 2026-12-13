---
phase: 03-deterministic-intra-log-deduplication-clustering
verified: 2026-12-11T22:17:50Z
status: passed
score: 12/12 must-haves verified
covered_files:
  - ".planning/milestones/v1.0-phases/03-deterministic-intra-log-deduplication-clustering/03-01-PLAN.md"
  - ".planning/milestones/v1.0-phases/03-deterministic-intra-log-deduplication-clustering/03-01-SUMMARY.md"
  - ".planning/milestones/v1.0-phases/03-deterministic-intra-log-deduplication-clustering/03-02-PLAN.md"
  - ".planning/milestones/v1.0-phases/03-deterministic-intra-log-deduplication-clustering/03-02-SUMMARY.md"
  - ".planning/milestones/v1.0-phases/03-deterministic-intra-log-deduplication-clustering/03-03-PLAN.md"
  - ".planning/milestones/v1.0-phases/03-deterministic-intra-log-deduplication-clustering/03-03-SUMMARY.md"
  - "pyproject.toml"
  - "src/incedental/__main__.py"
  - "src/incedental/cli.py"
  - "src/incedental/cluster.py"
  - "src/incedental/config.py"
  - "src/incedental/models.py"
  - "src/incedental/parser.py"
  - "tests/conftest.py"
  - "tests/test_cli.py"
  - "tests/test_cluster.py"
  - "uv.lock"
covered_digest: "v4:sha256:99f74ddd78fc0fe7d50cc52c92132b6ea1d863a0dc96414298356675291103e9"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 7
  total: 7
  not_honored: []
re_verification:
  previous_source: "63e1d14b2e01e9b6400548dafb9f275d6ee70d51"
  previous_verified: "2026-12-10T00:18:28Z"
  previous_status: gaps_found
  previous_score: "9/12"
  gaps_closed:
    - "A third checkout alias alone yields separate incidents. The same alias alongside real recurrence text preserves grouping (D-38)."
  gaps_remaining: []
  regressions: []
---

# Phase 03 Verification Report

## Re-verification on the Phase 05 branch

Verified source revision `98ee96fd1522001cd88477575ff4f6b7ce4708b3` on `feature/phase-05`. All 12 Phase 03 must-haves still hold. Phase 05 added separate GitHub and execute commands and refactored the shared Markdown fence scanner. The `cluster` command still reaches the local parser and sends the parsed entries and profile threshold to `cluster_output`. The clustering implementation, clustering tests, package manifest, and lockfile match the prior verification baseline.

| Requirement | Evidence at the verified revision |
| --- | --- |
| CLUST-01 | Both CLI entry points reconcile the reference-first partition and preserve the log. The local-only guard exercises deliberate disallowed reads, writes, socket calls, and subprocess calls. |
| CLUST-02 | The normalized key, hot-file, bridge, and alias-only/recurrence controls pass. Membership changes alter the ID, and unrelated appends preserve existing IDs. Different process hash seeds produce identical CLI output. |
| CLUST-03 | Numeric comparison, newest-member date and position, and threshold controls pass. A newest version equal to or above the threshold, an unknown newest version, or a missing threshold leaves the priority hint unset. |

The clustering and CLI selection passed 126 tests. The Phase 01–02 regression gate passed 383 tests. Ruff lint and formatting and strict mypy passed. GSD verified 10/10 artifacts and 7/7 key links across the three plans. The security register shows zero open Phase 03 threats. The current automated TDD checkpoint found zero `type: tdd` plans because the plans declare `type: execute`. The three summaries and reachable commits retain the original RED and GREEN evidence.

The full local collection finished in five groups with 754 passed and two live advisory-service tests skipped. The real Gitleaks controls were enabled. The review of the shared CLI and parser changes found no Phase 03 regression.

## Re-verification before Phase 05

Verified tracked inputs at `5722dd6e0b80e3492a69c161af0143581dd8216d`. Clustering and CLI tests rechecked upstream-link partitioning, normalized keys, deterministic ordering, and paired alias-only and genuine-recurrence cases. The shared CLI still dispatches clustering through the parse path.

The project suite passed 591 tests with the real Gitleaks controls enabled. Two tests that query the live dependency advisory service were skipped. Ruff lint and format, strict mypy, and the phase's GSD TDD checkpoint passed. Prior acceptance and the original verification evidence are retained below.

**Phase goal**

Users can deterministically separate already-linked entries from un-triaged `open` incidents and cluster recurrences by artifact and text similarity at zero LLM cost.

**Source** `df3f471bcb5142febb542cd832d124ef8c7af795` · **Status** `passed` · **Verification refresh** 2026-12-10T01:18:48Z

At `63e1d14`, a quoted alias immediately after `artifact:` falsely joined two open incidents and failed roadmap criterion 2 and two Plan 03-02 truths. The CLI re-verification at `1be2be78` confirmed two singletons for that input in either field and one two-member cluster when genuine recurrence text was present. The refresh at `4269fd3` verified the expanded regression matrix after the signed closeout at `4827741`.

The source and test diff from the externally reviewed revision `5c0d5f7` changes only `src/incedental/cluster.py` and `tests/test_cluster.py`. Partitioning, Union-Find, ID generation and age priority retain their wiring. The current check exercises the five approved artifact-handling fixes. [External review evidence](../../reviews/03-external-review.md)

## Observable truths

| Source | Truth | Status | Evidence |
| --- | --- | --- | --- |
| Roadmap 1 | Separate upstream-linked incidents from unlinked open candidates through the local CLI, without LLM or network calls. | VERIFIED | Parsed URL and shorthand scope, status precedence and exact anchor/count reconciliation in [CLI tests](../../../tests/test_cli.py#L206). The guarded run allows only the configured input reads. |
| Roadmap 2 | Group candidates by normalized component/artifact and stdlib lexical Union-Find into stable IDs while keeping unrelated hot-file incidents separate. | VERIFIED | Prior hot-file and bridge checks carry forward. Current paired probes verify that checkout names, artifact aliases and line suffixes preserve the expected separation and recurrence grouping. |
| Roadmap 3 | Explicitly tag clusters whose newest version falls below the profile threshold using numeric ordering. | VERIFIED | The CLI tags `1.9.0` under `1.22.0`. Equal, greater, unknown, and omitted-threshold controls emit no tag. [CLI threshold fixture](../../../tests/test_cli.py#L277), [parsed-entry controls](../../../tests/test_cluster.py#L59) |
| 03-01 | Emit schema 1, reconcile reference-first partitions and return a zero result on empty input. | VERIFIED | Both entry points and the exact partition and empty-payload cases passed. [CLI assertions](../../../tests/test_cli.py#L158) |
| 03-01 | Both entry points use the configured log, and failures return escaped diagnostics with empty stdout and the corresponding exit code. | VERIFIED | Missing, directory, invalid UTF-8 and above-cap inputs match parse routing. At-cap input succeeds and malformed profile validation precedes dispatch. [Diagnostic controls](../../../tests/test_cli.py#L350) |
| 03-01 | Missing checkout succeeds, log bytes/mode/inode/size/mtime are preserved, and evidence controls round-trip through escaped JSON. | VERIFIED | The subprocess test exercises both escape characters and an absent checkout. Its isolated append changes the bytes and trips the equality contrast. [Read-only check](../../../tests/test_cli.py#L400) |
| 03-02 | Keep incomplete keys or unusable text as singletons, and join complete buckets only on lexical recurrence evidence. | VERIFIED | The focused re-run covers incomplete keys, unusable text, the hot-file pair and the bridge with and without its middle member. The CLI independently confirms both alias-only variants stay separate. |
| 03-02 | Sorted member anchors determine IDs, hash seeds preserve stdout, and unrelated appends preserve existing IDs. | VERIFIED | Golden digest and unrelated-append controls pass, changed membership changes the ID, and two real CLI processes produce equal raw output with different hash seeds. [Membership controls](../../../tests/test_cluster.py#L441), [hash-seed check](../../../tests/test_cli.py#L244) |
| 03-02 | Third checkout aliases alone preserve singletons, while genuine recurrence text can join the pair. | VERIFIED | The original 16-case matrix passes within the current focused selection. Independent heading and summary probes cover line suffixes, spaced checkout paths with explicit prose and closing wrappers. [Scanner](../../../src/incedental/cluster.py#L112), [alias-only cases](../../../tests/test_cluster.py#L345), [real recurrence cases](../../../tests/test_cluster.py#L386) |
| 03-03 | The newest dated member, with later source position breaking a tie, drives the strictly-below-threshold hint. | VERIFIED | The newest date is deliberately earlier in file order in the numeric controls. The two same-date cases assert `1.9.0` from the later source line. [Version tests](../../../tests/test_cluster.py#L59) |
| 03-03 | Threshold changes preserve membership, IDs and deterministic display order. | VERIFIED | Configured versus omitted threshold CLI inputs preserve the ordered membership/ID sequences and original log bytes. [Threshold toggle](../../../tests/test_cli.py#L303) |
| 03-03 | Unknown newest version or absent threshold yields `false` and `null`. | VERIFIED | The current probe with an older member at `1.1.0` suppresses the hint when the newest version is unknown. Setting only the newest version to `1.9.0` emits the hint under `1.22.0`. Unit and CLI omitted-threshold cases pass. [Version fixtures](../../../tests/test_cluster.py#L59) |

## Required artifacts

| Artifact | Result | Verified behavior or gap |
| --- | --- | --- |
| `src/incedental/cli.py` | VERIFIED | Registered `cluster` dispatch reaches bounded local parsing, passes the profile threshold and renders one ASCII-escaped JSON object. |
| `src/incedental/cluster.py` | VERIFIED | Partition, Union-Find, ID and age logic run against parsed entries. The quoted path following a label reaches artifact masking before lexical scoring. |
| `tests/test_cli.py` | VERIFIED | Both normal CLI entry points, version toggles, synthetic partition and local-only controls run. |
| `tests/test_cluster.py` | VERIFIED | Parsed-entry fixtures assert exact membership and cutoff, bridge, version and golden-ID results. The regression matrix covers standalone and label-adjacent paired quotes and inline code, in headings and summaries, with and without recurrence text. |

The initial GSD queries passed 3/3, 3/3 and 4/4 artifact rows and 3/3, 2/2 and 2/2 link rows. The gap-closure diff changes the text span scanner and adds parsed-entry tests. The four artifacts and their wiring were checked against the current source.

## Key links and data flow

| From | To | Evidence | Status |
| --- | --- | --- | --- |
| Console and module entry points | CLI | The package script and module both call `main`. It dispatches `cluster` to `_run_parse`. [Script](../../../pyproject.toml#L9), [module](../../../src/incedental/__main__.py#L3), [dispatch](../../../src/incedental/cli.py#L126) | WIRED |
| CLI | Config loader and parser | The configured profile loads first. `read_input(profile.log_path, MAX_LOG_BYTES)` supplies the bytes for `parse_log`. [CLI](../../../src/incedental/cli.py#L91), [config](../../../src/incedental/config.py#L401) | FLOWING |
| CLI | Cluster output | `ParseResult.entries` and the validated optional numeric threshold flow into the clusterer. The returned dictionary flows into stdout JSON. [CLI](../../../src/incedental/cli.py#L96) | FLOWING |
| Parser/models | Partition and grouping | Parsed upstream refs, status, role fields and anchor feed the partition and normalized buckets. [Parser](../../../src/incedental/parser.py#L417), [clustering](../../../src/incedental/cluster.py#L223) | FLOWING |
| Parsed members | Cluster output values | Sorted anchors feed SHA-256 and order. Parsed dates and heading lines select the newest member. Its version, summary and member evidence feed the rendered fields. [Rendering](../../../src/incedental/cluster.py#L185) | FLOWING |

## Behavioral checks

At `df3f471`, 94 focused pytest cases passed. The direct synthetic parser-to-cluster probes below assert exact membership size and reconcile the emitted anchors with both input entries. Text variants ran in headings and summaries. The orchestrator's full gate exited 0 after 481 pytest cases, Ruff lint and formatting checks, and strict mypy. The verifier removed its pytest scratch directory.

| Reviewed behavior | Observed paired results |
| --- | --- |
| Symptom words overlap a checkout name | Repeated `cursor rollback failed` grouped as `[2]`. The same artifact with different symptoms yielded `[1, 1]`. |
| Checkout path ends in `:42` or `#L42` | Alias-only checkout and repository-relative forms each yielded `[1, 1]`. Prepending repeated symptom text to each checkout form yielded `[2]`. |
| Explicit prose before a spaced checkout path inside plain quotes or inline code | Matching symptoms yielded `[2]`. Distinct symptoms yielded `[1, 1]` for both delimiters. |
| Closing wrapper before `in <checkout>` | The wrapped inline-code and unwrapped quoted alias-only inputs both yielded `[1, 1]`. Recurrence text beside the wrapped form yielded `[2]`. |
| Ordinary quotes in the Artifact field | Equivalent complete double-quoted, single-quoted and bare paths yielded `[2]` in the tested pairings. An unmatched opening quote kept the entries separate with `[1, 1]`. |

The earlier verifier reran all 16 approved regression cases at `4269fd3`. Two separate in-memory mutation controls run by the orchestrator each produced eight intended assertion failures. The orchestrator's full gate at that source exited 0 after 451 pytest cases, Ruff lint and formatting checks, and strict mypy. The earlier verifier removed its scratch directory.

The initial verifier ran 89 focused pytest cases across CLI and grouping contracts. Gap closure at `1be2be78` re-exercised 39 cases for alias handling, surrounding prose, hot-file separation, transitive links, singleton behavior and membership IDs.

The independent probe used two dated open entries with component `Writer` and artifacts `/sample/.worktrees/first/src/runner.py` and `/sample/.worktrees/second/src/runner.py`. Each invocation of `python -m incedental --config <synthetic-profile> cluster` reconciled candidate and group counts with the two source entries and confirmed the log contents. Both fields produced these results.

| Text variant | Expected group sizes | Group sizes at `1be2be78` |
| --- | --- | --- |
| `"temporary scratch directory/.worktrees/release-review/src/runner.py"` | `[1, 1]` | `[1, 1]` |
| `artifact:"temporary scratch directory/.worktrees/release-review/src/runner.py"` | `[1, 1]` | `[1, 1]` |
| `cursor rollback drops checkpoint artifact:"temporary scratch directory/.worktrees/release-review/src/runner.py"` | `[2]` | `[2]` |
| Same labeled alias in inline code | `[1, 1]` | `[1, 1]` |
| Same quoted contraction and recurrence wording before the alias | `[2]` | `[2]` |
| Different quoted contractions and recurrence wording before the same alias | `[1, 1]` | `[1, 1]` |

The initial probe at `63e1d14` emitted `[2]` for the labeled alias in either field and exited 1 with `AssertionError: A shared punctuation-adjacent quoted checkout alias alone must stay separate`. The gap-closure probe at `1be2be78` exited 0, and both gap-closure scratch directories were removed.

### Probe execution

The plans specify named pytest cases and a historical edge-assumption classification. There are no phase-declared or conventional shell probe files. Current behavior was exercised by the commands above.

## Requirements and decisions

| Requirement | Plan | Status | Basis |
| --- | --- | --- | --- |
| CLUST-01 | 03-01 | SATISFIED | Local dispatch partitions exact repository-scoped anchors and issue numbers, with guarded operations and escape/error controls. |
| CLUST-02 | 03-02 | SATISFIED | D-36, D-37 and D-40 coverage carries forward with the current-source suite. Reproducing the D-38 alias case now preserves both singletons, and adding genuine recurrence joins the pair. |
| CLUST-03 | 03-03 | SATISFIED | D-41 numeric age analysis, date/position ordering and no-mutation cases pass. |

All roadmap-mapped requirements have plans. GSD found artifacts for all seven tracked decisions. The behavioral verdict above governs D-38.

## Prohibitions

| Plan statement | Disposition | Evidence |
| --- | --- | --- |
| CLUST-01 · Keep incident content local to the cluster command | VERIFIED by the verifier for the shipped command | The configured-input fixture asserts reads of only the profile and log and deliberately trips blocked socket, subprocess, disallowed path and write sentinels. The builtins-open case independently trips the guarded disallowed read. The live branch traces parsed content into local stdout and has no external-service call. [Sentinels](../../../tests/test_cli.py#L428), [CLI branch](../../../src/incedental/cli.py#L91) |
| CLUST-03 · Keep the age hint as priority and preserve status | VERIFIED by the verifier for the shipped command | The comparison sets a boolean and the exact priority hint. The command only serializes the result. The threshold toggle preserves the log bytes, and the separate write controls trip on deliberate writes. [Rendering](../../../src/incedental/cluster.py#L195), [CLI threshold fixture](../../../tests/test_cli.py#L277) |

## Anti-pattern and test-quality checks

| Location | Finding | Disposition |
| --- | --- | --- |
| `src/incedental/cluster.py:25–30,112–142` | The prior bare span consumed the opening quote after `artifact:`. The quoted branch now receives the complete path, and the reproduced false edge is gone. | CLOSED. |
| `src/incedental/cli.py:137` | Stub fallback is reachable through commands scoped to later phases. The earlier cluster dispatch returns before it. | INFO. |

The inspected requirement tests assert exact payloads, memberships, hints, IDs, or diagnostic text. The grouping fixture removes the bridge to prove the opposite result. The ID test uses a golden expected value alongside behavior contrasts. No requirement-linked tests were disabled, and no unresolved debt markers appeared in the four changed Python files.

## Advisory

None.

## Human verification

No human-only check remains for the examined contracts.
