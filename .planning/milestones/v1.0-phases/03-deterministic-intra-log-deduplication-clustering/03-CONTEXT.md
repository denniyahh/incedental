# Phase 3: Deterministic Intra-Log Deduplication & Clustering - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver the read-only `incedental --config <profile> cluster` command for CLUST-01 through CLUST-03. It partitions parsed incidents, clusters unlinked open incidents by normalized component, artifact and lexical evidence, and identifies clusters to verify against `base_ref` first. The command runs locally without network calls, LLMs or log mutations. Later phases own upstream verification, PII screening, and write execution.
</domain>

<decisions>
## Implementation Decisions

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
</decisions>

<canonical_refs>
## Canonical References

Downstream agents must read these before planning.

- `.planning/ROADMAP.md` and `.planning/REQUIREMENTS.md` define Phase 3 and CLUST-01 through CLUST-03.
- `.planning/PROJECT.md` records the zero-runtime-dependency, portable CLI and approval constraints.
- `.planning/research/ARCHITECTURE.md` §2 gives the starting cluster JSON shape. D-40 supersedes the sequential-ID example.
- `.planning/research/PITFALLS.md` §7 covers same-artifact over-merging, worktree variants and numeric version ordering.
- `.planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-CONTEXT.md` locks anchors, status classification, version normalization, upstream references and field boundaries.
- `.planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-LEARNINGS.md` records the verified parser behavior carried forward.
</canonical_refs>

<code_context>
## Existing Code Insights

- `src/incedental/parser.py` provides `read_input`, `parse_log` and the existing input error classes. Reuse that path for parsing the configured log.
- `src/incedental/models.py` provides `IncidentEntry`, `FieldRole` and `StatusKind`. The entry already includes role values, `upstream_refs`, `version_norm`, anchor, date and line position.
- `src/incedental/config.py` gives the clusterer `Profile.min_version_for_active` as an optional numeric tuple.
- `src/incedental/cli.py` already registers the `cluster` subcommand. Its dispatch stub can follow `parse` for log limits and error routing, with one JSON object on stdout.
</code_context>

<specifics>
## Specific Ideas

Pair a recurrence across worktree variants with two unrelated incidents touching the same hot artifact. Include an open entry with a matching upstream reference, a foreign-repo reference, an unknown newest version, and numeric `1.9.0` versus `1.22.0` cases. Use synthetic fixtures.
</specifics>

<deferred>
## Deferred Ideas

No scope additions. Cluster split and merge overrides remain under EXEC-01.
</deferred>

---

*Phase: 03-deterministic-intra-log-deduplication-clustering*
*Context gathered: 2026-12-09*
