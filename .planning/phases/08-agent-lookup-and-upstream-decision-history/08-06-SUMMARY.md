---
phase: 08-agent-lookup-and-upstream-decision-history
plan: "06"
subsystem: local-briefing
tags: [sqlite, cli, briefing, applicability, decision-policy, tdd]

requires:
  - phase: 08-01
    provides: engine-enforced read-only SQLite snapshots and shared issue lookup
  - phase: 08-03
    provides: strict scope applicability and conflict-preserving live decision policy
  - phase: 08-05
    provides: safe typed JSON/human local inspection patterns
provides:
  - bounded screened project and dependency briefing requests
  - deterministic read-only actionable and conflict-review issue summaries
  - profile-optional brief CLI with compact JSON and quiet empty human output
affects: [08-07, phase-10-agent-startup, incident-lookup-skill]

actuals:
  tokens: 10252
  tasks: 1
  commits: 2
plan_head_before: 09f66af47b3bddc30b28c9e66a229dced53842ea
plan_head_after: 437ff011c267964c16aebe2991aeaaef69dbaccc
commits: 2

tech-stack:
  added: []
  patterns:
    - normalize and screen one project with 1-32 explicit dependency tuples before opening SQLite
    - page exact target and ecosystem candidates through shared scope and live policy evaluation
    - stop after one extra actionable item to prove bounded output without hiding has_more

key-files:
  created: []
  modified:
    - src/incedental/lookup.py
    - src/incedental/cli.py
    - tests/test_lookup.py
    - tests/test_lookup_cli.py

key-decisions:
  - "Project identity is briefing context only: it never fills dependency version or revision coordinates and prior observations are not queried for authority."
  - "Repository identity takes precedence over display name, and an omitted dependency ecosystem matches only stored NULL ecosystem rows."
  - "Only live applicable sourced policy states become briefing items; conflicts remain review items with dated sources while lead, revoked, legacy-empty, and uncovered evidence remain quiet."

patterns-established:
  - "Brief request: strict duplicate-aware JSON -> shared normalization -> request screening -> existing-only read snapshot."
  - "Brief result: exact dependency tuple -> paged issue candidates -> strict scope -> live policy -> screened bounded typed output."

requirements-completed: [AGT-01, AGT-02, AGT-05]

coverage:
  - id: D1
    description: "A fresh project receives bounded actionable guidance only for explicitly declared dependency coordinates, while unrelated, unaffected, and split project evidence remain quiet."
    requirement: AGT-01
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_filters_project_and_version_and_is_quiet_when_empty"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_project_context_and_dependency_evidence_do_not_mix"
        status: pass
    human_judgment: false
  - id: D2
    description: "Briefing requires every constrained version or revision dimension, honors live bindings, and withholds disputed actions while retaining attributed conflict review evidence."
    requirement: AGT-02
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_unknown_version_requires_version_independent_evidence"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_conflict_withholds_disputed_action_and_extra_revision_is_safe"
        status: pass
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_respects_revision_and_live_bindings"
        status: pass
    human_judgment: false
  - id: D3
    description: "The local brief command is profile-optional, deterministic, read-only, compact in JSON, and emits no human text when no guidance applies."
    requirement: AGT-05
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_is_bounded_deterministic_and_read_only"
        status: pass
      - kind: integration
        ref: "tests/test_lookup_cli.py#test_brief_cli_json_and_quiet_human"
        status: pass
    human_judgment: false
  - id: D4
    description: "Applicable workarounds and fixes remain independent, and upgrade advice appears only for a known relevant release."
    requirement: AGT-01
    verification:
      - kind: integration
        ref: "tests/test_lookup.py#test_brief_shows_workaround_and_fix_independently"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-12-14
status: complete
---

# Phase 08 Plan 06: Project-Scoped Dependency Briefing Summary

**A screened offline `brief` command now returns bounded live guidance for explicit project dependency tuples without creating occurrences, borrowing coordinates, or touching remote services**

## Performance

- **Duration:** 12 min
- **Started:** 2026-12-14T19:07:00Z
- **Completed:** 2026-12-14T19:19:25Z
- **Tasks:** 1
- **Files modified:** 4

## Accomplishments

- Added strict 256 KiB briefing input with one project, 1-32 normalized dependency tuples, duplicate rejection, repository precedence, and request screening before database access.
- Added stable paged issue selection that requires exact target/ecosystem and every constrained coordinate, then includes only live sourced policy, independent workaround/fix guidance, or attributed conflict review evidence.
- Added profile-optional `brief` CLI routing with a 1-32 result limit, compact machine-readable JSON, escaped concise human guidance, explicit unavailable errors, and zero stdout for an empty human briefing.

## Task Commits

The TDD task was committed atomically:

1. **RED: Add failing briefing controls** - `0fbefb9` (test)
2. **GREEN: Add scoped dependency briefing** - `437ff01` (feat)

## Files Created/Modified

- `src/incedental/lookup.py` - Brief request/item/result models, strict parser, paged read-only candidate selection, shared applicability/policy filtering, and bounded screening.
- `src/incedental/cli.py` - Profile-optional `brief` parser, typed JSON output, escaped actionable human output, quiet-empty behavior, and safe unavailable handling.
- `tests/test_lookup.py` - Seven named project/version, conflict, binding, bounds, split-evidence, fix/workaround, and no-mutation controls.
- `tests/test_lookup_cli.py` - Compact JSON parity and quiet successful empty-human command control.

## Decisions Made

- Treat supplied project repository/name/revision only as the current briefing context. Dependency authority comes exclusively from each supplied dependency tuple; project history and project revision cannot fill missing dependency coordinates.
- Normalize dependencies through the shared matcher, require exact stored ecosystem identity, and match an omitted ecosystem only to a stored NULL ecosystem.
- Preserve policy independence: a fix does not retire an applicable workaround, and an authoritative conflict emits dated source summaries but no suppression, guidance, or disputed fix action.

## TDD Gate Compliance

- **RED:** `0fbefb9` committed every named behavior control before production changes. The JUnit classifier returned `RED_EVIDENCE_OK` for `tests.test_lookup#test_brief_filters_project_and_version_and_is_quiet_when_empty`.
- **Semantic assessment:** Valid intentional RED. The named target collected and executed, then failed its planned assertion because `BriefingRequest` was absent; no import, fixture, setup, teardown, syntax, or unrelated test failed.
- **GREEN:** `437ff01` added the minimum read-only briefing service and CLI after RED. Git ancestry verifies GREEN descends from RED.
- **REFACTOR:** No separate refactor commit was needed; Ruff reports all 61 files already formatted.

## Verification

- Plan suite at exact HEAD `437ff011c267964c16aebe2991aeaaef69dbaccc`: 35 passed in 5.73s.
- Static gates: Ruff lint passed, Ruff formatting passed across 61 files, and strict mypy passed across 55 source files.
- No-mutation control compares database/sidecar bytes, mode, size, mtime, inode, schema identity/table names, and issue/observation/decision counts before and after briefing.
- Empty/unrelated/unknown-coordinate controls return zero items; human mode writes zero stdout; the bounded control returns 2 of 3 deterministic items with `has_more: true`.
- Graphify AST refresh with `GRAPHIFY_BACKEND=none` produced 4,459 nodes and 9,870 edges. It resolves `main -> _run_brief -> brief_issues`; its dynamic-module test edge is absent and `rg` reports the exact test call rather than inventing an edge.
- The repository-wide pytest suite remains intentionally deferred to the Phase 08 end gate per the phase handoff; this plan's specified bounded suite and all static gates ran successfully.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Graphify's deterministic AST refresh succeeded with semantic extraction disabled as documented. Its structural extractor does not infer the dynamic `importlib` test call, so that graph miss is reported explicitly above.

## Known Stubs

None. The modified-file scan found no placeholders, TODO/FIXME markers, skipped tests, or empty UI-facing values.

## Authentication Gates

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 08-07 can teach the portable skill to call `brief` optionally before the mandatory diagnostic-specific `check`, then record only actually observed defects through `log`.
- The current branch graph is refreshed, the TDD sequence is complete, and all plan-scoped automated gates pass.
- No blockers remain.

## Self-Check: PASSED

- All four plan-owned source/test files and this summary exist.
- RED `0fbefb9` and GREEN `437ff01` are signed ancestors of current HEAD in the required order.
- The persisted plan ledger measures exactly two task commits from `09f66af` through `437ff01`.

---
*Phase: 08-agent-lookup-and-upstream-decision-history*
*Completed: 2026-12-14*
