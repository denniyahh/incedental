---
phase: 01
review: 01-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: open
    title: "Deeply nested or oversized-integer JSON crashes the loader with a traceback (exit 1, not 2)"
  - id: CR-02
    severity: critical
    disposition: open
    title: "A `pii_patterns` entry with about 500 or more nested groups crashes the loader with a traceback"
  - id: WR-01
    severity: warning
    disposition: open
    title: "Profile keys are echoed to stderr unescaped, so they can forge diagnostic lines or inject terminal escapes"
  - id: WR-02
    severity: warning
    disposition: open
    title: "`base_ref` is not format-checked, so an option-like value reaches later `git` invocations"
  - id: IN-01
    severity: info
    disposition: open
    title: "`issue_template` containment is lexical only, so a symlink inside the checkout can escape it"
  - id: IN-02
    severity: info
    disposition: open
    title: "A `FutureWarning` from `re.compile` writes an unformatted line to stderr"
  - id: IN-03
    severity: info
    disposition: open
    title: "A NUL byte in `log_path` or `local_checkout` is accepted"
  - id: IN-04
    severity: info
    disposition: open
    title: "`Profile` is a frozen dataclass but `hash()` raises `TypeError`"
  - id: IN-05
    severity: info
    disposition: open
    title: "`Profile` construction is not type-checked; `json.loads` returns `Any`"
open: 9
total: 9
recorded: 2026-12-04T23:34:55.622Z
---

# Phase 01: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | open | - |
| CR-02 | critical | open | - |
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
