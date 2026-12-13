---
phase: 07-sqlite-intake-and-duplicate-detection
plan: "03"
subsystem: sqlite-intake-resolution
tags: [sqlite, duplicate-detection, applicability, reconciliation, pii]
requires:
  - phase: 07-02
    provides: private SQLite v2 schema, writer serialization, and stable receipt replay
provides:
  - deterministic linked-reference and technical-fingerprint resolution
  - exact version/revision applicability with recorded independence
  - bounded privacy-safe reconciliation receipts with complete local evidence
  - separately scoped and screened recurrence guidance
affects: [07-04, 08-agent-lookup-and-upstream-decision-history]
actuals:
  tokens: 11847
  tasks: 1
  commits: 2
plan_head_before: 0ac042d31490a541c7637ea838307e9c3df9a4b2
plan_head_after: 91dee291dbdc9adce881c37e254573becd8c7984
tech-stack:
  added: []
  patterns: [pure-match-decision, current-evidence-reload, applicability-scoped-guidance]
key-files:
  created:
    - src/incedental/intake_match.py
    - tests/test_intake_matching.py
  modified:
    - src/incedental/intake_store.py
key-decisions:
  - "Resolve explicit references and fingerprints independently; any unresolved, nonunique, contradicted, or different strong fingerprint keeps the observation pending."
  - "Treat version and revision as separate exact dimensions, with only a recorded version-independent applicability row widening coverage."
  - "Expose at most five safe candidate summaries while retaining every plausible candidate and its reason codes in SQLite."
  - "Require a dependency version before creating a canonical issue, preserving the Plan 01 missing-version tracer even when a revision string is present."
  - "Scope guidance to its own applicability row and omit newly unsafe guidance without widening it from issue-level coverage."
patterns-established:
  - "Pure resolution returns one MatchDecision from independently evaluated reference and fingerprint candidates."
  - "Every recurrence reloads current issue, link, applicability, and guidance rows inside the active writer transaction."
  - "Pending receipts contain only stable issue IDs and safe reason codes; private evidence remains local."
requirements-completed: [DUP-01, DUP-02, DUP-03]
coverage:
  - id: D1
    description: Linked references and structured fingerprints attach only when unique, consistent, and currently applicable
    requirement: DUP-02
    verification:
      - kind: integration
        ref: tests/test_intake_matching.py#test_unique_linked_reference_with_covered_coordinates_recurs
        status: pass
      - kind: integration
        ref: tests/test_intake_matching.py#test_reference_and_fingerprint_use_the_same_applicability_matrix
        status: pass
    human_judgment: false
  - id: D2
    description: Ambiguous, conflicting, incomplete, and revoked evidence stays pending with bounded safe receipts and complete local proof
    requirement: DUP-03
    verification:
      - kind: integration
        ref: tests/test_intake_matching.py#test_reference_unknown_nonunique_and_conflicting_fingerprint_stay_pending
        status: pass
      - kind: integration
        ref: tests/test_intake_matching.py#test_six_strong_matches_are_capped_in_receipt_but_preserved_locally
        status: pass
      - kind: integration
        ref: tests/test_intake_matching.py#test_revoked_applicability_invalidates_cached_recurrence_and_guidance
        status: pass
    human_judgment: false
  - id: D3
    description: Distinct complete failures create canonical issues while confirmed recurrences receive only separately applicable screened guidance
    requirement: DUP-01
    verification:
      - kind: integration
        ref: tests/test_intake_matching.py#test_strong_identity_is_specific_and_incomplete_wording_never_attaches
        status: pass
      - kind: integration
        ref: tests/test_intake_matching.py#test_guidance_is_scoped_screened_and_replay_preserves_accepted_bytes
        status: pass
    human_judgment: false
duration: 31min
completed: 2026-12-13
status: complete
---

# Phase 07 Plan 03: Deterministic Intake Resolution Summary

**Typed references and exact technical fingerprints now reconcile only through current version applicability, preserving ambiguous evidence locally while exposing bounded safe receipts and separately screened guidance.**

## Performance

- **Duration:** 31 min
- **Started:** 2026-12-13T14:42:54Z
- **Completed:** 2026-12-13T15:14:22Z
- **Tasks:** 1
- **Files modified:** 3

## Accomplishments

- Added pure issue-candidate, applicability, and match-decision primitives with conservative target normalization, exact operation and structured diagnostic identity, and distinct version/revision dimensions.
- Reworked intake persistence to resolve links and fingerprints independently under the writer transaction, reload current evidence, retain all reconciliation candidates, and cap public candidates at five safe entries.
- Scoped recurrence guidance to its own applicability row, omitted guidance that fails current screening, and preserved exact stored receipt bytes for replay under original rules.
- Proved reference conflicts, applicability revocation, ambiguity removal, strong-plus-weak evidence, distinct failures, technical-code conflicts, and privacy-safe receipt ordering with a 36-test bounded gate.

## Task Commits

1. **Task 1 RED: intake matching and receipt matrix** — `d975d7e` (`test`)
2. **Task 1 GREEN: deterministic intake resolution** — `91dee29` (`feat`)

No REFACTOR commit was needed; Ruff format accepted the GREEN implementation unchanged.

## Files Created/Modified

- `src/incedental/intake_match.py` — pure repository/target normalization, applicability, technical identity, candidate ordering, and decision table.
- `src/incedental/intake_store.py` — transactional evidence loading, resolution, safe receipts, local proof retention, canonical issue creation, and scoped guidance.
- `tests/test_intake_matching.py` — linked-reference, applicability, ambiguity, privacy, guidance, replay, and exact-identity controls.

## TDD Gate Compliance

- **RED:** `test_unique_linked_reference_with_covered_coordinates_recurs` executed through pytest JUnit and failed on the planned `pending` versus `recurrence` assertion. `.gsd/tdd-evidence/07-03/red-task1.json` returned `RED_EVIDENCE_OK`; semantic inspection confirmed the target assertion executed with no collection, import, setup, teardown, or fixture fault.
- **GREEN:** the bounded plan gate passed with 36 tests. Signed GREEN commit `91dee29` descends from signed RED commit `d975d7e`.
- **REFACTOR:** none required; Ruff formatting already accepted the implementation.

## Verification

- Exact plan gate: **36 passed**, exit 0 in **53.51 seconds**, inside the 90-second bound.
- Matching matrix alone: **10 passed**, exit 0 in **4.07 seconds**.
- Ruff lint: **passed**. Ruff format check: **55 files already formatted**. Strict mypy: **no issues in 49 source files**.
- Signed commit checks: both RED and GREEN commits have valid ED25519 signatures, and Git ancestry proves RED precedes GREEN.
- Opt-in scanner skip probe: **4 skipped** in 0.08 seconds — two parameter cases require `INCEDENTAL_TEST_PIP_AUDIT=1`, and two Gitleaks controls require `INCEDENTAL_TEST_GITLEAKS=1`.
- Integrated suite at clean implementation HEAD `91dee29`: **exit 124 after the required 300-second bound**, reaching 39% with no failures printed before termination. The quiet output recorded two skips before timeout but did not identify them. A read-only diagnostic immediately afterward showed load averages **19.05 / 26.27 / 27.73**; this is correlation, not proof of the timeout cause. The full suite was intentionally not rerun. The parent executor confirmed this executor timeout is non-blocking, and the final post-merge integrated suite remains required.

## Decisions Made

- A unique explicit reference can supply missing technical identity, but it cannot override contradictory complete evidence or a strong fingerprint for another issue.
- A strong fingerprint is exact target, operation, diagnostic component and condition, with explicit differing codes disqualifying the match. Case, internal whitespace, paths, numbers, and technical codes remain significant.
- Exact issue coordinates cover only the same version/revision tuple. A separate applicability row covers a different tuple, and recorded independence is the only path for unknown coordinates.
- Applicable strong evidence attaches even when weak cached evidence exists. Multiple applicable strong candidates, revoked coverage, unresolved links, or uncovered coordinates stay pending.
- Stored guidance does not inherit broader issue coverage. Each guidance row must independently cover the submitted coordinates and pass current output screening.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test Bug] Preserved fingerprint evidence for an unresolved reference**
- **Found during:** Task 1 GREEN focused gate
- **Issue:** The initial test expected an unknown explicit reference to return no candidates even though two independently strong fingerprints existed, contradicting the plan's evidence-preservation rule.
- **Fix:** Corrected the assertion to require both safe fingerprint candidates while the result remains pending.
- **Files modified:** `tests/test_intake_matching.py`
- **Verification:** The reference-conflict test and 36-test bounded gate pass.
- **Committed in:** `91dee29`

**2. [Rule 3 - Blocking Test Variability] Removed unrelated Git discovery from matching fixtures**
- **Found during:** Task 1 GREEN bounded verification
- **Issue:** Repeated local Git probes made the focused gate exceed 90 seconds under host load even though Git provenance is outside the matching behavior under test.
- **Fix:** Cleared `PATH` only inside the matching test module so the fixtures exercise local SQLite resolution without subprocess latency. Production discovery and the Plan 01 Git controls remain unchanged.
- **Files modified:** `tests/test_intake_matching.py`
- **Verification:** The matching file completed in 4.07 seconds and the exact plan gate completed in 53.51 seconds.
- **Committed in:** `91dee29`

---

**Total deviations:** 1 test correction and 1 blocking test-fixture correction. **Impact on plan:** Both changes align verification with the approved matching boundary; no product scope or architecture changed.

## Issues Encountered

- The required integrated suite did not finish within 300 seconds. It reached 39%, printed no failures, and was not rerun. `.planning/WINDOWS.md` records the open `unrun-verify` defect for centralized closeout.
- Graphify's available repository graph was built at `fa4a39f`, not this branch's starting HEAD `0ac042d`; source reads were authoritative for this plan. The parent executor owns the post-source Graphify refresh.

## Known Stubs

None.

## User Setup Required

None — resolution uses only the existing local SQLite store and current screening profile.

## Next Phase Readiness

Plan 07-04 can exercise end-to-end acceptance against deterministic intake resolution. The final post-merge integrated suite is still required; the plan-specific gate and all static checks are green.

## Self-Check: PASSED

All three key files and this summary exist. Signed commits `d975d7e` and `91dee29` are ancestors of HEAD in RED-to-GREEN order. Evaluation scope resolved both task commits, and all three coverage entries passed the GSD coverage classifier. The 300-second integrated-suite timeout remains explicitly open for the required post-merge run.

---
*Phase: 07-sqlite-intake-and-duplicate-detection*
*Completed: 2026-12-13*
