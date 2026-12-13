---
phase: "07"
slug: sqlite-intake-and-duplicate-detection
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-13"
---

# Phase 07 — Security

| Boundary | Data crossing |
|---|---|
| CLI to local storage and output | Caller evidence, explicit publishable text, derived project provenance, and receipt fields |
| Database path to SQLite | Private database and journal files, schema metadata, and transactional observation writes |
| Local matching to receipt | Typed issue references, candidate evidence, version applicability, and guidance |
| Installed command to subprocesses | Local Git provenance commands and stdout/stderr |

## Threat Register

| Threat ID | Severity | Disposition | Verified mitigation | Status |
|---|---|---|---|---|
| T-07-01 | High | Mitigate | `intake.run_log` screens caller fields before database access and screens derived provenance and receipts separately. `test_log_screening_rejection_claims_no_key_and_never_echoes_value` tests rejected text, absent persistence, and corrected-key retry. | Closed |
| T-07-02 | High | Mitigate | `intake_match.resolve_match` applies independent reference and fingerprint evidence, applicability, and ambiguity rules. The matching tests cover conflicting references, stable candidate ordering, and rejected and permitted guidance. | Closed |
| T-07-03 | High | Mitigate | `intake_db` checks private database and sidecar metadata, migrates within a bounded immediate transaction, and rolls back failed writes. The database tests cover unsafe paths, active journals, interrupted writers, and failed and successful migration. | Closed |
| T-07-04 | High | Mitigate | The installed-wheel acceptance tests require an offline guard marker, run a prohibited-operation control, and inspect safe output and private rows on disposable data. | Closed |

## Accepted Risks Log

No accepted risks.

## Sign-Off

The Phase 07 ASVS Level 1 check matched all four planned threats to shipped controls and passing tests. Implementation commit `7ec11b3` includes the review corrections for reference consistency, revision applicability, derived-provenance screening before database creation, and the paired writer serialization control. Its full suite and installed-wheel acceptance passed. No threat at or above the high blocking threshold remains open in this register.

## Security Audit 2026-12-13

| Metric | Count |
|---|---|
| Threats found | 4 |
| Closed | 4 |
| Open | 0 |
