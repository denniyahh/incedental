---
phase: 09-ownership-routing-and-github-publication
plan: "05"
subsystem: publication-dispatch
tags: [sqlite, github-cli, idempotency, recovery, templates, pii, tdd]

requires:
  - phase: 09-ownership-routing-and-github-publication
    plan: "04"
    provides: completed investigations and verified explicit public evidence
provides:
  - exact screened publication report and material authorization binding
  - prepared-to-dispatching single-winner CAS with final duplicate refresh
  - recovery-only uncertain state and atomic confirmed effect/link adoption
affects: [09-06, 10]

actuals:
  tokens: 9624
  tasks: 1
  commits: 3
plan_head_before: 5806a7bb2ef5214f082657494749063fc9e437f2
plan_head_after: 9197a5dfe7f301d972486975ec1659548aaf4d20

tech-stack:
  added: []
  patterns:
    - prepared proves no dispatch claim; dispatching is permanently possibly sent
    - exact marked bytes and independent authority lanes share one canonical binding
    - confirmed effects survive later remediation-authority loss

key-files:
  created: []
  modified:
    - src/incedental/publication.py
    - tests/test_publication.py
    - tests/test_publication_properties.py

key-decisions:
  - "[auto] Persist exact marked title/body/labels and every material authority/evidence input in the prepared action's canonical JSON binding."
  - "[auto] Treat committed dispatching and pending_reconciliation as recovery-only forever; no timeout, new grant, empty search, or new operation ID reopens POST."
  - "[auto] Support both explicit no-template policy and a policy-pinned structured form digest/mapping, failing closed on fallback or drift."

patterns-established:
  - "Dispatch order: current authority -> ready verified public evidence -> exact report -> marker -> prepared post -> screen -> committed prepared -> final typed refresh -> committed CAS -> one create."
  - "Recovery order: load unresolved action first -> reconcile original repo/marker only -> verify non-PR issue -> atomically effect+link+confirmed -> recheck remediation authority for response."

requirements-completed: ["OWN-01", "DUP-04", "BAT-04"]

coverage:
  - id: D1
    description: "Every material destination, payload, policy, grant, investigation, source, caller-audit, and search input changes the action binding."
    requirement: BAT-04
    verification:
      - kind: unit
        ref: "tests/test_publication.py#test_exact_binding_invalidates_each_material_mutation"
        status: pass
      - kind: other
        ref: "tests/test_publication_properties.py#test_binding_retry_inventory_properties"
        status: pass
    human_judgment: false
  - id: D2
    description: "Only verified explicit public content under current no-template or pinned-template rules can produce a screened prepared intent."
    requirement: BAT-04
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_public_report_requires_verified_content_and_applicable_rules"
        status: pass
      - kind: integration
        ref: "tests/test_publication.py#test_screened_marker_body_precedes_intent_and_remote_call"
        status: pass
    human_judgment: false
  - id: D3
    description: "Prepared actions can resume after revalidation, while committed dispatch claims can only reconcile and never repost."
    requirement: OWN-01
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_prepared_crash_resumes_once_after_revalidation"
        status: pass
      - kind: integration
        ref: "tests/test_publication.py#test_dispatch_claim_crash_never_reopens_send"
        status: pass
    human_judgment: false
  - id: D4
    description: "A final duplicate blocks creation, and a lost create reply reconciles exactly one verified issue without a second POST."
    requirement: DUP-04
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_final_duplicate_race_stops_create_and_retains_match"
        status: pass
      - kind: integration
        ref: "tests/test_publication.py#test_post_success_interruption_reconciles_one_issue"
        status: pass
    human_judgment: false
  - id: D5
    description: "Concurrent fresh callers converge on one dispatch, create, confirmed effect, and issue link; confirmed effects remain when remediation authority is revoked."
    requirement: OWN-01
    verification:
      - kind: integration
        ref: "tests/test_publication.py#test_concurrent_ensure_calls_converge"
        status: pass
      - kind: integration
        ref: "tests/test_publication.py#test_grant_freshness_blocks_remote_and_final_remediation_handoff"
        status: pass
    human_judgment: false

duration: 18min
completed: 2026-12-23
status: complete
---

# Phase 09 Plan 05: Bound Single-Dispatch Publication Summary

**Verified explicit public evidence now becomes one exact screened action that may dispatch once, reconcile indefinitely after uncertainty, and confirm one durable issue effect and link.**

## Performance

- **Duration:** 18 min
- **Started:** 2026-12-23T23:07:58Z
- **Completed:** 2026-12-23T23:25:58Z
- **Tasks:** 1
- **Files modified:** 3

## Accomplishments

- Added strict public report parsing with required Title, Affected, Steps, Expected, Actual, and Attribution facts sourced only from verified selected public rows.
- Added current contribution-policy validation for explicit no-template rules and policy-pinned structured forms, including canonical template digest, field mapping, choices, required options, labels, and fallback rejection.
- Added a canonical binding over exact marker-bearing bytes, destination, policy/template/attribution facts, caller audit evidence, registrar provenance/scope/freshness, completed investigation, selected sources, and search generation.
- Added durable prepared intent, final typed duplicate refresh, single-winner prepared-to-dispatching CAS, one fake-GitHub create, and recovery-only uncertain states.
- Added atomic verified effect, issue link, and confirmed outcome adoption plus final remediation-authority recheck that never discards the remote effect.

## Task Commits

1. **RED: Add failing publication recovery controls** — `a86948f` (test)
2. **GREEN: Create and reconcile bound issues** — `91defcb` (feat)
3. **Coverage: Pinned template rendering** — `9197a5d` (test)

## TDD Gate Compliance

- **RED:** `RED_EVIDENCE_OK` for `tests.test_publication#test_post_success_interruption_reconciles_one_issue`; the target failed on the planned missing dispatch state machine with successful collection and fake-GitHub setup.
- **GREEN:** The committed GREEN head passed the exact 123-test publication/remote/database gate in 60.05 seconds and all 7 CI-profile properties.
- **Final head:** The test-only template coverage head passed the unchanged 123-test gate under a bounded 180-second rerun and passed all 7 properties.

## Files Created/Modified

- `src/incedental/publication.py` — exact report rendering, canonical binding, prepared intent, final refresh, dispatch CAS, create/reconcile state machine, effect/link confirmation, and authority recheck.
- `tests/test_publication.py` — material mutation, rule/template, screening, crash, duplicate-race, lost-reply, reconciliation, grant freshness, and concurrency controls.
- `tests/test_publication_properties.py` — generated one-field binding mutation invariant.

## Decisions Made

- **[auto] Store exact intent in existing action evidence:** The schema already provides immutable action identity, binding digest, evidence JSON, version, and state; exact bytes and material provenance are persisted canonically there without another schema revision.
- **[auto] Possibly sent is irreversible:** Once the dispatch CAS commits, every retry is marker/identity reconciliation only, even if no marker is currently visible.
- **[auto] Confirm effect before response authority:** Verified issue identity, link, effect, and confirmation commit atomically. A later revoked/expired grant suppresses remediation authorization but never erases or reposts the issue.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The exact 123-test gate showed host timing variance: it passed in 60.05 seconds at the GREEN commit, exceeded the 90-second budget after the test-only template commit without showing a failure, then passed unchanged under a 180-second bound in 165.19 seconds. The CI-profile property command passed 7 tests in 11.08 seconds during the same final run.

## Verification

- RED classifier: `RED_EVIDENCE_OK`, 1 intended missing-state-machine assertion failure, zero collection/setup errors.
- Final bounded example gate: 123 passed in 165.19s (`test_publication`, `test_execute_remote`, `test_intake_db`).
- Earlier exact-budget GREEN gate: 123 passed in 60.05s.
- CI-profile properties: 7 passed; final recorded run completed in 11.08s.
- Focused publication fault matrix: 31 passed in 4.52s before the template-only coverage commit; the template test passed separately and the final aggregate gate included it.
- Static gates: Ruff lint passed, touched files were formatted, strict mypy passed across 21 source files, and `git diff --check` passed.
- Commit integrity: `a86948f`, `91defcb`, and `9197a5d` passed signing hooks and `git verify-commit`.
- Safety: all remote behavior used fake GitHub, all databases were disposable, fixtures described benign functional failures, and no live issue, release, migration, or offensive operation occurred.

## Known Stubs

None. The API intentionally accepts operator-controlled typed initial/final inventory callbacks; installed CLI/runbook wiring and end-to-end wheel acceptance are assigned to Plan 09-06.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 09-06 can exercise the registrar, routing, investigation, report, dispatch, recovery, and remediation handoff through the installed wheel and portable skill.
- Comment permission remains independent and no comment operation is performed here.
- Scheduling, budgets, leases, retry timing, and automatic overnight execution remain Phase 10 scope.

---
*Phase: 09-ownership-routing-and-github-publication*
*Completed: 2026-12-23*

## Self-Check: PASSED

All claimed files exist, all three signed task commits are ancestors of HEAD, the persisted ledger measures three task commits, and all five coverage deliverables have current passing automated evidence.
