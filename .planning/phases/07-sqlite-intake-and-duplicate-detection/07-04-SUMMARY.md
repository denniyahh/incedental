---
phase: 07-sqlite-intake-and-duplicate-detection
plan: "04"
subsystem: testing-documentation
tags: [sqlite, acceptance, wheel, cli, offline, tdd]
requires:
  - phase: 07-01
    provides: screened profile-optional SQLite intake and immutable replay receipts
  - phase: 07-02
    provides: transactional v1-to-v2 migration and interrupted-writer recovery
  - phase: 07-03
    provides: deterministic recurrence matching, pending evidence, and scoped guidance
provides:
  - installed-wheel offline acceptance across all four Phase 07 roadmap criteria
  - executable README intake payloads for confirmed and explicit-unknown reports
  - fail-closed child-command and network controls around installed CLI verification
affects: [08-agent-lookup-and-upstream-decision-history, phase-07-verification]
actuals:
  tokens: 7316
  tasks: 2
  commits: 3
plan_head_before: 5ebe64f9bcc5c049dc0b7a2e6f58e925efb32176
plan_head_after: 4b3d3e2fdeb79517152088c1a203dff8c084665a
tech-stack:
  added: []
  patterns: [wheel-first-acceptance, startup-offline-guard, executable-readme-payloads]
key-files:
  created:
    - tests/test_intake_acceptance.py
  modified:
    - README.md
key-decisions:
  - "Run acceptance through the disposable wheel console when available, with an exact current-worktree source override only for the repository suite's existing console wrapper."
  - "Load a test-only Python startup guard in every installed child and allow only the synthetic Git executable; prove blocked network and child-command controls before the passing intake path."
  - "Parse README JSON blocks directly in acceptance tests so documented fields and invocation forms cannot drift from the shipped CLI."
patterns-established:
  - "Installed acceptance records a guard-loaded marker and rejects any child command except the fixture Git executable."
  - "Documentation examples carry stable HTML markers and fenced JSON consumed verbatim by tests."
requirements-completed: [AGT-03, DUP-01, DUP-02, DUP-03, DB-01]
coverage:
  - id: D1
    description: The installed offline CLI proves durable concurrent intake, exact replay, conflict rejection, recurrence guidance, ambiguity retention, migration, recovery, and private evidence separation
    requirement: AGT-03
    verification:
      - kind: e2e
        ref: tests/test_intake_acceptance.py#test_installed_cli_resolution_acceptance
        status: pass
      - kind: e2e
        ref: tests/test_intake_acceptance.py#test_offline_intake_acceptance
        status: pass
      - kind: integration
        ref: tests/test_intake_db.py#test_failed_v2_statement_rolls_back_v1_schema_and_data
        status: pass
      - kind: integration
        ref: tests/test_intake_db.py#test_killed_uncommitted_writer_leaves_no_partial_rows
        status: pass
    human_judgment: false
  - id: D2
    description: README documents profile-free intake, all input forms, private storage, retry receipts, and executable confirmed and pending reports
    requirement: DB-01
    verification:
      - kind: integration
        ref: tests/test_intake_acceptance.py#test_readme_intake_examples_are_executable
        status: pass
    human_judgment: false
duration: 28min
completed: 2026-12-13
status: complete
---

# Phase 07 Plan 04: Installed Offline Intake Acceptance Summary

**A locally built wheel now passes fail-closed offline CLI acceptance for durable SQLite intake, while README reports execute verbatim as confirmed and explicit-unknown submissions.**

## Performance

- **Duration:** 28 min
- **Started:** 2026-12-13T15:20:07Z
- **Completed:** 2026-12-13T15:48:36Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Built the project wheel offline, installed it without dependencies into a disposable uv venv, and exercised its actual `incedental` console entry with a startup guard that blocks network and every child command except fixture Git.
- Proved concurrent distinct occurrences, exact replay, conflicting-key refusal, stable provenance, applicable guidance, target/operation separation, conflicting reference/fingerprint evidence, explicit-unknown pending receipts, v1 migration, and private/publishable separation through durable SQLite rows.
- Added README JSON examples that tests parse and submit through default stdin, `--input FILE`, and `--input -`, with documented database locations, retry identity, safe errors, and legacy-ledger coexistence.

## Task Commits

1. **Task 1 RED: missing installed-child offline guard** — `904ee42` (`test`)
2. **Task 1 GREEN: installed offline intake acceptance** — `90d4015` (`feat`)
3. **Task 2: tested local intake documentation** — `4b3d3e2` (`docs`)

## Files Created/Modified

- `tests/test_intake_acceptance.py` — wheel/worktree console resolution, offline startup guard, installed CLI scenario matrix, v1 migration fixture, privacy assertions, and executable README examples.
- `README.md` — local SQLite intake fields, commands, default/override paths, confirmed and explicit-unknown reports, retry receipts, screening, and cutover boundary.

## TDD Gate Compliance

- **Applicability:** `phase.tdd-applicable` returned `applicable: true`, `source: task_attribute`, `plan_type: execute`, and `config_tdd_mode: true`. The phase review table intentionally summarizes only `type:tdd` plans, so this task-level cycle is recorded here.
- **RED:** `test_installed_cli_resolution_acceptance` ran against the locally built wheel console and exited 1 only because the required offline-guard marker was absent after otherwise successful intake. The unchanged pytest JUnit report returned `RED_EVIDENCE_OK`; semantic inspection confirmed no collection, import, setup, teardown, or fixture fault. Signed commit `904ee42` contains the failing control.
- **GREEN:** the test-only acceptance harness added the startup guard, prohibited-operation controls, synthetic Git allowance, and complete scenario matrix. Signed commit `90d4015` is a descendant of `904ee42` and matches the executor's accepted GREEN subject pattern.
- **REFACTOR:** none required; Ruff format, lint, and strict mypy accepted the final test module.

## Verification

- Offline wheel build: `uv --no-cache --offline build` produced `incedental-0.1.0-py3-none-any.whl`; `uv pip install --no-deps` installed only that local first-party wheel into the disposable venv.
- Exact wheel acceptance after Task 2: **3 passed** in **5.72s**; the test bootstrap asserted `incedental.__file__` was inside the disposable wheel venv.
- Plan 02 fault controls: migration-statement rollback and killed-uncommitted-writer recovery both passed (**2 passed**).
- Exact committed HEAD `4b3d3e2fdeb79517152088c1a203dff8c084665a`: **921 passed, 4 skipped, 51 subtests passed** in **192.76s** under the 300-second bound.
- The four skips are existing opt-in checks: two dependency-audit cases require `INCEDENTAL_TEST_PIP_AUDIT=1`; two real Gitleaks controls require `INCEDENTAL_TEST_GITLEAKS=1`.
- Ruff lint: **passed**. Ruff format: **56 files already formatted**. Strict mypy: **no issues in 50 source files**.
- The authorized 600-second retry was not used because every integrated run completed within 300 seconds; the first completed run exposed only the new test harness selecting the stale root console package, and the exact-head rerun passed after using the approved current-worktree fallback.
- Persistent execution evidence is in `/tmp/incedental-07-04.MUlaJ2/`, including `final-exact-head-300.log`, `final-exact-head-300.meta`, and `final-exact-wheel-acceptance.log`.

## Decisions Made

- Acceptance must prove both the packaged entry point and CI-parity repository execution. The disposable wheel run uses wheel code exclusively; the normal suite may pair its existing console wrapper with an explicit current-worktree source path.
- The offline guard is test-only and fail-closed. It patches network and subprocess entry points before application import, records a load marker, and allows only the resolved fixture Git executable.
- README examples are executable contracts rather than illustrative snippets; fenced JSON is parsed directly and any syntax, schema, or interface drift fails acceptance.

## Deviations from Plan

None — plan scope and behavior were implemented as written. The plan explicitly allowed either the installed wheel or an exact current-worktree installation for acceptance; both paths were verified.

## Issues Encountered

- The first integrated run completed in 139.11s with 918 passed, 4 skipped, and only the three new acceptance tests failing because the root venv's console wrapper imported its stale installed package. The harness now detects that environment and supplies the exact current worktree source; the wheel-only path remains separately asserted. The final exact-head integrated run passed.
- During GREEN construction, the synthetic Git log initially wrote a literal separator and the frozen v1 fixture placed an ID in the wrong tuple slot. Both test-fixture errors were corrected before the GREEN commit; no production behavior changed.

## Known Stubs

None.

## Authentication Gates

None.

## User Setup Required

None — the workflow is offline, uses only the standard-library runtime, and installs no fetched dependency.

## Next Phase Readiness

- All four Phase 07 roadmap success criteria now have installed-entry executable verification.
- Phase 08 can consume the stable issue and observation IDs, pending reconciliation evidence, and applicable guidance established by Phase 07.
- No source files changed in Plan 07-04; the parent executor retains ownership of Graphify refresh and centralized STATE/ROADMAP/requirements updates.

## Self-Check: PASSED

`README.md`, `tests/test_intake_acceptance.py`, and this summary exist. Signed commits `904ee42`, `90d4015`, and `4b3d3e2` are ancestors of HEAD in the required task order. The RED classifier, exact wheel acceptance, coverage classifier inputs, and exact-head integrated gate all passed with the results recorded above.

---
*Phase: 07-sqlite-intake-and-duplicate-detection*
*Completed: 2026-12-13*
