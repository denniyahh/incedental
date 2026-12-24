---
phase: 09
review: 09-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "Normal `ensure-issue` blocks sealed recovery and confirmed effects after grant loss"
  - id: CR-02
    severity: critical
    disposition: fixed
    title: "Outbound factual claims are never compared with trusted verification facts"
  - id: CR-03
    severity: critical
    disposition: fixed
    title: "Failed verification abandonment is rolled back with the error"
  - id: CR-04
    severity: critical
    disposition: fixed
    title: "Reusing one remote issue for two local issues silently loses the second audit record"
  - id: CR-05
    severity: critical
    disposition: fixed
    title: "Attribution fields outside the configured Markdown section can authorize remediation"
  - id: CR-06
    severity: critical
    disposition: fixed
    title: "Applicable released-fix policy is ignored when the candidate is a closed issue"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "Installed-effect tests do not enforce the executable they claim to allow"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "Generality without instantiation — `TrustedVerifier.preflight` is a public but ignored seam"
open: 0
total: 8
recorded: 2026-12-24T18:33:03.944Z
---

# Phase 09: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | fixed | 09-REVIEW-FIX.md |
| CR-02 | critical | fixed | 09-REVIEW-FIX.md |
| CR-03 | critical | fixed | 09-REVIEW-FIX.md |
| CR-04 | critical | fixed | 09-REVIEW-FIX.md |
| CR-05 | critical | fixed | 09-REVIEW-FIX.md |
| CR-06 | critical | fixed | 09-REVIEW-FIX.md |
| WR-01 | warning | fixed | 09-REVIEW-FIX.md |
| WR-02 | warning | fixed | 09-REVIEW-FIX.md |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
