---
phase: "04"
slug: issue-template-renderer-fail-closed-pii-guard
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-10"
---

# Phase 04 — Security

The planned ASVS L1 mitigations were checked against source revision `8f81490` and its approved locked local test run. High and critical planned threats were closed for the exercised cases.

## Trust Boundaries

| Boundary | Data crossing |
| --- | --- |
| Checkout to renderer | Configured path, Issue Form text, and Markdown scaffold |
| Draft to scanner | Uploaded-format bytes, logical JSON strings, and operator regexes |
| Scanner to CLI | Digest, rule and position metadata, verdict, and fixed diagnostics |

## Threat Register

| Threat | Category | Component | Severity | Disposition | Evidence | Status |
| --- | --- | --- | --- | --- | --- | --- |
| T-04-01 | T | Issue Form structure | medium | mitigate | Duplicate-key and partial-form fallback controls | closed |
| T-04-02 | I | Template metadata | high | mitigate | Bounded relative-source CLI output and typed errors | closed |
| T-04-03 | I | Symlink containment | high | mitigate | Outside link rejected and contained configured form rendered | closed |
| T-04-04 | T | YAML structure | high | mitigate | Block-scalar, full fallback and quote-boundary controls | closed |
| T-04-05 | I | Template diagnostics | high | mitigate | Fixed fallback reason and no absolute path in renderer output | closed |
| T-04-06 | I | Plain-text path detection | high | mitigate | Built-in path controls and Issues #18 and #19 regression cases | closed |
| T-04-07 | I | Finding disclosure | critical | mitigate | CLI rejects the planted payload and excludes it from both streams | closed |
| T-04-08 | E | Scanner failure | critical | mitigate | Trapped matcher/read failures produce no passing result | closed |
| T-04-09 | D | Input and finding ceilings | high | mitigate | At-cap and above-cap controls and empty-match rejection | closed |
| T-04-10 | I | Decoded outbound metadata | critical | mitigate | Five outbound fields, duplicate keys and filename equivalence | closed |
| T-04-11 | T | Verdict ordering | medium | mitigate | Adjacent findings and concurrent opposite-result controls | closed |
| T-04-12 | R | Safety evidence | high | mitigate | Paired detector cases and parser/atomic-write regression suite | closed |
| T-04-SC | T | Existing lock | low | accept | Planned stdlib and lock constraint, with no manifest or lock diff | closed |

## Audit Trail

The locked suite passed all 564 tests, Ruff and strict mypy on `8f81490`. The scope covers the planned mitigations. Repository supply-chain scanning belongs to Phase 04.1.
