---
phase: 07-sqlite-intake-and-duplicate-detection
plan: "01"
subsystem: database
tags: [sqlite, intake, cli, pii, provenance, tdd]
requires: []
provides:
  - profile-optional bounded JSON observation intake through the log CLI
  - private versioned SQLite schema with immutable receipts and separated evidence
  - exact submission-key replay, conflict rejection, and conservative recurrence matching
  - verified local Git provenance resolved outside the definitive writer lock
affects: [07-02, 07-03, 07-04, 08-agent-lookup-and-upstream-decision-history]
actuals:
  tokens: 15339
  tasks: 2
  commits: 4
plan_head_before: ec02e1be4059d104c9f205ba6c46b110e645ddf5
plan_head_after: c610629e2f9abdf4ac7a2b6afb06b8808c5765ba
tech-stack:
  added: []
  patterns: [screen-before-open, preliminary-read-before-git, writer-lock-recheck, immutable-receipt-replay]
key-files:
  created:
    - src/incedental/intake.py
    - src/incedental/intake_db.py
    - src/incedental/intake_store.py
    - tests/test_intake_cli.py
  modified:
    - src/incedental/cli.py
key-decisions:
  - "Hash canonical validated caller evidence without the submission key or discovered provenance, so retries survive transport formatting and HEAD changes while changed evidence conflicts."
  - "Resolve existing keys in a short supported-schema snapshot before Git, then recheck unseen keys under BEGIN IMMEDIATE after discovery."
  - "Enrich project fields only when every supplied repository identity field agrees with the credential-free canonical remote; record caller versus Git source per field."
patterns-established:
  - "Validation and all caller-string screening complete before SQLite is opened or a submission key can be claimed."
  - "SQLite application_id and user_version identify the private store; all schema and record writes occur in explicit bounded immediate transactions."
  - "Stored receipt bytes are immutable and are screened under current rules after the database lock is released."
requirements-completed: [AGT-03, DUP-01, DB-01]
coverage:
  - id: D1
    description: Profile-optional log CLI validates and screens bounded structured observations before private SQLite persistence
    requirement: AGT-03
    verification:
      - kind: integration
        ref: tests/test_intake_cli.py#test_log_accepts_and_replays_observation
        status: pass
      - kind: integration
        ref: tests/test_intake_cli.py#test_log_rejects_invalid_documents_before_database
        status: pass
      - kind: integration
        ref: tests/test_intake_cli.py#test_log_screening_rejection_claims_no_key_and_never_echoes_value
        status: pass
    human_judgment: false
  - id: D2
    description: Submission keys replay immutable receipts, reject changed evidence, and keep occurrences separate from canonical issues
    requirement: DUP-01
    verification:
      - kind: integration
        ref: tests/test_intake_cli.py#test_log_accepts_and_replays_observation
        status: pass
      - kind: integration
        ref: tests/test_intake_cli.py#test_git_discovery_rechecks_key_without_holding_writer_lock
        status: pass
    human_judgment: false
  - id: D3
    description: Private versioned SQLite storage separates caller diagnostics from explicit publishable text and retains stable IDs across reopen
    requirement: DB-01
    verification:
      - kind: integration
        ref: tests/test_intake_cli.py#test_log_accepts_and_replays_observation
        status: pass
      - kind: other
        ref: PYTHONPATH=$PWD/src timeout 300s /var/home/denniyahh/Github/incedental/.venv/bin/python -m pytest -q
        status: pass
    human_judgment: false
  - id: D4
    description: Matching Git provenance is discovered outside the writer lock and preserved unchanged on replay
    requirement: AGT-03
    verification:
      - kind: integration
        ref: tests/test_intake_cli.py#test_existing_key_replays_and_conflicts_without_running_git
        status: pass
      - kind: integration
        ref: tests/test_intake_cli.py#test_git_provenance_requires_matching_identity_and_preserves_supplied_revision
        status: pass
      - kind: integration
        ref: tests/test_intake_cli.py#test_git_provenance_stays_unknown_without_verified_remote
        status: pass
    human_judgment: false
duration: 31min
completed: 2026-12-13
status: complete
---

# Phase 07 Plan 01: SQLite Intake Tracer Summary

**A screened, profile-optional `log` command now commits private SQLite observations, returns immutable receipts on retry, and enriches only verified matching Git provenance outside the writer lock.**

## Performance

- **Duration:** 31 min
- **Started:** 2026-12-13T13:38:07Z
- **Completed:** 2026-12-13T14:09:38Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Added strict 256 KiB UTF-8 JSON intake with duplicate/unknown-field rejection, exact integer boundaries, trusted scanner labels, separate publishable-text screening, and safe JSON errors.
- Added a private version-one SQLite store with application metadata, explicit immediate transactions, stable UUIDs, immutable receipt bytes, separate issues/observations/publishable text/candidates, and exact-key replay.
- Added conservative exact recurrence matching and short-snapshot provenance flow that permits unrelated writers during Git discovery and resolves equal or conflicting race winners under the definitive lock.

## Task Commits

1. **Task 1 RED: screened SQLite intake controls** — `0146fbe` (`test`)
2. **Task 1 GREEN: screened local observation tracer** — `7429614` (`feat`)
3. **Task 2 RED: provenance replay control** — `badd994` (`test`)
4. **Task 2 GREEN: provenance and writer-lock ordering** — `c610629` (`feat`)

## Files Created/Modified

- `src/incedental/intake.py` — strict observation contract, caller/receipt screening, Git discovery, and log orchestration.
- `src/incedental/intake_db.py` — private path checks, SQLite connection, bounded writer transaction, metadata, and version-one schema.
- `src/incedental/intake_store.py` — preliminary replay snapshot, immutable receipts, conservative matching, and transactional persistence.
- `src/incedental/cli.py` — profile-optional `log --input FILE|- --db PATH` dispatch before the legacy profile gate.
- `tests/test_intake_cli.py` — subprocess, SQLite, screening, replay, provenance, detached-HEAD, and concurrent race controls.

## TDD Gate Compliance

- **Task 1 RED:** `test_log_accepts_and_replays_observation` executed and failed at the planned public return-code assertion because `log` was absent (observed exit 1, expected 0). The JUnit record `.gsd/tdd-evidence/07-01/red-task1.json` returned `RED_EVIDENCE_OK`; semantic inspection found no collection, fixture, syntax, import, or unrelated failure.
- **Task 1 GREEN:** the exact plan gate passed with 91 tests after CLI validation, screening, schema, replay, and matching were implemented. Signed commit `7429614` descends from RED commit `0146fbe`.
- **Task 2 RED:** `test_existing_key_replays_and_conflicts_without_running_git` executed through a real local Git fixture and failed only because the planted fake Git marker was written on replay. The JUnit record `.gsd/tdd-evidence/07-01/red-task2.json` returned `RED_EVIDENCE_OK`.
- **Task 2 GREEN:** 97 plan and legacy CLI tests passed after the short preliminary snapshot and definitive writer recheck were added. Signed commit `c610629` descends from RED commit `badd994`.
- **REFACTOR:** none required; Ruff formatting already accepted the GREEN implementation.

## Verification

- Task 1 tracer gate, repeated after its signed GREEN commit: **91 passed**, exit 0.
- Final plan gate: **97 passed**, exit 0.
- Full offline suite: **887 passed, 4 existing opt-in scanner/advisory tests skipped, 51 subtests passed**, exit 0 in 280.79 seconds.
- Ruff lint: **passed**.
- Ruff format check: **52 files already formatted**.
- Strict mypy over `src tests`: **passed with no issues in 46 source files**.
- Additional acceptance controls: outer-whitespace strong matching, target separation, invalid optional rollback, scanner-limit rollback, and current-rule receipt rejection/retry all **passed**.
- `git diff --check`: **passed** before each task commit.

## Decisions Made

- Canonical caller identity excludes the transport key and discovered Git enrichment. This preserves equal retry semantics across JSON formatting and later HEAD movement without allowing changed caller evidence.
- A supported existing store is inspected in one short read snapshot before Git. Unseen keys close that snapshot, discover and screen provenance, then recheck under `BEGIN IMMEDIATE` before any write.
- Supplied provenance always wins. Missing fields are filled only from a credential-free remote identity that agrees with every supplied repository/name field, and each persisted field records `caller` or `git` provenance.

## Deviations from Plan

None — plan scope and behavior were implemented as written.

## Issues Encountered

- The first GREEN run exposed that a supplied dependency revision still allowed issue creation when `dependency_version` was absent. The plan requires a missing version to remain pending, so the condition was corrected before the Task 1 commit and the full 91-test gate passed.

## Known Stubs

None.

## User Setup Required

None — local intake is profile-optional and uses only the Python standard library.

## Next Phase Readiness

Plan 07-02 can upgrade and stress the private store through the established application metadata, transaction, replay, and writer-lock seams. No live network, GitHub mutation, or external service was used.

## Self-Check: PASSED

All five plan files and this summary exist. Signed commits `0146fbe`, `7429614`, `badd994`, and `c610629` are ancestors of HEAD; GSD evaluation scope resolves all four plan commits, the measured ledger count is four, and coverage classification reports all four deliverables automatically covered.

---
*Phase: 07-sqlite-intake-and-duplicate-detection*
*Completed: 2026-12-13*
