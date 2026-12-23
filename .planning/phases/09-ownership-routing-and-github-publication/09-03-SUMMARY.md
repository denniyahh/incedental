---
phase: 09-ownership-routing-and-github-publication
plan: "03"
subsystem: github-inventory
tags: [github-cli, pagination, issues, pull-requests, duplicates, tdd]

requires:
  - phase: 09-ownership-routing-and-github-publication
    plan: "01"
    provides: publication service and safe GitHub transport foundations
provides:
  - complete deterministic typed issue and pull-request repository inventory
  - candidate-only pull-detail verification with open, closed, and merged evidence
  - complete-or-deferred duplicate coverage while preserving issue-only callers
affects: [09-04, 09-05, 09-06]

actuals:
  tokens: 5582
  tasks: 1
  commits: 2
plan_head_before: 03c6f35b998bd1f805cf5ca4c88aae9c79146ec4
plan_head_after: 956b5986fc4eba84431e367770db1802fa5ab0eb

tech-stack:
  added: []
  patterns:
    - one all-state issues endpoint preserves issue and pull discriminators
    - pull detail is fetched only after local candidate filtering
    - incomplete or conflicting inventory becomes deferred evidence

key-files:
  created:
    - tests/test_publication.py
  modified:
    - src/incedental/github.py
    - src/incedental/publication.py
    - tests/conftest.py
    - tests/test_execute_remote.py
    - tests/test_fork_mirrors.py
    - tests/test_publication_properties.py

key-decisions:
  - "[auto] Preserve list_issues as an issue-only compatibility wrapper over deterministic typed inventory."
  - "[auto] Fetch pull details only for plausible duplicate candidates; unrelated PRs remain inventory evidence without extra remote reads."
  - "[auto] Treat complete empty inventory as novel evidence only, PR-only matches as pending, and every incomplete/conflicting result as deferred."

patterns-established:
  - "Typed inventory: validate canonical repo/number/kind/state/title/body, deduplicate identical sightings, reject conflicts, then sort by number and kind."
  - "Duplicate coverage: local lexical candidate filter -> candidate PR detail -> order-invariant typed fold -> duplicate, pending, novel, or deferred disposition."

requirements-completed: ["DUP-04"]

coverage:
  - id: D1
    description: "Complete pagination preserves canonical open/closed issues and open/closed pull rows across pages."
    requirement: DUP-04
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_repository_inventory_keeps_open_closed_issue_and_pull_rows"
        status: pass
    human_judgment: false
  - id: D2
    description: "Legacy list_issues callers retain issue-only typed behavior while pull rows remain available to the new inventory."
    requirement: DUP-04
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_legacy_list_issues_still_filters_pull_rows"
        status: pass
      - kind: integration
        ref: "tests/test_fork_mirrors.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "Complete empty, incomplete empty, adjacency, repeated sightings, page order, and candidate order have deterministic fail-closed outcomes."
    requirement: DUP-04
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_inventory_adjacency_empty_and_ordering"
        status: pass
      - kind: other
        ref: "tests/test_publication_properties.py#test_duplicate_coverage_is_order_and_repeat_invariant"
        status: pass
    human_judgment: false
  - id: D4
    description: "Conflicting identity, malformed discriminators/pages, transport failure, and PR-only matches cannot qualify an issue or later creation."
    requirement: DUP-04
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_inventory_conflict_or_malformed_page_is_incomplete"
        status: pass
      - kind: integration
        ref: "tests/test_publication.py#test_pull_candidate_never_qualifies_as_issue"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-12-23
status: complete
---

# Phase 09 Plan 03: Typed Issue and Pull Inventory Summary

**Complete all-state GitHub inventory now preserves issues and pull requests as distinct evidence, follows only plausible PR candidates, and defers every incomplete or conflicting result.**

## Performance

- **Duration:** 15 min
- **Started:** 2026-12-23T22:35:38Z
- **Completed:** 2026-12-23T22:50:38Z
- **Tasks:** 1
- **Files modified:** 7

## Accomplishments

- Added frozen typed repository issue/PR rows with canonical identity, kind, state, title, body, and deterministic ordering.
- Added validated pull-detail evidence that distinguishes open, closed, and merged candidates while reading details only for plausible matches.
- Preserved `list_issues()` as the issue-only compatibility wrapper used by mirrors and recovery.
- Added complete/incomplete duplicate coverage with distinct `duplicate`, `pending`, `novel`, and `deferred` dispositions; PR-only evidence never satisfies issue-before-fix.
- Extended the shared fake GitHub transport and added example plus property controls for pages, adjacency, empty sets, repetition, order, conflicts, malformed data, and transport failures.

## Task Commits

1. **RED: Add failing typed inventory controls** — `a48a4dd` (test)
2. **GREEN: Preserve typed issue and PR inventory** — `956b598` (feat)

## TDD Gate Compliance

- **RED:** `RED_EVIDENCE_OK` for `tests.test_publication#test_repository_inventory_keeps_open_closed_issue_and_pull_rows`; the incumbent parser returned both issues but omitted both canonical pull rows, with collection and fake transport setup successful.
- **GREEN:** The committed-tree publication/remote executor gate passed 79 tests in 82.25 seconds; the focused inventory module passed 9 tests.
- **REFACTOR:** No separate refactor commit was needed. Ruff, formatting, strict mypy, diff checks, and the CI-profile property suite passed.

## Files Created/Modified

- `src/incedental/github.py` — typed repository inventory, canonical PR identity, validated pull detail, deterministic deduplication, and issue-only wrapper.
- `src/incedental/publication.py` — typed candidate matching and order-invariant complete/incomplete coverage fold.
- `tests/conftest.py` — shared fake PR-detail endpoint and API failure control.
- `tests/test_execute_remote.py` — canonical PR fixture URLs for incumbent recovery controls.
- `tests/test_fork_mirrors.py` — canonical PR fixture while preserving issue-only mirror behavior.
- `tests/test_publication.py` — transport, compatibility, pagination, ordering, completeness, and PR-only acceptance predicates.
- `tests/test_publication_properties.py` — generated ordering and identical-repeat invariant.

## Decisions Made

- **[auto] Compatibility wrapper:** Route all complete listing reads through the typed parser, then project only issues for legacy callers. This preserves the old public type while eliminating the PR blind spot for new code.
- **[auto] Candidate-only detail reads:** Use issue-endpoint title/body for the cheap local filter, then call the pull endpoint only for plausible PR candidates.
- **[auto] Completeness remains evidence:** A complete empty set may be classified novel, but it is not creation authorization; incomplete coverage always defers and a PR-only match remains pending.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added a property control for inventory ordering and repeats**
- **Found during:** Task 1 GREEN verification
- **Issue:** The page examples covered concrete orderings, while the project rules require an invariant test for order-independent guard decisions.
- **Fix:** Added a Hypothesis property over generated issue/PR candidate identities, reversed order, and identical repeated sightings.
- **Files modified:** `src/incedental/publication.py`, `tests/test_publication_properties.py`
- **Verification:** The CI-profile property suite passed all 5 properties.
- **Committed in:** `956b598`

---

**Total deviations:** 1 auto-fixed (1 Rule 2 missing critical).
**Impact on plan:** The added pure fold and property strengthen the planned deterministic coverage without expanding remote scope or behavior.

## Issues Encountered

- The first exact 90-second combined gate reached 91% with no failure before the host timeout. A bounded 180-second rerun passed 79 tests in 127.68 seconds; the final committed-head run then completed the unchanged gate within the original budget in 82.25 seconds.
- One incumbent Hypothesis property exceeded the local default 200ms deadline once and passed on immediate replay, producing a flaky-deadline result. The workflow's actual `HYPOTHESIS_PROFILE=ci` disables that deadline and passed all five properties at the committed head.

## Verification

- RED classifier: `RED_EVIDENCE_OK`, 1 intended PR-omission assertion failure, zero collection/setup errors.
- Committed task gate: 79 passed in 82.25s (`test_publication`, `test_execute_remote`).
- Focused inventory: 9 passed in 2.81s.
- Fork-mirror compatibility: 28 passed in 39.97s.
- CI-profile properties: 5 passed in 5.08s.
- Static gates: Ruff lint passed, touched files were formatted, strict mypy passed across 21 source files, and `git diff --check` passed.
- Commit integrity: `a48a4dd` and `956b598` passed the configured ED25519 signing hook and `git verify-commit`.
- Safety: all GitHub operations used the shared fake CLI; no live remote effect or operator database access occurred.

## Known Stubs

None. The stub scan found no TODO/FIXME markers, placeholders, or unwired inventory paths in the changed implementation.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 09-04 can combine the complete typed inventory with decision history and grouped evidence before claiming one investigation.
- Plan 09-05 can require a final complete refresh and treat `qualifying_issue` only as duplicate evidence, never as creation authority.
- Search API results remain intentionally excluded from completeness authority.

---
*Phase: 09-ownership-routing-and-github-publication*
*Completed: 2026-12-23*

## Self-Check: PASSED

All claimed files exist, both signed task commits are ancestors of HEAD, the persisted ledger measures two task commits, and all four coverage deliverables have current passing automated evidence.
