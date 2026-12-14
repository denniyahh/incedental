---
phase: 08-agent-lookup-and-upstream-decision-history
plan: "05"
subsystem: lookup-inspection
tags: [sqlite, cli, search, decision-history, privacy, tdd]

requires:
  - phase: 08-03
    provides: conflict-preserving decision policy and bounded timeline paging
  - phase: 08-04
    provides: typed immutable schema-1/schema-2 intake receipt parsing
provides:
  - bounded deterministic issue and observation list/search by project or normalized target
  - safe stable-ID inspection for issues, observations, and decisions
  - generation-frozen attributed decision pages with accepted/current policy separation
affects: [08-06, 08-07, phase-10-reconciliation]

actuals:
  tokens: 12420
  tasks: 1
  commits: 2
plan_head_before: 3938932910ed063b75070128c54e9b377458b7da
plan_head_after: e3c6550e4f2d8573ebee95fa2cc1b3e5947a6054
commits: 2

tech-stack:
  added: []
  patterns:
    - fixed allowlist parameterized SQLite projection with literal LIKE escaping
    - versioned opaque cursors carrying issue identity, append generation, and chronological keyset
    - immutable receipt parsing alongside independently derived live policy

key-files:
  created:
    - tests/test_lookup_cli.py
  modified:
    - src/incedental/lookup.py
    - src/incedental/cli.py

key-decisions:
  - "Search projects only stable displayed IDs and screened target coordinates; caller JSON, diagnostic prose, titles, reproduction, rationale, and receipt bytes never enter its predicate."
  - "Issue history cursors bind the issue ID and maximum append sequence to the last chronological tuple so a backdated later append cannot enter an in-flight traversal."
  - "Observation inspection treats the parsed stored receipt as accepted_result and evaluates current_policy from the live decision snapshot without rewriting or collapsing either view."

patterns-established:
  - "Safe inspection: JSON and human formats are generated from the same screened typed document."
  - "Capability-aware legacy reads: absent v2/v3 tables yield omitted fields and empty history rather than probes or migration."

requirements-completed: [AGT-04, HIS-01, HIS-02]

coverage:
  - id: D1
    description: "Operators can list and literally search bounded issue/observation records by stable ID, project, and target without discovering private evidence."
    requirement: AGT-04
    verification:
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_lookup_cli_json_human_list_search_show"
        status: pass
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_search_treats_percent_underscore_and_backslash_literally"
        status: pass
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_search_cannot_discover_private_only_matches"
        status: pass
    human_judgment: false
  - id: D2
    description: "Stable issue inspection pages complete attributed conflict-preserving history exactly once while a generation cursor excludes later backdated appends."
    requirement: HIS-01
    verification:
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_show_timeline_pages_preserve_attribution_and_all_conflicts"
        status: pass
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_timeline_cursor_freezes_generation_for_backdated_append"
        status: pass
    human_judgment: false
  - id: D3
    description: "Inspection separates immutable accepted results from live disposition, applicability, fix, and guidance after later decisions or scope revocation."
    requirement: HIS-02
    verification:
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_show_separates_accepted_result_from_current_policy"
        status: pass
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_show_revoked_scope_preserves_accepted_result"
        status: pass
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_show_legacy_capabilities_and_safe_invalid_values"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-12-14
status: complete
---

# Phase 08 Plan 05: Safe Local Record Inspection Summary

**Bounded profile-optional list/search/show commands now expose stable local history with literal safe filters, frozen attributed decision pages, and immutable accepted results beside live policy**

## Performance

- **Duration:** 12 min
- **Started:** 2026-12-14T18:49:38Z
- **Completed:** 2026-12-14T19:02:19Z
- **Tasks:** 1
- **Files modified:** 3

## Accomplishments

- Added deterministic issue/observation list and literal search with exact project and normalized target filters, hard 1–32 limits, and projections that exclude all private evidence.
- Added safe stable-ID show for issues, observations, and decisions with version-aware legacy capabilities and opaque generation-frozen decision cursors.
- Preserved immutable parsed acceptance receipts while independently deriving current live policy, including revoked scope and retained attributed history.

## Task Commits

The TDD task was committed atomically:

1. **RED: Add failing lookup inspection controls** - `942b322` (test)
2. **GREEN: Add safe local record inspection** - `e3c6550` (feat)

## Files Created/Modified

- `tests/test_lookup_cli.py` - JSON/human parity, literal wildcard controls, private-only search rejection, frozen paging, legacy/error, accepted/current, and revocation tests.
- `src/incedental/lookup.py` - Typed bounded collections, literal SQL predicates, safe projections, receipt inspection, policy derivation, and versioned cursors.
- `src/incedental/cli.py` - Profile-optional list/search/show parsing, validation, JSON output, and escaped human rendering.

## Decisions Made

- Search uses only stable displayed IDs and screened target coordinates, never private caller or receipt content.
- A history cursor binds the issue, append generation, and chronological keyset; later backdated events appear only in a fresh traversal.
- Accepted receipt state and current policy remain independent named fields so revocation or newer decisions cannot rewrite historical acceptance.

## TDD Gate Compliance

- **RED:** `942b322` added all nine named inspection controls before production edits. The classifier returned `RED_EVIDENCE_OK` for `tests.test_lookup_cli#test_lookup_cli_json_human_list_search_show` after successful collection and fixture setup because the planned API was absent.
- **Semantic assessment:** Valid intentional RED. The target executed and failed on the planned missing list/search/show surface, not on collection, imports, syntax, or fixture setup.
- **GREEN:** `e3c6550` implemented the bounded queries, safe show model, cursor generation, and CLI renderers after the RED commit.
- **REFACTOR:** No separate refactor commit was needed; Ruff format reported all files already formatted after the minimal implementation stabilized.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected new fixture column counts and revoked-policy expectation**
- **Found during:** Task 1 GREEN verification
- **Issue:** Initial RED fixtures supplied one fewer SQL placeholder than their schema rows, and the revocation control expected no current object even though retained history correctly evaluates to a non-applicable lead.
- **Fix:** Matched fixture placeholders to the immutable schema and asserted that current policy is non-applicable and has no guidance while accepted_result remains unchanged.
- **Files modified:** `tests/test_lookup_cli.py`
- **Verification:** All 9 plan-owned tests and the 98-test bounded command pass.
- **Committed in:** `e3c6550`

**2. [Rule 1 - Bug] Made decision-ID show independent of the first 32-event page**
- **Found during:** Task 1 pre-commit review
- **Issue:** An initial decision-ID projection searched only one maximum-sized page, so an older or later stable decision ID could be missed on histories longer than 32 events.
- **Fix:** Resolve the exact decision through the complete bounded timeline iterator while keeping issue history output paged.
- **Files modified:** `src/incedental/lookup.py`
- **Verification:** The 35-event history control and bounded command pass; strict mypy and Ruff pass.
- **Committed in:** `e3c6550`

---

**Total deviations:** 2 auto-fixed bugs.
**Impact on plan:** Both fixes were required for correct schema fixtures and complete stable-ID inspection; no scope was added.

## Issues Encountered

- The sandboxed first RED commit attempt could not create a uv cache temporary file. Re-running the normal hooks with the authorized host cache and signer completed the signed commit; no hook was bypassed.
- Graphify semantic extraction remains intentionally disabled because the configured semantic backend is unavailable. `GRAPHIFY_BACKEND=none graphify . --update --no-viz` refreshed the current branch AST to 4,407 nodes and 9,702 edges.

## Verification

- Bounded plan command: 98 passed in 11.85s (`tests/test_lookup_cli.py`, `tests/test_cli.py`, `tests/test_lookup.py`).
- Literal negative controls cover `%`, `_`, and backslash; private-only text returns no match; output limits are 1–32; frozen and fresh cursor traversals differ exactly on the later backdated event.
- Static gates: Ruff lint passed, all 61 files formatted, and strict mypy passed across 55 source files.
- Full repository suite intentionally remains deferred to the end-of-phase gate per the Phase 08 handoff.

## Known Stubs

None. The modified-file scan found no placeholders, TODO/FIXME markers, skipped tests, or missing data wiring.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 08-06 can reuse `list_records`, `search_records`, and `show_record` plus the same safe collection model for bounded briefing output.
- Plan 08-07 can exercise the installed JSON/human command contract without direct SQLite access.
- No blockers remain.

## Self-Check: PASSED

- All three plan-owned source/test files and this summary exist.
- RED `942b322` and GREEN `e3c6550` are signed ancestors of the current HEAD in the required order.
- Coverage classification accepted all three deliverables as fully automated and passing.

---
*Phase: 08-agent-lookup-and-upstream-decision-history*
*Completed: 2026-12-14*
