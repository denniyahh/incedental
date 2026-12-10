---
phase: 03
review: 03-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "Worktree suffix removal truncates artifact names containing “in”"
  - id: CR-02
    severity: critical
    disposition: fixed
    title: "Quoted relative checkout paths supply false recurrence evidence"
  - id: CR-03
    severity: critical
    disposition: fixed
    title: "Markdown code spans break equivalent Artifact fields"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "The configured-input test misses reads through builtins.open"
open: 0
total: 4
recorded: 2026-12-10T00:17:13.568Z
---

# Phase 03: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | fixed | 03-REVIEW-FIX.md (not in the current review) |
| CR-02 | critical | fixed | 03-REVIEW-FIX.md (not in the current review) |
| CR-03 | critical | fixed | 03-REVIEW-FIX.md (not in the current review) |
| WR-01 | warning | fixed | 03-REVIEW-FIX.md (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
