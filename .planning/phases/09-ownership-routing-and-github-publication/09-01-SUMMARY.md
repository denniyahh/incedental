---
phase: 09-ownership-routing-and-github-publication
plan: "01"
subsystem: authority-publication
tags: [sqlite, cli, github, authorization, tdd, hypothesis]

requires:
  - phase: 08-agent-lookup-and-upstream-decision-history
    provides: stable local issue IDs, versioned private SQLite, and verified issue links
provides:
  - schema-v4 repository policy, destination, task-grant, investigation, action, and effect records
  - operator registrar lifecycle with exact replay, read-only inspection, and idempotent revocation
  - profile-optional ensure-issue handoff that reuses only an attributed verified issue under current scoped authority
affects: [09-02, 09-04, 09-05, 09-06]

actuals:
  tokens: 17126
  tasks: 1
  commits: 2
plan_head_before: 8d3df513f5580cff3914f615de21f42fe96c508a
plan_head_after: 2e7f95926b7c0a81c2d9c4dbae7e1cc9164c69c5

tech-stack:
  added: []
  patterns:
    - operator-owned policy and task authority remain separate from caller audit text
    - exact issuer/task-reference replay never extends or revives a grant
    - authority is checked before and after the sole remote verification read

key-files:
  created:
    - src/incedental/authority.py
    - src/incedental/publication.py
    - tests/test_publication_cli.py
    - tests/test_publication_properties.py
  modified:
    - src/incedental/intake_db.py
    - src/incedental/cli.py
    - tests/test_intake_db.py

key-decisions:
  - "A registrar replay is exact only when issuer, task reference, issue, repository, action, and both UTC bounds match; replay never extends or reactivates authority."
  - "Grant inspection uses the existing engine-enforced read-only SQLite connection, while issuance and revocation use bounded immediate transactions."
  - "Caller actor/reference fields are retained only as bounded audit data and are never inputs to the authority decision."

patterns-established:
  - "Immediate remediation: resolve one personal destination and policy, verify an active scoped grant, verify the linked remote issue and attribution, recheck the grant, then atomically record reuse."
  - "Registrar lifecycle: exact issuance replay, immutable scoped provenance, one idempotent revocation event, and a new task reference for any replacement."

requirements-completed: ["OWN-01"]

coverage:
  - id: D1
    description: "A qualifying existing issue returns verified identity, attribution, grant provenance, and a reused remediation handoff."
    requirement: OWN-01
    verification:
      - kind: integration
        ref: "tests/test_publication_cli.py#test_ensure_issue_reuses_verified_link_end_to_end"
        status: pass
    human_judgment: false
  - id: D2
    description: "Only a current operator-issued grant authorizes remediation; caller text, expiry, and revocation cannot supply or revive authority."
    requirement: OWN-01
    verification:
      - kind: integration
        ref: "tests/test_publication_cli.py#test_registrar_lifecycle_controls_the_same_cli_request"
        status: pass
      - kind: other
        ref: "tests/test_publication_properties.py#test_caller_audit_text_never_supplies_task_authority"
        status: pass
    human_judgment: false
  - id: D3
    description: "Missing policy, ambiguous destination, absent qualifying link, or incomplete attribution blocks before any GitHub mutation."
    requirement: OWN-04
    verification:
      - kind: integration
        ref: "tests/test_publication_cli.py#test_policy_and_destination_are_required_not_inferred"
        status: pass
      - kind: integration
        ref: "tests/test_publication_cli.py#test_reuse_requires_target_attribution"
        status: pass
      - kind: integration
        ref: "tests/test_publication_cli.py#test_ensure_issue_blocks_without_qualifying_link"
        status: pass
    human_judgment: false
  - id: D4
    description: "Schema 4 migrates atomically while preserving history, and the existing log route remains offline and grants no authority."
    requirement: OWN-01
    verification:
      - kind: integration
        ref: "tests/test_publication_cli.py#test_schema_four_migration_is_atomic_and_preserves_history"
        status: pass
      - kind: integration
        ref: "tests/test_publication_cli.py#test_log_remains_offline_after_publication_commands_exist"
        status: pass
    human_judgment: false

duration: 36min
completed: 2026-12-23
status: complete
---

# Phase 09 Plan 01: Verified Existing-Issue Reuse Summary

**Schema-v4 operator policy and expiring task grants now gate a profile-optional immediate-fix handoff that verifies and reuses an attributed GitHub issue.**

## Performance

- **Duration:** 36 min
- **Started:** 2026-12-23T21:31:12Z
- **Completed:** 2026-12-23T22:07:12Z
- **Tasks:** 1
- **Files modified:** 7

## Accomplishments

- Added an additive schema-v4 authority/action ladder while preserving receipt schema 1 and all incumbent issue, observation, link, guidance, and decision rows.
- Added production operator functions for policy recording and scoped grant issuance, read-only inspection, exact replay, and permanent idempotent revocation.
- Added strict local policy recording and `ensure-issue ISSUE_ID` CLI routes; only explicit personal policy, one destination, filing/remediation permissions, and a current exact-scope grant reach the remote issue read.
- Verified the linked issue's repository, number, non-PR identity, and required attribution before atomically recording a reused effect and returning remediation authority.

## Task Commits

1. **RED: Add failing publication authority tracer** — `19843b7` (test)
2. **GREEN: Authorize verified issue reuse** — `2e7f959` (feat)

## TDD Gate Compliance

- **RED:** `RED_EVIDENCE_OK` for `tests.test_publication_cli#test_ensure_issue_reuses_verified_link_end_to_end`; the target executed and failed on the planned missing production authority registrar assertion. Collection, imports, fixtures, and test setup succeeded.
- **GREEN:** The committed-tree tracer gate passed all 63 publication, database, and CLI tests in 105.65 seconds.
- **REFACTOR:** No separate refactor commit was needed. Ruff formatting/lint and strict mypy passed after the minimal implementation.

## Files Created/Modified

- `src/incedental/authority.py` — immutable operator policy, explicit destinations, scoped registrar grants, read-only inspection, idempotent revocation, and fail-closed authority resolution.
- `src/incedental/publication.py` — verified linked-issue reuse, exact attribution checks, pre/post remote authority checks, and atomic reuse action/effect recording.
- `src/incedental/intake_db.py` — additive schema-v4 capability ladder for policy, grants, investigation ownership, verification, actions, and effects.
- `src/incedental/cli.py` — strict profile-optional `record-policy` and `ensure-issue` routes with compact ASCII JSON.
- `tests/test_publication_cli.py` — end-to-end tracer, failing controls, migration rollback, offline intake, and registrar lifecycle coverage.
- `tests/test_publication_properties.py` — caller audit text non-inference invariant collected by the required property-test job.
- `tests/test_intake_db.py` — incumbent schema-version assertions advanced from v3 to v4.

## Decisions Made

- Kept task authority in an opaque registrar grant keyed by issuer and task reference, with exact immutable scope and UTC bounds. This prevents replay from extending or reviving authority.
- Kept grant inspection on the engine-enforced read-only opener so ordinary inspection cannot initialize, migrate, or mutate the operator store.
- Rechecked the same grant after remote identity and attribution verification so revocation or expiry during the read cannot authorize remediation.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added a property control for caller-text non-inference**
- **Found during:** Task 1 GREEN verification
- **Issue:** The plan scheduled broader publication properties for Plan 09-02, but the project rules require a property test alongside any newly introduced authorization invariant.
- **Fix:** Added a focused Hypothesis property proving arbitrary bounded caller actor/reference text cannot create a grant, action, or authorized result.
- **Files modified:** `tests/test_publication_properties.py`
- **Verification:** The repository-pinned property command passed 1 property with 12 generated examples.
- **Committed in:** `2e7f959`

**2. [Rule 1 - Bug] Advanced incumbent schema assertions to the additive v4 contract**
- **Found during:** Task 1 GREEN incumbent database gate
- **Issue:** Existing database tests hard-coded schema version 3, so the intentional additive upgrade failed before checking preserved rows and constraints.
- **Fix:** Advanced only the expected current version and test name; the same preservation, rollback, and trigger assertions remain in force.
- **Files modified:** `tests/test_intake_db.py`
- **Verification:** `tests/test_intake_db.py` passed 22 tests and the committed-tree tracer passed 63 tests.
- **Committed in:** `2e7f959`

---

**Total deviations:** 2 auto-fixed (1 Rule 2 missing critical, 1 Rule 1 bug).
**Impact on plan:** Both changes enforce the planned authorization and additive-migration contracts without widening public authority or remote behavior.

## Issues Encountered

- The first signed RED commit attempt could not write the default uv cache, then could not access the configured SSH signer from the workspace sandbox. A task-scoped writable uv cache and the operator-verified host SSH agent socket allowed the unchanged commit to pass Gitleaks and signature verification; the operator explicitly approved continuing from `19843b7`.
- An early 120-second combined run timed out after showing only the two intentional schema-version expectation failures. After those assertions were updated, isolated CLI timing measured 171.67 seconds, while the final exact committed-tree 63-test command completed within the original budget at 105.65 seconds.

## Verification

- RED classifier: `RED_EVIDENCE_OK`, 1 intended target failure, zero collection/setup errors.
- Committed tracer: 63 passed in 105.65s (`tests/test_publication_cli.py`, `tests/test_intake_db.py`, `tests/test_intake_cli.py`).
- Property invariant: 1 passed with 12 generated examples using pinned Hypothesis 6.177.1.
- Static gates: Ruff lint passed, touched files were formatted, strict mypy passed across 21 source files, and `git diff --check` passed.
- Commit integrity: both `19843b7` and `2e7f959` passed `git verify-commit` with the configured ED25519 signer.
- Remote safety: every development and acceptance path used disposable SQLite databases and monkeypatched/fake GitHub reads; no live issue or operator database was touched.

## Authentication Gates

- **RED commit signing:** The workspace could not access the configured user SSH agent. The orchestrator verified the host signer socket, DevFlow recorded operator approval to continue from the signed commit, and `git verify-commit 19843b7` passed.

## Known Stubs

None. The stub scan found no placeholder text, TODO/FIXME markers, or empty UI/data-source paths in the created or modified implementation.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 09-02 can extend the explicit policy/grant records with causal ownership routing for personal, third-party, unknown, and ambiguous targets.
- `OWN-04` remains shared and intentionally incomplete until Plan 09-02 proves reporting-project and personal-fork non-inference across routing outcomes.
- Plan 09-05 can use the prepared/dispatching/pending-reconciliation schema states for authorized create and recovery without changing this reused-link tracer.

---
*Phase: 09-ownership-routing-and-github-publication*
*Completed: 2026-12-23*

## Self-Check: PASSED

All claimed implementation and test files exist, both signed task commits are ancestors of HEAD, the persisted ledger measures two task commits, and all four coverage deliverables have current passing automated evidence.
