# Phase 3 — Deterministic Intra-Log Deduplication & Clustering Research

**Researched** 2026-12-09  
**Domain** Read-only Python CLI and deterministic candidate grouping  
**Confidence** High for current contracts and synthetic observations. The scorer is calibrated to the cases below.

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions

The following defaults were selected in the requested `--auto` discussion. Phase 01's CLI and toolchain contract and Phase 02's parser contract carry forward.

### Partition and incomplete fields

- **D-35:** A nonempty parsed `upstream_refs` takes precedence over status. Full issue URLs and repository-qualified shorthand recognized by the parser are equivalent. Entries without upstream references are cluster candidates only when `status_kind` is `open`. Count other unlinked entries under `non_open`.
- **D-36:** Keep eligible entries with a missing or blank component or artifact as singletons. Missing grouping information can never serve as a shared match key.

### Similarity and normalization

- **D-37:** Normalize casing, whitespace and path separators consistently. Normalize recognizable worktree and phase-path variants when they refer to the same artifact. Preserve path distinctions needed to keep unrelated files in separate buckets.
- **D-38:** Require lexical evidence within each complete component/artifact bucket, including buckets with two entries. Use heading and summary for similarity. If neither supplies usable text, keep the incident as a singleton. Union-Find links qualifying pairs. Planning must pin the similarity recipe with recurrence and unrelated-incident fixtures, including a bridge case that documents the behavior of transitive links.

### Output and cluster IDs

- **D-39:** Start from architecture §2's versioned JSON contract and keep the three partition counts, pre-linked anchors and upstream references, cluster membership, and review hints. Empty input succeeds with zero counts and empty arrays. No additional CLI flags are needed. Local summaries and evidence are source material for later review and still require the Phase 4 outbound PII gate.
- **D-40:** Derive each cluster ID deterministically from the sorted member anchors and order output deterministically. Re-running unchanged input and appending an unrelated entry preserve existing IDs. A membership change can change the ID. Keep the representative summary and evidence selection deterministic for the same input.

### Version priority

- **D-41:** Use the version on the newest dated cluster member, breaking date ties by later position in the append-only log. Compare numerically against the configured threshold and tag only strictly older versions with `check-fixed-on-base-first`. An unknown newest version or absent threshold yields no positive age hint. The hint only changes verification priority.

### Planner discretion

Choose the lexical scorer, threshold, normalization patterns, ID encoding and deterministic display order with synthetic positive and negative controls. Reuse the current parser and profile types.

### Deferred Ideas (OUT OF SCOPE)

No scope additions. Cluster split and merge overrides remain under EXEC-01.

</user_constraints>

## Summary

Use the existing bounded parse path, then pass `ParseResult.entries` to one pure clustering module. Use parsed upstream references to partition before scoring. Group complete candidates by conservative lexical path normalization and token-set Jaccard, then form connected components with Union-Find. The synthetic probe supports a threshold of one-half with at least two distinct shared tokens. [VERIFIED: src/incedental/cli.py:80-96] [VERIFIED: src/incedental/parser.py:439-467] [VERIFIED: Python 3.15.2 synthetic probe below]

Derive IDs from sorted parser anchors. Set version priority from the most recent date and heading line, using the numeric threshold already on the profile. Test those behaviors through the CLI and independently at the pure transformation boundary. [VERIFIED: src/incedental/parser.py:419-434,499-506] [VERIFIED: src/incedental/config.py:17-31,443-460] [VERIFIED: 03-CONTEXT.md:29-34]

## Architectural Responsibility Map

| Capability | Primary tier | Secondary tier | Rationale |
|---|---|---|---|
| Load profile and read log | Local CLI | Local filesystem | Reuse validated profile and the bounded reader. [VERIFIED: src/incedental/cli.py:90-96,120-128] |
| Partition, normalize, score and group | Local domain | Parser | Pure transformation over frozen parsed entries and the profile threshold. [VERIFIED: src/incedental/models.py:46-64,109-114] [VERIFIED: .planning/research/ARCHITECTURE.md:491-496] |
| Emit versioned result and diagnostics | Local CLI | Local domain | CLI encodes one JSON object and reports input failures on stderr. [VERIFIED: src/incedental/cli.py:80-96] |

## Project Constraints

Apply the supplied AGENTS.md directives relevant to the phase: prefer the smallest implementation, retain profile/parser behaviors, use typed Python, verify both directions of new guards with synthetic data, and use the project's Ruff, strict mypy and pytest gates. Active research and validation settings are `"nyquist_validation": true`, `"security_enforcement": true`, and `"tdd_mode": true`. [VERIFIED: supplied AGENTS.md] [VERIFIED: .planning/config.json:23-29,51-58] [VERIFIED: pyproject.toml:12-38]

<phase_requirements>

## Phase Requirements

| ID | Description | Research support |
|---|---|---|
| CLUST-01 | User can run `incedental cluster` to separate entries already citing an `upstream_repo#NNN` URL from genuinely un-triaged `open` entries at zero LLM cost | Use the parser's repository-scoped reference tuple and three-way partition. [VERIFIED: .planning/REQUIREMENTS.md:25] [VERIFIED: src/incedental/parser.py:222-239] |
| CLUST-02 | Clusterer deterministically groups un-triaged `open` entries by normalized `(component, artifact)` and stdlib lexical similarity (Union-Find) into stable cluster IDs | Normalize recognized wrappers, score each complete bucket and digest sorted anchors. [VERIFIED: .planning/REQUIREMENTS.md:26] [VERIFIED: Python 3.15.2 synthetic probe below] |
| CLUST-03 | Clusterer tags clusters whose newest entry predates `min_version_for_active` (using numeric semver comparison) for prioritized `fixed-on-base` verification | Compare the newest dated member's parsed numeric triple to the optional threshold. [VERIFIED: .planning/REQUIREMENTS.md:27] [VERIFIED: 03-CONTEXT.md:34] |

</phase_requirements>

## Standard Stack

| Component | Version or contract | Purpose |
|---|---|---|
| Project Python and stdlib | `requires-python = ">=3.15"`, `dependencies = []`. Observed Python 3.15.2. [VERIFIED: pyproject.toml:1-7] [VERIFIED: local Python version probe] | Use `re`, `unicodedata`, sets and `itertools.combinations` for pair scoring, and `hashlib` / `json` for stable IDs and JSON output. [VERIFIED: Python 3.15.2 synthetic probe below] [CITED: docs.python.org/3/library/hashlib.html] [CITED: docs.python.org/3/library/json.html] |
| Existing development tooling | Observed uv 0.13.10 and pytest 9.2.0. [VERIFIED: local uv and pytest version probes] | Keep the current pytest / Ruff / strict mypy setup. [VERIFIED: pyproject.toml:12-38] |

## Architecture Patterns

```mermaid
flowchart LR
    A[Local CLI arguments and JSON profile] --> B[Bounded incident-log read and parse]
    B -->|input failure| E[Diagnostic on stderr]
    B -->|parsed entries| P{Upstream references or open status?}
    P -->|linked| L[Record anchor and issue numbers]
    P -->|unlinked and non-open| N[Count]
    P -->|open and unlinked| G[Normalize keys and score eligible pairs]
    G --> S[Singletons and Union-Find groups]
    S --> V[Member IDs and version hints]
    V --> O[Versioned JSON on stdout]
    L --> O
    N --> O
```

Flow derives from [VERIFIED: 03-CONTEXT.md:9,19-34] and [VERIFIED: src/incedental/cli.py:80-96,120-132].

| Component | Responsibilities |
|---|---|
| Existing CLI | `"cluster"` is registered. Wire its dispatch to the same reader, parser and log error reporting used by parse. Existing codes are `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`, and the cap is `MAX_LOG_BYTES = 64 * 1024 * 1024`. [VERIFIED: src/incedental/cli.py:27-35,80-96,120-132] [VERIFIED: src/incedental/models.py:16-18] [VERIFIED: src/incedental/parser.py:83-87] |
| Existing parser and model | Consume `entries: tuple[IncidentEntry, ...]`, `fields: Mapping[FieldRole, str \| None]`, `upstream_refs: tuple[int, ...]`, `version_norm: str \| None`, `date: str`, `heading_line: int`, and `anchor: str`. Use `OPEN = "open"` and roles `COMPONENT = "component"`, `ARTIFACT = "artifact"`, `SUMMARY = "summary"`, `EVIDENCE = "evidence"`. The parser initializes mapped optional values to `None`. [VERIFIED: src/incedental/models.py:24-43,46-64,109-114] [VERIFIED: src/incedental/parser.py:88-94,298-300,419-435,467] |
| Proposed cluster module | Take parsed entries and `min_version_for_active: tuple[int, int, int] \| None`. Keep filesystem I/O and diagnostic formatting at the CLI boundary. [VERIFIED: src/incedental/config.py:17-31] [VERIFIED: .planning/research/ARCHITECTURE.md:491-496] |

### Partition and grouping

1. Test `upstream_refs` first. Then admit only `StatusKind.OPEN` to scoring. Use every remaining unlinked entry only in the non-open count. The parser collects sorted unique references from the entire entry and scopes them to the configured repo. [VERIFIED: 03-CONTEXT.md:19-20] [VERIFIED: src/incedental/models.py:33-43] [VERIFIED: src/incedental/parser.py:222-239,418-434,445-446]
2. Normalize keys as text. NFC, casefold, collapse whitespace, and map backslash to slash. Treat `None` and collapsed empty keys as ungroupable. For artifacts, strip a recognized `.worktrees/<checkout>/` prefix or an ` in …/.worktrees/<checkout>` suffix and a leading `./`. Preserve the remaining directory path. Within `.planning/phases/<phase>-<slug>/<phase>-<plan>-PLAN.md`, normalize only the matching phase identifiers. Preserve the slug and plan slot. Keep an unqualified basename distinct unless a proven alias is introduced. Use worktree-prefix, worktree-suffix, Windows-separator, different-directory, different-slug and different-plan controls. [VERIFIED: 03-CONTEXT.md:20-25,38] [VERIFIED: .planning/research/PITFALLS.md:181-194] [VERIFIED: Python 3.15.2 synthetic path probe]
3. Tokenize heading after the parsed date plus summary with the Unicode alphanumeric pattern `r"[^\W_]+"` on folded text. Subtract tokens from that entry's component and artifact fields so shared bucket labels and worktree text alone cannot create an edge. Precompute sets once. Evaluate pairs in every complete bucket. Link on at least two distinct shared tokens and Jaccard at least one-half. A date-only heading contributes an empty portion. Entries with no remaining tokens or incomplete keys stay singleton. [VERIFIED: 03-CONTEXT.md:20-25,38] [VERIFIED: src/incedental/parser.py:33-37,419-424] [VERIFIED: Python 3.15.2 synthetic lexical probe below]
4. Union only qualifying within-bucket pairs. Initialize every eligible member so isolated entries survive. Gather connected components after processing edges. For comparable bucket sizes `k`, pair work is bounded by the sum of `k(k-1)/2`; avoid mixing buckets and avoid retaining an edge list. [VERIFIED: 03-CONTEXT.md:25] [CITED: docs.python.org/3/library/itertools.html#itertools.combinations]

### Output and version priority

- Preserve the design shape verbatim at the key level: `"schema_version": 1`, `"total_entries"`, `"counts"` with `"pre_linked"`, `"non_open"`, `"open_unlinked"`, `"clusters"`, and top-level `"pre_linked"` and `"clusters"` arrays. A pre-linked item carries `"anchor"`, `"status_kind"`, `"upstream_refs"`. A cluster carries `"cluster_id"`, `"component_key"`, `"artifact_key"`, `"entry_anchors"`, `"entry_count"`, `"date_range"`, `"newest_version"`, `"below_min_version"`, `"priority_hint"`, `"representative_summary"`, `"evidence_snippets"`. `total_entries` equals the sum of the three partition counts. `counts.clusters` is a separate rollup. [VERIFIED: .planning/research/ARCHITECTURE.md:157-192] [VERIFIED: 03-CONTEXT.md:29-30]
- Use `C-` plus the SHA-256 hex digest of a compact JSON array of sorted anchors. Sort members and pre-linked entries by anchor, and clusters by their first anchor. Use the newest member's nonblank summary or its date-stripped heading, and collect nonblank evidence fields in member order with first-occurrence deduplication. Emit `null` for absent normalized keys and untagged `priority_hint`. IDs depend on membership only. [VERIFIED: 03-CONTEXT.md:29-38] [VERIFIED: src/incedental/parser.py:147-155,499-506] [VERIFIED: Python 3.15.2 digest and parser append probes]
- Find the newest by `max(members, key=lambda entry: (entry.date, entry.heading_line))`. The parser validates dates and emits `date=anchor[: anchor.index(":")]`, `heading_line=start + 1` and a `version_norm` constrained by `r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}"` or `None`. Split the normalized version into three integers and apply strict `<` to the configured tuple when both exist. Set `"below_min_version"` to false and `"priority_hint"` to null otherwise. Use `"check-fixed-on-base-first"` only for true. [VERIFIED: src/incedental/parser.py:60,191-209,419-430,499-506] [VERIFIED: src/incedental/config.py:216-225,443-460] [VERIFIED: .planning/research/ARCHITECTURE.md:184-186] [VERIFIED: 03-CONTEXT.md:34]

## Don't Hand-Roll

| Problem | Reuse |
|---|---|
| Markdown fields, anchors, URL scanning and version syntax | `read_input` and `parse_log`. The parser's return is `ParseResult(lines=lines, entries=tuple(entries))`. [VERIFIED: src/incedental/parser.py:117-132,439-467] |
| Profile threshold validation and diagnostic handling | `load_profile` and `_report_input_failure`; profile tuple construction and input exit codes already have paths through the CLI. [VERIFIED: src/incedental/config.py:216-230,443-460] [VERIFIED: src/incedental/cli.py:80-96,120-126] |
| Fingerprint serialization | Stdlib `json.dumps` and `hashlib.sha256`. [CITED: docs.python.org/3/library/json.html] [CITED: docs.python.org/3/library/hashlib.html] |

## Common Pitfalls

- **Shared file or template dominates the score.** Require lexical evidence even in a two-member bucket. Keep a hot-file negative with shared words and a true recurrence in the same artifact family. A bucket-only control would merge the hot-file pair. [VERIFIED: 03-CONTEXT.md:25] [VERIFIED: Python 3.15.2 synthetic lexical probe below]
- **Connected groups can contain endpoints with a low score.** Confirm A–B and B–C links, then remove B and require A and C to separate. This demonstrates the explicit transitive behavior on those fixtures. [VERIFIED: 03-CONTEXT.md:25] [VERIFIED: Python 3.15.2 synthetic lexical probe below]
- **A later source line can carry an older date or an unknown version.** Test date precedence, same-day position and an unknown newest member with a known older version. String comparison gives the opposite verdict for `1.9.0` and `1.22.0`. [VERIFIED: 03-CONTEXT.md:34] [VERIFIED: Python 3.15.2 parser and numeric comparison probes]
- **Registered command still has a stub assertion.** The `"cluster"` entry in the parameterized stub test expects `"incedental: {name}: not implemented yet\n"`. Remove that case when wiring the command and keep malformed-profile coverage. [VERIFIED: tests/test_cli.py:209-236]

## Code Examples

These excerpts encode the probed scorer and digest choices. [VERIFIED: Python 3.15.2 synthetic scorer and digest probes] [CITED: docs.python.org/3/library/json.html] [CITED: docs.python.org/3/library/hashlib.html]

```python
shared = len(left_tokens & right_tokens)
qualifies = shared >= 2 and 2 * shared >= len(left_tokens | right_tokens)

payload = json.dumps(sorted(member_anchors), ensure_ascii=True, separators=(",", ":"))
cluster_id = "C-" + hashlib.sha256(payload.encode("ascii")).hexdigest()
```

The local probe used component `Writer` and `.planning/STATE.md` with Unix and Windows worktree wrappers. The scorer removed the shared component/artifact tokens. [VERIFIED: Python 3.15.2 synthetic probe]

| Synthetic entry | Summary |
|---|---|
| A | `cursor rollback drops checkpoint` |
| B | `cursor rollback drops checkpoint after restart` |
| C | `rollback checkpoint after restart` |
| D | `cursor serializer drops compliance metadata` |

Observed A–B `4/6` and B–C `4/6` qualified, A–C `2/6` and A–D `2/7` did not. B–D and C–D also failed the rule. A date and heading containing only bucket labels produced no tokens in the tested case. The probe checked equivalent worktree spellings and distinct directories, phase slugs and plan slots. It also checked identical IDs for both orders of a two-anchor membership and a changed ID for the tested removal. [VERIFIED: Python 3.15.2 synthetic lexical, path and digest probes]

## Validation Architecture

| Property | Value |
|---|---|
| Framework and config | pytest 9.2.0 observed in the project environment. Config excerpt `testpaths = ["tests"]`, `addopts = ["-ra", "--strict-markers", "--strict-config"]`. [VERIFIED: local pytest version probe] [VERIFIED: pyproject.toml:36-38] |
| Existing fixtures | Reuse the synthetic `valid_profile_dict`, `valid_profile_path`, `write_log` and `loaded_profile` fixtures. [VERIFIED: tests/conftest.py:12-39,62-85] |
| Quick run after implementation | `uv run --locked pytest -q tests/test_cluster.py tests/test_cli.py` (proposed clustering test file). |
| Full run | `uv run --locked pytest -q`, plus Ruff check and format check and strict mypy before phase verification. [VERIFIED: .planning/REQUIREMENTS.md:14] [VERIFIED: pyproject.toml:12-38] |

| Requirement | Automated behavior check | File and status |
|---|---|---|
| CLUST-01 | CLI fixture with open and non-open linked entries, matching full URL and shorthand, foreign-repo negative, open-unlinked and unlinked non-open. Assert each partition and reconcile counts with membership. Check empty input and parse diagnostic parity. | Extend existing CLI tests. Current parser reference tests and prior CLI cases ran in the local baseline. [VERIFIED: tests/test_cli.py:132-236] [VERIFIED: tests/test_parser_values.py:147-180] |
| CLUST-02 | Use the lexical probe's recurrence and hot-file negative, then the bridge with and without B. Include path controls sharing a basename, blank/missing keys, and date-only or bucket-only headings. Assert exact membership and ID stability on repeat and unrelated append; include a membership change and two subprocess hash seeds as controls. | Add proposed `tests/test_cluster.py` plus CLI coverage. [VERIFIED: 03-CONTEXT.md:20-30,38] [VERIFIED: Python 3.15.2 synthetic probes] |
| CLUST-03 | Cover older `1.9.0` vs `1.22.0`, equal and later versions, absent threshold, unknown newest with an older known version, same-day later position, and dates out of file order. | Add to proposed `tests/test_cluster.py`. [VERIFIED: 03-CONTEXT.md:34,66] [VERIFIED: Python 3.15.2 parser and numeric comparison probes] |
| Read-only boundary | Verify same log bytes and metadata after success, local escaping and no payload on invalid log, success without a checkout, and no subprocess/network access from the command. Exercise an intentionally attempted call to confirm the test sentinel trips. | Extend existing CLI tests. [VERIFIED: 03-CONTEXT.md:9,29] [VERIFIED: src/incedental/cli.py:80-96] |

Write the missing cluster cases in Wave 0 using existing fixtures and verify that they fail the intended assertions before adding behavior. Run targeted tests per task and the full suite at the phase gate. The existing checks `tests/test_parser_values.py tests/test_cli.py` passed 75 cases in one local run. [VERIFIED: .planning/config.json:23-29,51-58] [VERIFIED: local pytest run]

## Security Domain

Use ASVS categories for the local CLI surfaces below. The phase boundary is `"runs locally without network calls, LLMs or log mutations"`. [VERIFIED: 03-CONTEXT.md:9] [CITED: asvs.owasp.org/]

| ASVS category | Local control |
|---|---|
| V2 Validation and Business Logic | Reuse the existing schema and parse errors. Bound file reads, scope comparisons to complete buckets, and keep unsupported versions out of positive priority. [VERIFIED: src/incedental/parser.py:83-87,117-132,439-467] [VERIFIED: 03-CONTEXT.md:20-25,34] [CITED: github.com/OWASP/ASVS/blob/master/5.0/en/0x11-V2-Validation-and-Business-Logic.md] |
| V5 File Handling | Open only the configured profile and log for reads. Treat artifact paths and issue URLs as inert strings. Pass malformed log errors through existing escaped diagnostics. [VERIFIED: src/incedental/cli.py:40-48,80-96,120-126] [VERIFIED: 03-CONTEXT.md:9] [CITED: github.com/OWASP/ASVS/blob/master/5.0/en/0x14-V5-File-Handling.md] |
| V14 Data Protection | Keep summaries and evidence in local JSON for the user. Route outbound drafts through Phase 4's PII gate. Use synthetic inputs for automated tests. [VERIFIED: 03-CONTEXT.md:29,66] [CITED: github.com/OWASP/ASVS/blob/master/5.0/en/0x23-V14-Data-Protection.md] |

Inspect the proposed cluster dispatch for subprocess, network and mutation paths. Verify that terminal control characters remain encoded in JSON and diagnostics. Auth, sessions and access-control mechanisms are outside the local-only phase boundary, and the digest serves as a membership identifier. [VERIFIED: 03-CONTEXT.md:9,29-34] [VERIFIED: src/incedental/cli.py:36-48,80-96] [CITED: docs.python.org/3/library/json.html]

## Assumptions Log

No unresolved factual assumptions. The proposed normalization, scorer and display choices exercise delegated planner discretion, with behavioral findings scoped to the synthetic probes.

## Sources

- Current CLI, parser, profile, models, pytest fixtures, Phase 2 context and learnings, and Phase 03 decisions and requirements as cited above. The local Graphify checkout graph identified the source contracts. [VERIFIED: local graphify query]
- Python standard library references for digesting and JSON encoding. [hashlib](https://docs.python.org/3/library/hashlib.html) and [json](https://docs.python.org/3/library/json.html).
- OWASP ASVS 5.0 categories for the phase's local input and output boundaries. [OWASP ASVS](https://asvs.owasp.org/).
