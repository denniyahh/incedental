---
phase: 01
review: 01-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "argparse usage errors bypass `_escaped`, so argv can still forge diagnostic lines and send terminal escapes"
  - id: WR-02
    severity: warning
    disposition: open
    title: "`pii_patterns` that CPython flags as \"will change meaning\" are now accepted silently, so the PII gate's behaviour depends on the interpreter version"
  - id: IN-01
    severity: info
    disposition: open
    title: "Bidi and format characters (category Cf) are not escaped"
  - id: IN-02
    severity: info
    disposition: open
    title: "The escaping is ambiguous because the backslash itself is not escaped"
  - id: IN-03
    severity: info
    disposition: open
    title: "The validation backstop discards the cause, which hides internal bugs"
  - id: IN-04
    severity: info
    disposition: open
    title: "`issue_template` values starting with `~` are rejected with a message that does not fit them"
  - id: IN-05
    severity: info
    disposition: open
    title: "The missing-profile real-process test asserts only a non-zero exit"
  - id: CR-03
    severity: critical
    disposition: fixed
    title: "Dot-only paths escape profile validation"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Root home is treated as an empty home"
  - id: WR-04
    severity: warning
    disposition: open
    title: "A surrogate field label cannot match UTF-8 log text"
  - id: WR-05
    severity: warning
    disposition: open
    title: "A failed profile stream opens a descriptor that stays live"
  - id: CR-01
    severity: critical
    disposition: open
    title: "Deeply nested or oversized-integer JSON crashes the loader with a traceback (exit 1, not 2)"
  - id: CR-02
    severity: critical
    disposition: open
    title: "A `pii_patterns` entry with about 500 or more nested groups crashes the loader with a traceback"
open: 10
total: 13
recorded: 2026-12-09T19:58:30.985Z
---

# Phase 01: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | 01-REVIEW-FIX.md |
| WR-02 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |
| CR-03 | critical | fixed | 01-09-SUMMARY.md |
| WR-03 | warning | fixed | 01-09-SUMMARY.md |
| WR-04 | warning | open | - |
| WR-05 | warning | open | - |
| CR-01 | critical | open | - (not in the current review) |
| CR-02 | critical | open | - (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
