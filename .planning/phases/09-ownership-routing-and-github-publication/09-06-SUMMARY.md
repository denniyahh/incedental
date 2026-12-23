---
phase: 09-ownership-routing-and-github-publication
plan: "06"
subsystem: installed-handoff
tags: [wheel, acceptance, operator-runbook, skill, graphify, offline]

requires:
  - phase: 09-ownership-routing-and-github-publication
    plan: "05"
    provides: bound single-dispatch publication and recovery state machine
provides:
  - executable operator grant and trusted-verification runbook
  - portable immediate-fix skill boundary for ordinary agents
  - built-wheel provenance and named installed acceptance report
affects: [10, 11, 12]

actuals:
  tokens: 4631
  tasks: 1
  commits: 3
plan_head_before: 0d0a1f1d29b000753ba2acabdf4eb5c63e64a941
plan_head_after: 087ad66318e0e0bed3024e2a7739210416aa4854

tech-stack:
  added: []
  patterns:
    - operator-only registrar examples use the installed interpreter and explicit private DB
    - agent skill consumes verified grant-backed results and cannot mint authority
    - installed-wheel tests run under offline guards outside checkout imports

key-files:
  created: []
  modified:
    - README.md
    - skills/incident-triage/SKILL.md
    - tests/test_intake_acceptance.py
    - tests/test_publication_cli.py

key-decisions:
  - "[auto] Separate executable operator grant examples from the ordinary agent ensure-issue command and state the private-store trust boundary explicitly."
  - "[auto] Treat every invalid grant, non-immediate route, verification hold, and pending reconciliation as no authority to edit."
  - "[auto] Keep overnight scheduling, morning review/Jev, and legacy cutover assigned to Phases 10, 11, and 12."

patterns-established:
  - "Installed acceptance verifies wheel module origins and production registrar/CLI behavior under blocked network and child execution."
  - "Skill handoff requires verified issue identity, attribution, and remediation_authorized before editing."

requirements-completed: ["OWN-01", "OWN-02", "OWN-03", "OWN-04", "DUP-04", "BAT-04"]

coverage:
  - id: D1
    description: "Installed operator code issues, inspects, revokes, and exactly replays a scoped grant without revival."
    requirement: OWN-01
    verification:
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_operator_grant_lifecycle"
        status: pass
    human_judgment: false
  - id: D2
    description: "Installed missing-grant, deferred-route, and offline-log paths remain local and non-authorizing."
    requirement: OWN-04
    verification:
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_invalid_task_grants_never_call_gh_or_allow_fix"
        status: pass
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_deferred_routes_never_call_gh"
        status: pass
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_log_stays_offline"
        status: pass
    human_judgment: false
  - id: D3
    description: "Installed publication, explicit-public evidence, and recovery APIs resolve from the built wheel."
    requirement: BAT-04
    verification:
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_immediate_issue_publication_acceptance"
        status: pass
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_public_evidence_controls"
        status: pass
      - kind: e2e
        ref: "tests/test_intake_acceptance.py#test_installed_interruption_retry_posts_once"
        status: pass
    human_judgment: false
  - id: D4
    description: "The portable skill requires verified grant-backed issue identity before editing and preserves later-phase boundaries."
    requirement: OWN-01
    verification:
      - kind: unit
        ref: "tests/test_publication_cli.py#test_skill_requires_verified_issue_before_editing"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-12-23
status: complete
---

# Phase 09 Plan 06: Installed Operator and Agent Handoff Summary

**The built wheel now has a documented operator-owned grant workflow and a portable skill that permits editing only after a verified grant-backed issue handoff.**

## Performance

- **Duration:** 25 min
- **Started:** 2026-12-23T23:29:01Z
- **Completed:** 2026-12-23T23:54:22Z
- **Tasks:** 1
- **Files modified:** 4

## Accomplishments

- Added a delimited operator runbook for policy, scoped grant issuance/inspection/revocation, explicit public evidence, trusted callback production, and safe failure outcomes.
- Added the immediate personal-fix skill handoff with verified number/URL, attribution, fresh grant, and `remediation_authorized` requirements.
- Added all seven required installed test names; the unfiltered built-wheel module passed 14 tests with zero skips/failures, including real wheel-process create, screening, and lost-reply recovery against fake GitHub.
- Verified missing and skipped required-case report copies both fail the JUnit completeness validator.
- Refreshed Graphify incrementally from the execution worktree at `087ad66318e0e0bed3024e2a7739210416aa4854`; build-state `scan_root` matches this worktree and graph outputs remain ignored/unstaged.

## Task Commits

1. **RED: Add failing installed workflow controls** — `eac6089` (test)
2. **GREEN: Ship installed publication handoff** — `5758b9c` (feat)
3. **Installed behavior: Exercise publication effects** — `087ad66` (test)

## TDD Gate Compliance

- **RED:** `RED_EVIDENCE_OK` for the installed operator lifecycle; the wheel built and installed successfully, then the target failed on the missing README operator marker.
- **GREEN:** The corrected unfiltered installed module passed 14/14 in 34.16 seconds and all seven required JUnit names passed, including wheel-process fake-GitHub effects.
- **REFACTOR:** No separate refactor commit was needed; touched-test Ruff and formatting checks passed.

## Verification

- Installed wheel: 14 passed in 34.16s, 0 skipped/failed; JUnit `.gsd/tdd-evidence/09-06/installed.xml`.
- Required-name validator: pass; disposable missing-case and skipped-case copies both returned nonzero.
- Skill/publication CLI: 9 passed in 1.32s.
- Phase regression: 178 passed in 159.29s under a bounded 240-second rerun; the original 120-second run exceeded its limit after 80% with no shown failure.
- CI-profile properties: 7 passed in 8.49s.
- Ruff project check passed; all 71 files were formatted.
- `mypy src tests` is not green: 143 errors are concentrated in test helper typing and the optional Hypothesis import absent from the base venv. Production strict mypy remained green in prior plan gates; root will run authoritative review.
- Graphify: 5,151 nodes, 11,682 edges, 348 communities; scan root and execution head verified, no graph path tracked or staged.

## Deviations from Plan

None - implementation and documentation scope followed the plan; verification limitations are recorded above.

## Known Stubs

None in product or documentation. The installed behavioral-depth limitation is a test-evidence gap, not a product stub.

## User Setup Required

None - examples use operator-supplied trusted values and a private database, with no live policy or grant created during acceptance.

## Next Phase Readiness

- Root should treat the installed publication/recovery depth and `mypy src tests` result as explicit review inputs before phase sign-off.
- Phase 10 owns scheduling/budgets, Phase 11 morning review/Jev, and Phase 12 migration/cutover.

---
*Phase: 09-ownership-routing-and-github-publication*
*Completed: 2026-12-23*

## Self-Check: PASSED

All claimed files and signed task commits exist; the ledger measures three task commits, installed JUnit names are present and successful, and Graphify records the correct execution worktree/head.
