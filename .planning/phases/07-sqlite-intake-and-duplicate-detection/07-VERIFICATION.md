---
phase: 07-sqlite-intake-and-duplicate-detection
verified: 2026-12-13T17:32:35Z
status: gaps_found
score: 3/4 roadmap truths verified
covered_files: [".planning/phases/07-sqlite-intake-and-duplicate-detection/07-01-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-01-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-02-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-02-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-03-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-03-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-04-PLAN.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-04-SUMMARY.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-CONTEXT.md",".planning/phases/07-sqlite-intake-and-duplicate-detection/07-REVIEW.md","README.md","pyproject.toml","src/incedental/cli.py","src/incedental/intake.py","src/incedental/intake_db.py","src/incedental/intake_match.py","src/incedental/intake_store.py","src/incedental/pii.py","tests/test_intake_acceptance.py","tests/test_intake_cli.py","tests/test_intake_db.py","tests/test_intake_matching.py"]
covered_digest: "v4:sha256:f91093a59e1baa20bfbf9127832d0f26241786ae9972d65aa6a08a700cff2af2"
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "Contradictory references remain pending and only confirmed matches receive guidance."
    status: failed
    reason: "Adding a second spelling of the same linked repository bypasses the contradiction check and returns guidance for a different target."
    artifacts:
      - path: src/incedental/intake_store.py
        issue: "The contradiction check counts matching link rows."
      - path: src/incedental/intake_match.py
        issue: "Resolution counts unique issue IDs instead."
    missing:
      - "Use the same unique issue identity for both checks."
      - "Test one versus two equivalent links for matching and conflicting evidence, assert durable association and guidance, and retain distinct-issue ambiguity."
  - truth: "Unresolved issue references produce a structured pending result."
    status: failed
    reason: "Malformed URL syntax passes field validation but causes an uncaught ValueError."
    artifacts:
      - path: src/incedental/intake_match.py
        issue: "normalize_repository calls urlsplit without handling invalid bracketed authorities."
    missing:
      - "Treat unparseable references as unresolved and exercise the CLI, persisted observation, and replay with malformed and valid references."
---

# Phase 07 SQLite intake and duplicate detection verification

Initial verification of working tree at `e440735`. Agents must receive durable local results without losing distinct observations or conflating uncertain matches. **Gaps found.** The two gaps both affect roadmap criterion 3. No prior overrides apply.

## Observable truths

| Roadmap criterion | Result | Evidence |
|---|---|---|
| 1. Named, unconfigured and unknown targets retain evidence and reliable provenance | Verified | The CLI replay test and installed acceptance cover structured input, explicit unknowns, persisted fields and stable receipts. Git enrichment follows the initial retry check. |
| 2. Concurrent recurrences preserve separate observations, exact replay and conflict handling | Verified | Independent processes retained both occurrences under one issue. Replay returns stored bytes and changed content conflicts. |
| 3. Guidance is specific to confirmed matches and ambiguity remains available for reconciliation | Failed | Duplicate repository spellings trigger a wrong attachment with guidance. A malformed reference can also exit without a receipt. |
| 4. IDs and private evidence survive upgrade and recovery with publication separate | Verified | Migration, rollback, killed-writer and installed acceptance tests cover real SQLite files and separate publishable rows. |

## Required artifacts, key links and data flow

GSD verified all nine artifact declarations and seven links across the four plans. The following behavior checks qualify those structural results.

- **07-01**. `cli.py:254` calls `intake.run_log`. Screening uses `pii.scan_strings` before persistence. A lookup by key compares the caller hash and returns stored receipt bytes. The fresh path enriches provenance and calls `submit_observation` inside a write transaction. Invalid, oversized and rejected fields leave the key available. Only explicit publishable text reaches the separate publication table.
- **07-02**. `intake_db.py` implements private opening, schema identification and transactional migration. The database tests exercise permission checks on active journals, refusal of unknown and newer stores without changing bytes, busy retry and interruption. The paired stale-selection control checks the race assertion.
- **07-03**. `intake_store.py:397–410` queries link and fingerprint candidates and calls `resolve_match`. Actual rows drive the receipt and guidance. The transaction stores observation, candidate rank and reason, and explicit publication text at lines 489–543. Matching tests exercise version applicability, wording alone, six local candidates with bounded output, safe guidance, pending IDs and replay. D-07, D-09 and D-12 fail for equivalent links. D-10 fails for malformed references.
- **07-04**. The README examples are submitted through the installed console by `tests/test_intake_acceptance.py`. The offline guard, disposable database assertions and executable examples cover the normal local path without GitHub, model calls or cutover. The acceptance matrix missed both cases below.

## Behavioral spot-checks

Four separate targeted pytest runs on the working tree passed with exit 0. Each used the project interpreter and `PYTHONPATH=$PWD/src`.

| Test | Observed |
|---|---|
| test_log_accepts_and_replays_observation | Passed |
| test_fresh_key_processes_serialize_matching_and_preserve_evidence | Passed |
| test_failed_v2_statement_rolls_back_v1_schema_and_data | Passed |
| test_six_strong_matches_are_capped_in_receipt_but_preserved_locally | Passed |

The orchestrator also ran 69 intake cases and three isolated wheel tests successfully. No shell probes or deferred human checks were declared. No disabled intake tests or unresolved debt markers surfaced. The passing examples do not establish correct handling of every reference.

### Counterexamples and anti-patterns

1. **Blocker CR-03**. Using the matching fixtures, seed issue `i` for `example-lib`, version 1.0.0, with applicable guidance and link `example/lib#17`. Submit a different target referring to that link. The first observation was pending with a null issue ID. Add a second link for the same issue and number using `https://github.com/example/lib.git`. Submit the same evidence with a fresh key. The second observation persisted issue ID `i` and the receipt returned recurrence with that issue's guidance. The guard at `intake_store.py:313` skips multiple rows while `intake_match.py:238` sees one ID.
2. **WR-04**. A fresh submission with repository `https://[` and issue 17 raised `ValueError: Invalid IPv6 URL` from `run_log`. No third observation existed after the call. This breaks the unresolved-reference contract.
3. **Warning WR-05**. Linux-specific expectations in `tests/test_intake_db.py:270–286,479–552` require platform-aware assertions. Native Darwin execution remains unverified.

### Decision coverage

The automated decision check returned “All trackable CONTEXT.md decisions are honored by shipped artifacts.” Direct evidence above contradicts that result for the indicated cases.

## Requirements coverage

| ID | Plans | Result |
|---|---|---|
| AGT-03 | 01, 04 | Satisfied for required fields, supplied evidence, optional profile and provenance. Malformed reference handling is tracked under DUP-02. |
| DUP-01 | 01–04 | Satisfied for distinct observations, replay and conflict checks in the working tree. |
| DUP-02 | 03, 04 | Blocked by inconsistent reference identity and parsing failure. |
| DUP-03 | 03, 04 | Blocked by incorrect attachment and guidance. |
| DB-01 | 01, 02, 04 | Satisfied for this phase's local store, migration, recovery and privacy scope. |

All five mapped IDs appear in the plans. No later milestone phase covers these intake defects. No operator decision is needed to reproduce them.

## Gaps summary

Track both reference defects and the portability warning in issue #37. Preserve the existing working-tree changes in `intake_match.py`, `intake_store.py`, `test_intake_cli.py` and `test_intake_matching.py`. The orchestrator's archived source controls failed revision-only recurrence and a supplied code with no stored code. Their passing results apply only to the working tree. Repeat verification after gap closure.
