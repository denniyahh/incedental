---
phase: 09-ownership-routing-and-github-publication
plan: "02"
subsystem: authority-routing
tags: [sqlite, cli, authorization, routing, hypothesis, tdd]

requires:
  - phase: 09-ownership-routing-and-github-publication
    plan: "01"
    provides: schema-v4 policy, destination, registrar grant, and verified reuse foundations
provides:
  - deterministic immediate, overnight, and deferred authority routes
  - automatic current-grant resolution with overlap, expiry, revocation, and replacement controls
  - pure scoped publication-verification validation with no work start or persistence
affects: [09-04, 09-05, 09-06, 10]

actuals:
  tokens: 14358
  tasks: 1
  commits: 2
plan_head_before: a8a49915b71ca1b03aff59c28ccc6612eaed9ef5
plan_head_after: cfddb4e63e7cae8cb7e402f84b02af1da7dcd0e3

tech-stack:
  added: []
  patterns:
    - explicit policy facts fold into typed local routes
    - ordinary callers cannot select registrar grants
    - reproduction validation is pure and separate from authority and persistence

key-files:
  created:
    - tests/test_authority.py
  modified:
    - src/incedental/authority.py
    - src/incedental/intake_db.py
    - src/incedental/cli.py
    - src/incedental/publication.py
    - tests/test_publication_cli.py
    - tests/test_publication_properties.py

key-decisions:
  - "[auto] Resolve the current exact-scope grant from the trusted store; reject ordinary CLI grant selection so caller text and identifiers cannot choose authority."
  - "[auto] Extend schema 4 by capability within the same version so Plan 09-01 stores gain policy constraints atomically without inventing a second Phase 09 schema version."
  - "[auto] Route third-party and personal non-immediate work to overnight as a disposition only; route unknown, ambiguous, stale, or under-authorized cases to deferred."

patterns-established:
  - "Authority fold: unique destination -> immutable current policy -> validity/rule constraints -> ownership route -> independent permissions -> fresh registrar snapshot."
  - "Verification fold: approved verifier + immutable run reference + freshness + exact observation IDs/digests/coordinates + distinct expected/actual + verdict."

requirements-completed: ["OWN-02", "OWN-03", "OWN-04"]

coverage:
  - id: D1
    description: "Reporting project, fork, caller actor, and caller reference never establish ownership or task authority."
    requirement: OWN-04
    verification:
      - kind: integration
        ref: "tests/test_authority.py#test_reporting_project_and_fork_never_elevate_authority"
        status: pass
      - kind: other
        ref: "tests/test_publication_properties.py#test_routing_depends_only_on_explicit_authority_properties"
        status: pass
    human_judgment: false
  - id: D2
    description: "Personal observations without an immediate fix route overnight without a publication action."
    requirement: OWN-02
    verification:
      - kind: integration
        ref: "tests/test_authority.py#test_personal_without_immediate_fix_routes_overnight"
        status: pass
    human_judgment: false
  - id: D3
    description: "Third-party observations always route overnight during the session regardless of project or fork identity."
    requirement: OWN-03
    verification:
      - kind: integration
        ref: "tests/test_authority.py#test_third_party_always_routes_overnight_during_session"
        status: pass
    human_judgment: false
  - id: D4
    description: "Only independent filing/remediation permissions plus one current exact-scope operator grant produce an immediate route."
    requirement: BAT-04
    verification:
      - kind: integration
        ref: "tests/test_authority.py#test_independent_permission_matrix"
        status: pass
      - kind: integration
        ref: "tests/test_authority.py#test_registrar_rejects_invalid_scope_and_preserves_revocations"
        status: pass
    human_judgment: false
  - id: D5
    description: "Publication verification accepts only fresh approved, exactly scoped reproduction facts and never stores evidence or grants remediation."
    requirement: BAT-04
    verification:
      - kind: unit
        ref: "tests/test_authority.py#test_verification_is_scoped_and_cannot_authorize_remediation"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-12-23
status: complete
---

# Phase 09 Plan 02: Explicit Authority Routing Summary

**Operator policy, independent permissions, and current registrar state now produce deterministic immediate, overnight, or deferred outcomes without trusting project, fork, or caller claims.**

## Performance

- **Duration:** 20 min
- **Started:** 2026-12-23T22:13:05Z
- **Completed:** 2026-12-23T22:33:05Z
- **Tasks:** 1
- **Files modified:** 7

## Accomplishments

- Added typed local routing for personal immediate work, personal non-immediate work, third-party targets, and unknown/ambiguous authority.
- Made filing, commenting, remediation, ownership, destination, and current-task authority independent inputs; the ordinary CLI can no longer name a grant.
- Added immutable policy validity, labels, verification sources/freshness, and explicit template/no-template constraints to schema 4 with atomic capability completion for existing v4 stores.
- Added pure verification validation for exact selected observations, public-text digests, target coordinates, trusted verifier provenance, freshness, outcomes, and verdict without starting or persisting work.
- Added causal example tests and generated routing invariants collected by the required property workflow.

## Task Commits

1. **RED: Add failing authority routing matrix** — `faefc9a` (test)
2. **GREEN: Route explicit publication authority** — `cfddb4e` (feat)

## TDD Gate Compliance

- **RED:** `RED_EVIDENCE_OK` for `tests.test_authority#test_reporting_project_and_fork_never_elevate_authority`; the target failed on the planned missing typed routing contract with successful collection and setup.
- **GREEN:** The committed-tree example gate passed 46 tests; the exact pinned property job passed all 4 properties.
- **REFACTOR:** No separate refactor commit was needed. Ruff, formatting, strict mypy, and diff checks passed after the minimal routing implementation.

## Files Created/Modified

- `src/incedental/authority.py` — typed routes, policy constraints, automatic grant selection, overlap/revocation/expiry handling, and pure verification validation.
- `src/incedental/intake_db.py` — same-version schema-v4 capability completion for repository policy constraints.
- `src/incedental/cli.py` — local `route-authority` JSON outcome and rejection of caller grant selection.
- `src/incedental/publication.py` — immediate handoff now resolves the current registrar grant instead of accepting its ID from the caller.
- `tests/test_authority.py` — causal ownership, permission, grant, policy replacement, verification, CLI, and schema-extension controls.
- `tests/test_publication_properties.py` — generated caller/project/fork non-inference and explicit-route matrix.
- `tests/test_publication_cli.py` — existing issue reuse adapted to trusted-store grant selection and the complete schema-v4 table set.

## Decisions Made

- **[auto] Trusted-store grant selection:** Resolve the sole current exact-scope grant inside the authority service. This removes a caller-controlled selection input while preserving the operator registrar lifecycle.
- **[auto] Same-version capability completion:** Keep the Phase 09 database at schema version 4 and atomically add the missing policy-constraint capability when an earlier v4 store is opened by a writer.
- **[auto] Routing is not execution:** `overnight` records only a local disposition. It starts no scheduler, investigation, GitHub operation, or publication action.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The first exact property-job run rebuilt the ignored local `.venv` for managed Python 3.15.2 and exhausted its initial 90-second setup window after partial progress. With the pinned environment prepared, the unchanged exact command passed all four properties in 11.92 seconds at the committed head.

## Verification

- RED classifier: `RED_EVIDENCE_OK`, 1 intended assertion failure, zero collection/setup errors.
- Committed example gate: 46 passed in 4.58s (`test_authority`, `test_publication_cli`, `test_intake_db`).
- Exact property job: 4 passed in 11.92s with pinned Hypothesis 6.177.1.
- Incumbent normal CLI regression: 33 passed in 71.53s.
- Static gates: Ruff lint passed, all touched files were formatted, strict mypy passed across 21 source files, and `git diff --check` passed.
- Commit integrity: `faefc9a` and `cfddb4e` both passed the configured ED25519 signing hook and `git verify-commit`.
- Safety: all tests used disposable private databases and no live GitHub call, operator store, scheduling action, or publication effect.

## Known Stubs

None. The stub scan found no TODO/FIXME markers, placeholder branches, or unwired data sources in the changed implementation.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plans 09-04 and 09-05 can consume the typed authority and verification results without allowing those facts to create investigation ownership or publication effects.
- `BAT-04` remains shared and incomplete until the later plans bind these validated facts to selected public evidence, exact payload authorization, and recoverable remote actions.
- Phase 10 may later execute `overnight` routes; this plan intentionally provides no scheduling behavior.

---
*Phase: 09-ownership-routing-and-github-publication*
*Completed: 2026-12-23*

## Self-Check: PASSED

All claimed files exist, both signed task commits are ancestors of HEAD, the persisted ledger measures two task commits, and all five coverage deliverables have current passing automated evidence.
