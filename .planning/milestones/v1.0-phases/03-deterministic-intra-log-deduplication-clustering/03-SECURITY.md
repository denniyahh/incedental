---
phase: "03"
slug: "deterministic-intra-log-deduplication-clustering"
status: verified
threats_open: 0
asvs_level: 1
register_authored_at_plan_time: true
created: "2026-12-09"
---

# Phase 03 Security

The audit covers the eight numbered plan threats at source revision `1be2be7` and the shared dependency risk.

## Trust Boundaries

| Boundary | Data crossing |
| --- | --- |
| Local profile and incident log to the CLI | User-controlled paths and incident Markdown |
| Parsed entries to clustering | Untrusted artifact text, status, issue references, and version fields |
| CLI to local stdout and stderr | Versioned review data and escaped diagnostics |

## Threat Register

| Threat | Severity | Disposition | Status | Evidence |
| --- | --- | --- | --- | --- |
| T-03-01 | Medium | Mitigate | Closed | The CLI reuses the bounded `read_input` path. CLI tests cover the configured cap and above-cap parser error. |
| T-03-02 | High | Mitigate | Closed | Paths in entries stay inert strings. Deliberate unconfigured reads trip the `os.open`, `io.open`, and `builtins.open` sentinels. |
| T-03-03 | High | Mitigate | Closed | The CLI tests preserve the synthetic log's bytes and metadata and exercise deliberate subprocess and socket sentinel calls. |
| T-03-04 | Medium | Mitigate | Closed | Partitioning consumes parser-scoped `upstream_refs`. Matching and foreign references are covered in the CLI partition case. |
| T-03-05 | Medium | Mitigate | Closed | The CLI uses ASCII-escaped JSON and preserves the parser's diagnostic routing and escaping. CLI fixtures exercise control characters in source text. |
| T-03-06 | Medium | Mitigate | Closed | A quoted alias immediately after a label contributes no shared lexical evidence. The independent CLI review confirmed path-only separation and genuine recurrence. |
| T-03-07 | Medium | Mitigate | Closed | Token sets are computed once per bucket member. Pair scoring iterates within complete-key buckets and unions qualifying pairs without storing an edge list. |
| T-03-08 | Medium | Mitigate | Closed | Tests cover numeric comparison, missing inputs, and newest-entry date and position. The priority value is serialized as a local hint. |
| T-03-SC | Low | Accept | Closed | The plans retain existing locked test tooling and stdlib-only runtime. The manifest and lockfile are unchanged from the phase base. |

## Accepted Risks Log

T-03-SC retains the existing dependency risk documented in the phase plans. Project-wide scanning is tracked in Phase 04.1.

## Sign-Off

All eight planned mitigations were traced to current source or passing synthetic tests. No blocking threat remains in the Phase 03 register.

## Security Audit 2026-12-10

| Metric | Count |
|---|---|
| Threats found | 9 |
| Closed | 9 |
| Open | 0 |

## Security Audit 2026-12-10

| Metric | Count |
|---|---|
| Threats found | 9 |
| Closed | 8 |
| Open | 1 |

## Security Audit 2026-12-10

| Metric | Count |
|---|---|
| Threats found | 9 |
| Closed | 9 |
| Open | 0 |
