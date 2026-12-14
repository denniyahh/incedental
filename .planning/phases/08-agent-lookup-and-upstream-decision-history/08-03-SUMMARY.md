---
phase: 08-agent-lookup-and-upstream-decision-history
plan: "03"
subsystem: policy
tags: [sqlite, lookup, decision-history, applicability, tdd]

requires:
  - phase: 08-02
    provides: append-only sourced decision events, immutable scope snapshots, and live binding revocation
provides:
  - bounded stable-cursor decision timeline paging across complete issue history
  - deterministic conflict-preserving policy and structured material-change evaluation
  - confirmed lookup enrichment with independently scoped decisions, fixes, and guidance
affects: [08-04, 08-05, 08-06, phase-10-reconciliation]

actuals:
  tokens: 12521
  tasks: 1
  commits: 2
plan_head_before: 213e55dccf79342894e63fa5daa4a7e62b67056a
plan_head_after: 2a0684972202c7f8fbc70084be96ebe140aeca25
commits: 2

tech-stack:
  added: []
  patterns:
    - issue-scoped SQLite keyset pages capped at 32 events
    - pure iterable timeline fold with explicit authority and live binding inputs
    - confirmed-only lookup policy enrichment

key-files:
  created: []
  modified:
    - src/incedental/decisions.py
    - src/incedental/intake_match.py
    - src/incedental/lookup.py
    - tests/test_decisions.py
    - tests/test_lookup.py

key-decisions:
  - "A scope constrains only recorded dimensions: recorded versions and revisions require exact matches, safe extra coordinates are allowed, and an unconstrained row requires explicit version independence."
  - "Explicit applicable supersession relationships retire linked statements from the active set without deleting history; compatible statements use the greatest append sequence for the displayed summary."
  - "Phase 08 lookup uses the strict policy scope predicate before confirmation while Phase 07 intake retains its established version_applies association contract."

patterns-established:
  - "Independent authority: decision disposition, fix coordinates, and guidance each retain their own live scope eligibility."
  - "Conflict preservation: incompatible active response categories withhold suppression and emit stable sourced summaries."

requirements-completed: [AGT-02, HIS-02, HIS-03]

coverage:
  - id: D1
    description: "Complete applicable decision timelines fold into deterministic current policy while preserving conflicts and retired history."
    requirement: HIS-02
    verification:
      - kind: unit
        ref: "tests/test_decisions.py#test_conflicting_sourced_decisions_disable_suppression"
        status: pass
      - kind: integration
        ref: "tests/test_decisions.py#test_policy_folds_bounded_timeline_pages_without_missing_conflict"
        status: pass
    human_judgment: false
  - id: D2
    description: "Material changes use structured applicability, technical failure, regression, and sourced-guidance reason codes; prose alone is equivalent."
    requirement: HIS-03
    verification:
      - kind: unit
        ref: "tests/test_decisions.py#test_material_change_matrix_is_structured"
        status: pass
    human_judgment: false
  - id: D3
    description: "Confirmed lookup matches receive screened live policy while candidates and revoked scopes receive no stale authority."
    requirement: AGT-02
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_check_resolves_version_only_before_confirmation"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_check_revoked_scope_loses_authority"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-12-14
status: complete
---

# Phase 08 Plan 03: Shared Decision Policy Summary

**Conflict-preserving sourced policy with 32-row timeline paging, exact scope authority, structured material-change reasons, and confirmed-only lookup enrichment**

## Performance

- **Duration:** 12 min
- **Started:** 2026-12-14T18:16:07Z
- **Completed:** 2026-12-14T18:28:21Z
- **Tasks:** 1
- **Files modified:** 5

## Accomplishments

- Added stable issue-scoped decision paging and full-timeline iteration that remains empty on v1/v2 stores rather than querying absent schema.
- Added a pure policy fold that preserves incompatible sourced statements, retires only explicitly linked statements, and keeps disposition, fixed coordinates, and live guidance independent.
- Added structured material-change classification and enriched only confirmed lookup matches after strict per-row scope applicability and output screening.

## Task Commits

The TDD task was committed atomically:

1. **RED: Add failing policy evaluation controls** - `100b29c` (test)
2. **GREEN: Derive conflict-preserving issue policy** - `2a06849` (feat)

## Files Created/Modified

- `src/incedental/decisions.py` - Decision pages, live scope snapshots, pure policy evaluation, conflict summaries, fix actions, and structured material-change classification.
- `src/incedental/intake_match.py` - Shared exact constrained-dimension `scope_applies` predicate.
- `src/incedental/lookup.py` - Strict pre-confirmation scope adapter and confirmed-only screened policy output.
- `tests/test_decisions.py` - Conflict, resolution, paging, fixed-release, screening, scope, legacy, and material-change controls.
- `tests/test_lookup.py` - Version-only, revision-pinned, ambiguity, and revoked-binding lookup controls.

## Decisions Made

- A recorded scope constrains only dimensions it actually records. Extra supplied dimensions do not invalidate version-only authority, but a recorded revision is always mandatory and exact.
- An applicable sourced change retires only explicitly linked prior events. Retired events remain in the timeline, and an unrelated later event cannot resolve a conflict.
- Lookup confirmation uses the new strict policy predicate; Phase 07 intake association keeps its existing predicate until Plan 08-04 deliberately integrates policy receipts.

## TDD Gate Compliance

- **RED:** `100b29c` added all named policy and lookup controls before production changes. The classifier returned `RED_EVIDENCE_OK` for `tests.test_decisions#test_conflicting_sourced_decisions_disable_suppression` after collection and fixtures succeeded and the target failed its planned assertion because the policy API was absent.
- **Semantic assessment:** Valid intentional RED. The target executed and failed on the missing planned behavior, not on collection, imports, fixtures, or unrelated tests.
- **GREEN:** `2a06849` implemented the shared scope, timeline, evaluator, material-change, and lookup contracts after the RED commit.
- **Verification:** 63 planned tests passed; repository-wide Ruff lint, Ruff format check, and strict mypy passed. No refactor commit was needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected the paging control to require the newest compatible conflict representative**
- **Found during:** Task 1 GREEN verification
- **Issue:** The initial test expected the earliest suppressing event even though the plan requires the greatest append sequence among equally applicable compatible statements.
- **Fix:** Kept every event in the timeline while asserting the newest compatible sourced summary and the later-page incompatible fix summary.
- **Files modified:** `tests/test_decisions.py`
- **Verification:** The 33-event paging test passes and still proves the later-page conflict removes suppression.
- **Committed in:** `2a06849`

---

**Total deviations:** 1 auto-fixed bug
**Impact on plan:** The correction aligned the test with the locked deterministic-summary rule; no scope was added.

## Issues Encountered

- The sandbox could see but not connect to the existing SSH signing agent. Both task commits were completed through the authorized host socket, and `git log --show-signature` verified each signature.
- Graphify's semantic backend was intentionally disabled for the required current-branch refresh. `GRAPHIFY_BACKEND=none graphify . --update --no-viz` re-extracted the changed code and wrote a 4,297-node / 9,312-edge graph.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 08-04 can reuse `evaluate_decision_policy` and `classify_material_change` for immutable intake receipt snapshots and pending reassessment.
- Plans 08-05 and 08-06 can reuse bounded timeline paging and the same live scope predicate for inspection and briefing.
- No blockers remain.

## Self-Check: PASSED

- All five plan-owned source/test files and this summary exist.
- RED `100b29c` and GREEN `2a06849` are ancestors of the current HEAD in the required order.
- Evaluation scope resolved both plan commits, and coverage classification accepted all three deliverables as fully automated and passing.

---
*Phase: 08-agent-lookup-and-upstream-decision-history*
*Completed: 2026-12-14*
