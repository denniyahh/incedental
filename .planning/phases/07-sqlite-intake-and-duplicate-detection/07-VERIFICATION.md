---
phase: 07-sqlite-intake-and-duplicate-detection
verified: 2026-12-15T11:21:29Z
status: passed
score: 4/4 roadmap truths verified
covered_files: [".planning/phases/07-sqlite-intake-and-duplicate-detection/07-01-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-01-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-02-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-02-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-03-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-03-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-04-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-04-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-CONTEXT.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-REVIEW.md","README.md","pyproject.toml","src/incedental/cli.py","src/incedental/intake.py","src/incedental/intake_db.py","src/incedental/intake_match.py","src/incedental/intake_store.py","src/incedental/pii.py","tests/test_intake_acceptance.py","tests/test_intake_cli.py","tests/test_intake_db.py","tests/test_intake_matching.py"]
covered_digest: "v4:sha256:651939fdd1b90f733aa14f0bd496a7292f8c35af455f367b262d77dfdcfd4522"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 3/4
  gaps_closed:
    - "Equivalent repository spellings cannot bypass contradiction checks."
    - "Malformed repository references produce persistent pending receipts."
  gaps_remaining: []
  regressions: []
---

# Phase 07 — SQLite intake and duplicate detection

Reverified on clean `4cf977d`, including implementation `8235688`. The earlier report at `764a45a` recorded two failed behaviors under criterion 3. No operator overrides were applied.

## Observable truths and requirements

| Criterion | Requirements | Evidence |
|---|---|---|
| 1. Structured local intake preserves supplied evidence and reliable provenance | AGT-03 | The CLI accepts named, unconfigured and explicit unknown targets. Replay and Git identity tests cover stored fields, provenance screening and exact receipts. |
| 2. Concurrent occurrences survive while replay stays idempotent | DUP-01 | Independent writers retain two observations on one issue. The stale-selection control fails the same assertion. Existing-key tests reject changed content before Git discovery. |
| 3. Only confirmed, applicable matches receive guidance | DUP-02, DUP-03 | The link matrix checks durable association, guidance and candidate IDs. Version, revision, optional code, conflicting fingerprints, cached matches and bounded candidate tests exercise the remaining resolution paths. |
| 4. Durable IDs, private evidence and recovery | DB-01 | SQLite tests exercise v1 upgrades, rollback, killed writers and private journal modes. Installed acceptance reopens the store and checks separate publishable content. |

## Reproductions and fixed behavior

Against archived parent `764a45a`, six of eleven focused cases failed. The same cases passed with the fix.

- CR-03. A conflicting target remained pending with one link and incorrectly recurred after adding an equivalent URL. The storage query now deduplicates normalized links by issue ID before contradiction checks. Matching evidence receives the same guidance with either spelling. Conflicting evidence persists a null issue association. Two distinct IDs retain both candidates without guidance.
- WR-04. An unmatched bracket raised ValueError, an invalid port matched and a valid clone URL with a trailing slash failed to match. The CLI now returns unresolved_reference for both malformed URLs even with a strong fingerprint. SQLite retains a single unassociated observation for the key and replays its exact bytes. The valid control recurs.
- Revision-only observations with different keys now recur on the same revision. An absent stored code no longer conflicts with a supplied code. Differing supplied and stored codes still block attachment.
- WR-05. The old Linux assertion failed under simulated Darwin. On native Darwin, all six selected default location and override cases passed from the implementation archive. The Linux suite also exercises both platform branches.

## Wiring and independent checks

GSD verified all four plans and summaries, nine declared artifacts and seven links. All 16 tracked decisions were found and the TDD gate reported no violations across three plans. The CLI routes through run_log to screened intake, replay lookup and transactional submission. The store passes unique reference candidates and fingerprint evidence to resolve_match, persists candidates and screens applicable guidance. The installed wheel passed all three offline acceptance tests, including the forbidden-command control and executable README examples.

The fingerprint covers the phase plans, summaries, context, review, implementation, supporting files and intake tests. The validation audit is separate from these inputs.

## Repository checks

Linux passed 940 tests and 51 subtests with four opt-in scanner skips. Ruff lint and formatting and mypy passed. The outer timeout was extended after a 300-second run expired. Eight subprocess deadline failures and a quota error passed on focused retry. A separate run placed temporary files inside Git, invalidating the no-checkout control. The passing run used an isolated directory outside Git.

Darwin passed 935 tests and 51 subtests with eight skips. Its one failure, the profile memory-limit callback, reproduced on the pre-fix parent and is tracked separately in #38. All intake tests passed on both systems.

## Shared intake verification after Phase 08

Verified on `ba11b90` with the Phase 08 decision-scope fixes. The Linux full suite passed 1,048 tests and 51 subtests, with two opt-in live advisory checks skipped. The saved JUnit report records 99 passes across intake CLI, matching, database and installed acceptance tests. The run covers structured input and provenance, concurrent intake and replay, confirmed association and scoped guidance, and SQLite durability and offline installed behavior. Ruff and strict mypy passed. The earlier Darwin results above cover the Phase 07 baseline.
