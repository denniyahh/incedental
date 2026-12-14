---
phase: 08-agent-lookup-and-upstream-decision-history
plan: "01"
subsystem: local-lookup
tags: [sqlite, cli, read-only, matching, tdd]

requires:
  - phase: 07-sqlite-intake-and-duplicate-detection
    provides: stable issue identity, private versioned SQLite storage, and conservative matching
provides:
  - engine-enforced read-only SQLite snapshot with rollback-header preflight
  - shared bounded issue selector for intake and lookup
  - profile-optional check command with four explicit result states
affects: [08-02, 08-03, 08-05, 08-06, 08-07]

actuals:
  tokens: 15410
  tasks: 1
  commits: 2
plan_head_before: f73c251c6740639a48dd240e3b52939123e82aab
plan_head_after: 233ecd185e61d5135a076285c530544f1ca5fce1

tech-stack:
  added: []
  patterns:
    - rollback-header preflight before SQLite connection
    - mode=ro plus checked query_only read barrier
    - bounded selector overflow remains non-actionable

key-files:
  created:
    - src/incedental/lookup.py
    - tests/test_lookup.py
  modified:
    - src/incedental/intake_db.py
    - src/incedental/intake_store.py
    - src/incedental/cli.py

key-decisions:
  - "Only verified private v1/v2 rollback-journal stores may enter the lookup snapshot; lookup never initializes or migrates a store."
  - "Any 32-row source overflow forces a guidance-free candidates result rather than confirming a match or reporting no_match."

patterns-established:
  - "Read-only lookup: preflight file identity and rollback header, open mode=ro, verify query_only, then query inside one explicit snapshot."
  - "Candidate authority: present at most five safe candidates while retaining overflow as an explicit has_more signal."

requirements-completed: ["AGT-02", "AGT-04", "AGT-05"]

coverage:
  - id: D1
    description: "An agent can check one dependency and concrete clue and receive a stable confirmed issue ID, match evidence, and local next action."
    requirement: AGT-02
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_check_confirmed_match_is_read_only"
        status: pass
    human_judgment: false
  - id: D2
    description: "Uncertain evidence returns at most five deterministic candidates without issue guidance or suppression authority."
    requirement: AGT-04
    verification:
      - kind: unit
        ref: "tests/test_lookup.py#test_check_candidates_withhold_issue_guidance"
        status: pass
      - kind: unit
        ref: "tests/test_lookup.py#test_check_overflow_never_confirms_or_reports_no_match"
        status: pass
    human_judgment: false
  - id: D3
    description: "No-match is successful and distinct from a visible nonzero unavailable result in JSON and human output."
    requirement: AGT-05
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_check_distinguishes_no_match_from_unavailable"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_check_code_only_and_validation_streams"
        status: pass
    human_judgment: false
  - id: D4
    description: "Lookup is engine-enforced read-only and creates no schema, issue, observation, journal, WAL, or SHM state."
    requirement: AGT-05
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_readonly_barriers_are_independently_causal"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_rollback_snapshot_control_is_causal_without_sleeps"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_wal_and_unrecognized_headers_refuse_before_connect"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-12-14
status: complete
---

# Phase 08 Plan 01: Read-Only Issue Check Tracer Summary

**Bounded local dependency lookup now shares Phase 07 matching while proving an engine-enforced, mutation-free rollback-journal snapshot.**

## Performance

- **Duration:** 20 min
- **Started:** 2026-12-14T17:24:37Z
- **Completed:** 2026-12-14T17:44:11Z
- **Tasks:** 1
- **Files modified:** 5

## Accomplishments

- Added a profile-optional `check` command with strict bounded input and explicit `match`, `candidates`, `no_match`, and `unavailable` results.
- Added pre-connect private-file, header, WAL/SHM, and path-identity checks followed by independent `mode=ro` and verified `query_only` barriers inside one read snapshot.
- Reused one bounded selector for lookup and exhaustive intake, preserving Phase 07 receipt behavior while preventing overflow or ambiguous evidence from gaining guidance authority.

## Task Commits

1. **RED: Add failing read-only lookup controls** — `d1998e0` (test)
2. **GREEN: Add bounded read-only issue lookup** — `233ecd1` (feat)

## TDD Gate Compliance

- **RED:** `RED_EVIDENCE_OK` for `test_check_confirmed_match_is_read_only`; the target executed and failed on the planned missing `open_readonly_intake_db` assertion, with collection and fixtures successful.
- **GREEN:** The committed-tree tracer command passed 59 tests after `233ecd1`.
- **REFACTOR:** No separate refactor commit was needed; formatting and strict typing passed without behavioral cleanup.

## Files Created/Modified

- `src/incedental/lookup.py` — strict request parsing, bounded lookup service, safe typed results, and unavailable mapping.
- `src/incedental/intake_db.py` — verified rollback-format read-only opener and failed-COMMIT rollback.
- `src/incedental/intake_store.py` — shared bounded/exhaustive match selection and overflow tracking.
- `src/incedental/cli.py` — profile-optional `check` dispatch plus JSON/human rendering and safe stream status.
- `tests/test_lookup.py` — named mutation, snapshot, overflow, compatibility, validation, and output controls.

## Decisions Made

- Treat bounded-source overflow as incomplete evidence even when the visible prefix contains a unique match or no candidate.
- Keep schema capability detection on the verified connection so v1 reads use issue coordinates without querying unavailable v2 tables.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Preserved the stale-selection failing control after selector extraction**
- **Found during:** Task 1 GREEN regression run
- **Issue:** The existing subprocess control calls the private fingerprint helper directly; making all new selector arguments mandatory caused the control process to exit before exercising stale selection.
- **Fix:** Kept backwards-compatible defaults that derive exhaustive issue/cache inputs while the new public selector passes explicit bounded inputs.
- **Files modified:** `src/incedental/intake_store.py`
- **Verification:** `tests/test_intake_db.py#test_stale_candidate_selection_fails_same_two_worker_assertion` and the 955-test full suite passed.
- **Committed in:** `233ecd1`

---

**Total deviations:** 1 auto-fixed (1 Rule 1 bug).
**Impact on plan:** The fix preserves the existing causal regression control without widening lookup authority or changing the public contract.

## Issues Encountered

- Graphify's auto-selected Gemini semantic refresh could not reach its network backend. The documented `GRAPHIFY_BACKEND=none` fallback successfully refreshed the current branch's code AST; current callers show `select_match` shared by `submit_observation` and `check_issue`.
- The worktree has no local `.venv`; verification used the project checkout's managed Python 3.15 environment with `PYTHONPATH` pinned to this worktree's `src`, preventing imports from the other checkout.

## Verification

- Tracer gate: 59 passed in 7.13s.
- Full repository: 955 passed, 4 pre-existing opt-in external scanner/advisory tests skipped, 51 subtests passed in 184.45s.
- Static gates: Ruff lint passed, all 58 files formatted, strict mypy passed across 52 source files.
- Graph relationships: refreshed AST and `rg` agree that `select_match` is called by both intake and lookup.

## Known Stubs

None. The stub scan found only intentional optional values and nullable type annotations.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Plan 08-02 can add sourced decision history on the same private store. Later lookup plans can supply their policy applicability predicate to the shared selector without changing the read boundary.

---
*Phase: 08-agent-lookup-and-upstream-decision-history*
*Completed: 2026-12-14*

## Self-Check: PASSED

All claimed files and task commits exist, the measured ledger contains two commits, and all four coverage deliverables classify as automated-pass.
