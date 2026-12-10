---
phase: 03-deterministic-intra-log-deduplication-clustering
verified: 2026-12-10T00:18:28Z
status: gaps_found
score: 9/12 must-haves verified
covered_files: [".planning/phases/03-deterministic-intra-log-deduplication-clustering/03-01-PLAN.md", ".planning/phases/03-deterministic-intra-log-deduplication-clustering/03-01-SUMMARY.md", ".planning/phases/03-deterministic-intra-log-deduplication-clustering/03-02-PLAN.md", ".planning/phases/03-deterministic-intra-log-deduplication-clustering/03-02-SUMMARY.md", ".planning/phases/03-deterministic-intra-log-deduplication-clustering/03-03-PLAN.md", ".planning/phases/03-deterministic-intra-log-deduplication-clustering/03-03-SUMMARY.md", "pyproject.toml", "src/incedental/__main__.py", "src/incedental/cli.py", "src/incedental/cluster.py", "src/incedental/config.py", "src/incedental/models.py", "src/incedental/parser.py", "tests/conftest.py", "tests/test_cli.py", "tests/test_cluster.py"]
covered_digest: "v4:sha256:8b1905343fdb387b57bffe7e58c1c12d5eff07cb7b1fe7455786d4ab5292f461"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 7
  total: 7
  not_honored: []
gaps:
  - truth: "A third checkout alias alone yields separate incidents. The same alias alongside real recurrence text preserves grouping (D-38)."
    status: failed
    reason: "A label directly before a double-quoted checkout alias can hide the opening quote from the span scanner. The alias contributes matching tokens and the CLI merges two unlinked open entries that have no recurrence text."
    artifacts:
      - path: src/incedental/cluster.py
        issue: "_TEXT_SPAN consumes the quote in its bare match after artifact:, so _mask_artifact_mentions does not see the complete path."
      - path: tests/test_cluster.py
        issue: "The third-checkout matrix has a punctuation-adjacent backtick case and stand-alone quote cases. It lacks a punctuation-adjacent paired quote."
    missing:
      - "Recognize complete punctuation-adjacent paired quotes around aliases and remove only the alias before lexical scoring."
      - "Add heading and summary regression cases that expect two singletons for the alias alone and one group when genuine recurrence text is present."
---

# Phase 03 Verification Report

**Phase goal**

Users can deterministically separate already-linked entries from un-triaged `open` incidents and cluster recurrences by artifact and text similarity at zero LLM cost.

**Source** `63e1d14b2e01e9b6400548dafb9f275d6ee70d51` · **Status** `gaps_found` · **Initial verification** 2026-12-10T00:18:28Z

The real CLI false-merges two open incidents when their only shared material is `artifact:"temporary scratch directory/.worktrees/release-review/src/runner.py"`. The blocker covers roadmap criterion 2 and two Plan 03-02 truths. No later milestone phase owns the alias-masking contract.

## Observable truths

| Source | Truth | Status | Evidence |
| --- | --- | --- | --- |
| Roadmap 1 | Separate upstream-linked incidents from unlinked open candidates through the local CLI, without LLM or network calls. | VERIFIED | Parsed URL and shorthand scope, status precedence and exact anchor/count reconciliation in [CLI tests](../../../tests/test_cli.py#L206). The guarded run allows only the configured input reads. |
| Roadmap 2 | Group candidates by normalized component/artifact and stdlib lexical Union-Find into stable IDs while keeping unrelated hot-file incidents separate. | FAILED · BLOCKER | The hot-file fixture, bridge with and without its middle member, and ID controls pass. The CLI false merge in the independent probe shows a shared hot-file alias supplying lexical support in both fields. |
| Roadmap 3 | Explicitly tag clusters whose newest version falls below the profile threshold using numeric ordering. | VERIFIED | The CLI tags `1.9.0` under `1.22.0`. Equal, greater, unknown, and omitted-threshold controls emit no tag. [CLI threshold fixture](../../../tests/test_cli.py#L277), [parsed-entry controls](../../../tests/test_cluster.py#L52) |
| 03-01 | Emit schema 1, reconcile reference-first partitions and return a zero result on empty input. | VERIFIED | Both entry points and the exact partition and empty-payload cases passed. [CLI assertions](../../../tests/test_cli.py#L158) |
| 03-01 | Both entry points use the configured log, and failures return escaped diagnostics with empty stdout and the corresponding exit code. | VERIFIED | Missing, directory, invalid UTF-8 and above-cap inputs match parse routing. At-cap input succeeds and malformed profile validation precedes dispatch. [Diagnostic controls](../../../tests/test_cli.py#L350) |
| 03-01 | Missing checkout succeeds, log bytes/mode/inode/size/mtime are preserved, and evidence controls round-trip through escaped JSON. | VERIFIED | The subprocess test exercises both escape characters and an absent checkout. Its isolated append changes the bytes and trips the equality contrast. [Read-only check](../../../tests/test_cli.py#L400) |
| 03-02 | Keep incomplete keys or unusable text as singletons, and join complete buckets only on lexical recurrence evidence. | FAILED · BLOCKER | The singleton, transitive bridge, cutoff, and hot-file cases pass. The independent probe supplies alias-only input and still produces a two-member group. |
| 03-02 | Sorted member anchors determine IDs, hash seeds preserve stdout, and unrelated appends preserve existing IDs. | VERIFIED | Golden digest and unrelated-append controls pass, changed membership changes the ID, and two real CLI processes produce equal raw output with different hash seeds. [Membership controls](../../../tests/test_cluster.py#L354), [hash-seed check](../../../tests/test_cli.py#L244) |
| 03-02 | Third checkout aliases alone preserve singletons, while genuine recurrence text can join the pair. | FAILED · BLOCKER | A bare label before a paired quote changes membership from `[1, 1]` to `[2]` for the alias-only heading and summary variants. The genuine recurrence variant still yields `[2]`. |
| 03-03 | The newest dated member, with later source position breaking a tie, drives the strictly-below-threshold hint. | VERIFIED | The newest date is deliberately earlier in file order in the numeric controls. The two same-date cases assert `1.9.0` from the later source line. [Version tests](../../../tests/test_cluster.py#L52) |
| 03-03 | Threshold changes preserve membership, IDs and deterministic display order. | VERIFIED | Configured versus omitted threshold CLI inputs preserve the ordered membership/ID sequences and original log bytes. [Threshold toggle](../../../tests/test_cli.py#L303) |
| 03-03 | Unknown newest version or absent threshold yields `false` and `null`. | VERIFIED | An unknown newest member suppresses the hint despite an older known member. Unit and CLI omitted-threshold cases pass. [Version fixtures](../../../tests/test_cluster.py#L52) |

## Required artifacts

| Artifact | Result | Verified behavior or gap |
| --- | --- | --- |
| `src/incedental/cli.py` | VERIFIED | Registered `cluster` dispatch reaches bounded local parsing, passes the profile threshold and renders one ASCII-escaped JSON object. |
| `src/incedental/cluster.py` | SUBSTANTIVE AND WIRED · BLOCKER | Partition, Union-Find, ID and age logic run against parsed entries. The quoted alias case violates the grouping contract. |
| `tests/test_cli.py` | VERIFIED | Both normal CLI entry points, version toggles, synthetic partition and local-only controls run. |
| `tests/test_cluster.py` | VERIFIED | Parsed-entry fixtures assert exact membership and cutoff, bridge, version and golden-ID results. The blocker identifies the missing quoted alias regression case. |

The GSD artifact queries passed 3/3, 3/3 and 4/4 declared rows. The link queries passed 3/3, 2/2 and 2/2 declared rows. The CLI defect was reproduced after those structural checks.

## Key links and data flow

| From | To | Evidence | Status |
| --- | --- | --- | --- |
| Console and module entry points | CLI | The package script and module both call `main`. It dispatches `cluster` to `_run_parse`. [Script](../../../pyproject.toml#L9), [module](../../../src/incedental/__main__.py#L3), [dispatch](../../../src/incedental/cli.py#L126) | WIRED |
| CLI | Config loader and parser | The configured profile loads first. `read_input(profile.log_path, MAX_LOG_BYTES)` supplies the bytes for `parse_log`. [CLI](../../../src/incedental/cli.py#L91), [config](../../../src/incedental/config.py#L401) | FLOWING |
| CLI | Cluster output | `ParseResult.entries` and the validated optional numeric threshold flow into the clusterer. The returned dictionary flows into stdout JSON. [CLI](../../../src/incedental/cli.py#L96) | FLOWING |
| Parser/models | Partition and grouping | Parsed upstream refs, status, role fields and anchor feed the partition and normalized buckets. [Parser](../../../src/incedental/parser.py#L417), [clustering](../../../src/incedental/cluster.py#L191) | FLOWING |
| Parsed members | Cluster output values | Sorted anchors feed SHA-256 and order. Parsed dates and heading lines select the newest member. Its version, summary and member evidence feed the rendered fields. [Rendering](../../../src/incedental/cluster.py#L153) | FLOWING |

## Behavioral checks

Commands used `.venv/bin/python -m pytest -q -p no:cacheprovider` with explicit node selections or exact behavior filters and individual nine-second timeouts.

| Selection | Result |
| --- | --- |
| CLI cluster and malformed-profile routing | 22 passed, including the separate builtins-open control and configured-input run. |
| Connected bridge with unrelated singleton, then bridge removed | 1 passed each. |
| Artifact normalization, path distinction, alias and adjacent prose | 44 passed, including the checked-in issue #16 regression cases. |
| Hot-file, cutoff, incomplete keys, unusable text, heading-only, Unicode and IDs | 13 passed. |
| Newest version, tie by position and omission | 5, 2 and 1 passed respectively. |
| Independent synthetic module CLI probe | Asserted two candidate entries and separately reconciled the cluster count with the output array in each invocation. Both punctuation-adjacent alias-only cases failed the membership assertion. |

The independent probe used two dated open entries with component `Writer` and artifacts `/sample/.worktrees/first/src/runner.py` and `/sample/.worktrees/second/src/runner.py`. It ran `python -m incedental --config <synthetic-profile> cluster` with the same text in each entry, varying only the wording or the field. Heading and summary each reproduced the following results.

| Common text | Expected group sizes | Observed group sizes |
| --- | --- | --- |
| `"temporary scratch directory/.worktrees/release-review/src/runner.py"` | `[1, 1]` | `[1, 1]` |
| `artifact:"temporary scratch directory/.worktrees/release-review/src/runner.py"` | `[1, 1]` | `[2]` |
| `cursor rollback drops checkpoint artifact:"temporary scratch directory/.worktrees/release-review/src/runner.py"` | `[2]` | `[2]` |

The check exited 1 with `AssertionError: A shared punctuation-adjacent quoted checkout alias alone must stay separate`. The parse-to-cluster function probe independently reproduced the same summary outcome. Both fixture runs used synthetic data, and verification scratch directories were removed.

### Probe execution

The plans specify named pytest cases and a historical edge-assumption classification. There are no phase-declared or conventional shell probe files. Current behavior was exercised by the commands above.

## Requirements and decisions

| Requirement | Plan | Status | Basis |
| --- | --- | --- | --- |
| CLUST-01 | 03-01 | SATISFIED | Local dispatch partitions exact repository-scoped anchors and issue numbers, with guarded operations and escape/error controls. |
| CLUST-02 | 03-02 | BLOCKED | D-36, D-37 and D-40 controls pass. The D-38 alias can create a false lexical edge even though the fixture has no recurring incident wording. |
| CLUST-03 | 03-03 | SATISFIED | D-41 numeric age analysis, date/position ordering and no-mutation cases pass. |

All roadmap-mapped requirements have plans. GSD found artifacts for all seven tracked decisions. The behavioral verdict above governs D-38.

## Prohibitions

| Plan statement | Disposition | Evidence |
| --- | --- | --- |
| CLUST-01 · Keep incident content local to the cluster command | VERIFIED by the verifier for the shipped command | The configured-input fixture asserts reads of only the profile and log and deliberately trips blocked socket, subprocess, disallowed path and write sentinels. The builtins-open case independently trips the guarded disallowed read. The live branch traces parsed content into local stdout and has no external-service call. [Sentinels](../../../tests/test_cli.py#L428), [CLI branch](../../../src/incedental/cli.py#L91) |
| CLUST-03 · Keep the age hint as priority and preserve status | VERIFIED by the verifier for the shipped command | The comparison sets a boolean and the exact priority hint. The command only serializes the result. The threshold toggle preserves the log bytes, and the separate write controls trip on deliberate writes. [Rendering](../../../src/incedental/cluster.py#L163), [CLI threshold fixture](../../../tests/test_cli.py#L277) |

## Anti-pattern and test-quality checks

| Location | Finding | Disposition |
| --- | --- | --- |
| `src/incedental/cluster.py:24–28,77–109` | The bare span consumes the opening quote immediately after `artifact:`. Tokens from the remainder of the quoted alias can then create a false edge. | BLOCKER under CLUST-02 and D-38. |
| `src/incedental/cli.py:137` | Stub fallback is reachable through commands scoped to later phases. The earlier cluster dispatch returns before it. | INFO. |

The inspected requirement tests assert exact payloads, memberships, hints, IDs, or diagnostic text. The grouping fixture removes the bridge to prove the opposite result. The ID test uses a golden expected value alongside behavior contrasts. No requirement-linked tests were disabled, and no unresolved debt markers appeared in the four changed Python files.

## Human verification

No human-only check remains for the examined contracts. The CLUST-02 assertion is reproducibly red and requires a code fix.
