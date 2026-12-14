---
phase: 08
review: 08-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: open
    title: "Unrelated cached rows disable every otherwise exact lookup after the global limit"
  - id: CR-02
    severity: critical
    disposition: open
    title: "Link bounding before repository filtering turns an exact issue reference into `no_match`"
  - id: WR-01
    severity: warning
    disposition: open
    title: "Candidate output marks supplied-but-conflicting coordinates as matched"
  - id: WR-02
    severity: warning
    disposition: open
    title: "Explicit-unknown observations disappear from collections and render as target `\"None\"`"
  - id: WR-03
    severity: warning
    disposition: open
    title: "The target filter applies Python package normalization to every ecosystem"
  - id: WR-04
    severity: warning
    disposition: open
    title: "An exactly full issue page falsely reports more results when no observations match"
open: 6
total: 6
recorded: 2026-12-14T20:07:24.942Z
---

# Phase 08: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | open | - |
| CR-02 | critical | open | - |
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| WR-03 | warning | open | - |
| WR-04 | warning | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
