# Phase 3: Deterministic Intra-Log Deduplication & Clustering - Discussion Log

> Audit trail only. Planning decisions are in `03-CONTEXT.md`.

**Date:** 2026-12-09
**Mode:** `--auto`

| Area | Selected default | Alternative considered |
| --- | --- | --- |
| Partition and incomplete fields | Upstream refs win; only unlinked open entries qualify; missing component or artifact stays singleton | Infer grouping from incomplete keys |
| Similarity and normalization | Conservative normalization and lexical evidence for every merge; keep ambiguous cases separate | Merge by bucket alone for small buckets |
| Cluster output and IDs | Versioned JSON with IDs derived from sorted member anchors; unrelated appends preserve existing IDs | Sequential display IDs |
| Version priority | Use the newest dated member, breaking ties by log position; unknown produces no hint | Use maximum known version across all members |

Deterministic output carries forward the existing CLI schema and parser anchors. The selected defaults favor splitting ambiguous cases and giving verification priority only when the newest entry supports it.

Scoring and fixture details are delegated to planning. Cluster split and merge overrides remain deferred under EXEC-01.
