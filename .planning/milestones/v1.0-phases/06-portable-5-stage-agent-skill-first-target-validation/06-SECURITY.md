---
phase: "06"
slug: portable-5-stage-agent-skill-first-target-validation
status: verified
threats_open: 0
asvs_level: 1
register_authored_at_plan_time: true
created: "2026-12-11"
---

# Phase 06 — Security

## Trust Boundaries

| Boundary | Data crossing | Control |
|---|---|---|
| Local incident log → read-only verification workers | Screened public identifiers | Raw entries and machine paths remain in restricted local storage. |
| Local draft → GitHub | Screened public payload and destinations | The existing executor guards writes with a sealed selection, preview, and explicit write authorization. |
| Private validation scratch → tracked ledger | Aggregate evidence and public references | The ledger records the scan and preservation results. Scratch is removed. |

## Threat Register

| Threat ID | Severity | Mitigation evidence | Status |
|---|---|---|---|
| T-06-01 | high | Skill worker constraints and the prompt-like incident text control in `tests/test_skill_contract.py` | Closed |
| T-06-02 | high | Skill Stage 5 and fake-only state comparison in `test_write_boundary_control_mutates_fake_state_only` | Closed |
| T-06-03 | high | Loader-backed neutral profile and path, repository, pattern and credential-shaped mutation controls | Closed |
| T-06-04 | high | `test_pinned_oid_survives_checkout_drift` and isolated freshness failures | Closed |
| T-06-05 | high | Complete read allowlist tests reject write-shaped and incomplete commands | Closed |
| T-06-06 | high | `test_pii_blocks_presentation_and_executor_without_echo` and actual nonempty payload scan | Closed |
| T-06-07 | high | Approval drift and failed mirror discovery controls preserve fake remote state | Closed |
| T-06-08 | high | Sanitized live ledger and report rejection controls for planted private material | Closed |
| T-06-09 | high | Live command ledger records zero mutation-shaped commands and equal before/after log bytes | Closed |
| T-06-10 | high | Disposable checkout and public revision equality verified before and after the live run | Closed |
| T-06-11 | high | Missing proof yields a rejected PASS report. The live validation result and write disposition have separate fields. | Closed |
| T-06-SC | low | Phase adds no packages or lockfile changes. It uses existing locked tools. | Recorded planning disposition |

The planned supply-chain disposition is limited to the phase's unchanged dependency set. No additional risk acceptance was requested or applied.

## Security Audit Trail

L1 artifact verification covered all eleven high-severity entries in the planned register. The phase introduces agent instructions, an example profile and offline tests. The production write boundary is the existing executor. Live validation exercised GET-only access and local payload preparation.
