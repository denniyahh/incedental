---
phase: 02
review: 02-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "`--updates` and log reads are unbounded and block on a FIFO"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "A profile error (shared field label) is reported against the log file"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Near-miss labelled bullets are dropped silently, against D-19's \"nothing is silently dropped\""
  - id: WR-04
    severity: warning
    disposition: fixed
    title: "ATX headings, thematic breaks and block quotes are glued into the preceding field, which blocks apply-status on the entry"
  - id: WR-05
    severity: warning
    disposition: fixed
    title: "A profile field label containing `*` is accepted but can never match"
  - id: WR-06
    severity: warning
    disposition: fixed
    title: "A write that replaced the log exits 1 with empty stdout, the same as a write that changed nothing"
  - id: WR-07
    severity: warning
    disposition: open
    title: "Impossible-state guard: the `(root): could not be validated` backstop in `load_updates` cannot fire"
  - id: IN-01
    severity: info
    disposition: open
    title: "Parser depends on private names from `config`"
  - id: IN-02
    severity: info
    disposition: open
    title: "`new_status` accepts C0 control characters (NUL, ESC) and writes them into the log"
  - id: IN-03
    severity: info
    disposition: open
    title: "Indented (1-3 spaces) `## YYYY-MM-DD` headings silently merge into the previous entry"
  - id: IN-04
    severity: info
    disposition: open
    title: "Temp cleanup can replace the original exception"
  - id: IN-05
    severity: info
    disposition: open
    title: "Stale `ExitCode.VALIDATION` docstring; weak fsync assertion in one test"
open: 6
total: 12
recorded: 2026-12-06T18:54:23.096Z
---

# Phase 02: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | 02-REVIEW-FIX.md |
| WR-02 | warning | fixed | 02-REVIEW-FIX.md |
| WR-03 | warning | fixed | 02-REVIEW-FIX.md |
| WR-04 | warning | fixed | 02-REVIEW-FIX.md |
| WR-05 | warning | fixed | 02-REVIEW-FIX.md |
| WR-06 | warning | fixed | 02-REVIEW-FIX.md |
| WR-07 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
