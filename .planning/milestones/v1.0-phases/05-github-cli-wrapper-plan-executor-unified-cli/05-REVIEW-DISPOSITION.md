---
phase: 05
review: 05-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "A profile status-field change redirects an approved write"
  - id: CR-02
    severity: critical
    disposition: fixed
    title: "The configured spelling of a private log path can escape the outbound guard"
  - id: CR-03
    severity: critical
    disposition: fixed
    title: "Related references can make a mirror match the wrong upstream issue"
  - id: CR-04
    severity: critical
    disposition: fixed
    title: "Unlaunchable arguments pass preview and leave unrecoverable post intents"
  - id: CR-05
    severity: critical
    disposition: fixed
    title: "A successful checkpoint can push the log beyond its own read limit"
  - id: CR-06
    severity: critical
    disposition: fixed
    title: "Recovery can confirm a remote effect without durably recording it"
  - id: CR-07
    severity: critical
    disposition: fixed
    title: "A retry can fail verification while its receipt says every cluster completed"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "An unlocked preflight can reject a concurrently completed copy of the same approval"
open: 0
total: 8
recorded: 2026-12-11T12:00:06.266Z
---

# Phase 05: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | fixed | 05-REVIEW-FIX.md |
| CR-02 | critical | fixed | 05-REVIEW-FIX.md |
| CR-03 | critical | fixed | 05-REVIEW-FIX.md |
| CR-04 | critical | fixed | 05-REVIEW-FIX.md |
| CR-05 | critical | fixed | 05-REVIEW-FIX.md |
| CR-06 | critical | fixed | 05-REVIEW-FIX.md |
| CR-07 | critical | fixed | 05-REVIEW-FIX.md |
| WR-01 | warning | fixed | 05-REVIEW-FIX.md |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
