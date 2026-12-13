---
phase: 07
review: 07-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "Incomplete explicit references can attach despite contradictory identity"
  - id: CR-02
    severity: critical
    disposition: fixed
    title: "Version independence bypasses explicit revision conflicts"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "Complete revision-only failures can never create a canonical issue"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "Preliminary replay lookup creates a database before derived provenance is screened"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "The stale-read negative control does not exercise the production race"
open: 0
total: 5
recorded: 2026-12-13T16:23:30.717Z
---

# Phase 07: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | fixed | 07-REVIEW-FIX.md |
| CR-02 | critical | fixed | 07-REVIEW-FIX.md |
| WR-01 | warning | fixed | 07-REVIEW-FIX.md |
| WR-02 | warning | fixed | 07-REVIEW-FIX.md |
| WR-03 | warning | fixed | 07-REVIEW-FIX.md |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
