---
phase: 06-portable-5-stage-agent-skill-first-target-validation
plan: "01"
subsystem: workflow
tags: [agent-skill, incident-triage, github, pii, tdd]
requires:
  - phase: 05-github-cli-wrapper-plan-executor-unified-cli
    provides: digest-bound approval execution, mirror inventory, recovery markers, and dry-run-first CLI
provides:
  - portable five-stage incident-triage skill over the existing public CLI
  - loader-verified, PII-free gsd-core example profile
  - mutation-tested safety, authorization, and tracked-content contracts
affects: [06-02, 06-03, first-target-validation]
actuals:
  tokens: 6770
  tasks: 2
  commits: 3
plan_head_before: 80d67c2498ce7a1a1b4e415c1d6e859f39f4667e
plan_head_after: 5de63bddeffd237c15910529965f4a69d185d556
tech-stack:
  added: []
  patterns: [host-neutral bounded workers, one ordered approval table, loader-backed tracked examples]
key-files:
  created:
    - skills/incident-triage/SKILL.md
    - profiles/gsd-core.example.json
    - tests/test_skill_contract.py
    - tests/test_gsd_core_profile.py
  modified: []
key-decisions:
  - "Resolve one remote-confirmed immutable OID per run and inspect it only through read-only workers and isolated scratch state."
  - "Treat incomplete code, search, mirror, privacy, or preservation proof as HOLD; a complete read-only run may pass with HOLD(no_operator_selection)."
  - "Keep the tracked gsd-core profile neutral and require users to adapt an untracked private copy."
patterns-established:
  - "Safety clauses have isolated removal mutations, so their failing direction is checked."
  - "Tracked examples are validated by production loaders after temporary path adaptation."
requirements-completed: [SKILL-01, SKILL-02]
coverage:
  - id: D1
    description: Portable ordered five-stage workflow with pinned evidence, scoped searches, one review table, and a separate write authorization boundary
    requirement: SKILL-01
    verification:
      - kind: unit
        ref: tests/test_skill_contract.py
        status: pass
    human_judgment: false
  - id: D2
    description: Neutral gsd-core profile that loads after temporary path adaptation and rejects privacy/config mutations without echo
    requirement: SKILL-02
    verification:
      - kind: unit
        ref: tests/test_gsd_core_profile.py
        status: pass
    human_judgment: false
duration: 20min
completed: 2026-12-11
status: complete
---

# Phase 06 Plan 01: Portable Incident-Triage Skill and Profile Summary

**A host-neutral five-stage incident workflow now pins one immutable base, keeps uncertain evidence on HOLD, screens exact outbound payloads, and delegates every mutation to the existing approved executor.**

## Performance

- **Duration:** 20 min
- **Started:** 2026-12-11T23:19:50Z
- **Completed:** 2026-12-11T23:39:19Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Added an installable `incident-triage` skill with five ordered stages, six exact source-verdict values spanning five categories, and the `CREATE_NEW` / `ADD_EVIDENCE` / `LINK_ONLY` restrictions.
- Bound one ordered review table to marker-bearing payload screening, explicit selection, canonical approval sealing, preview, renewed approval after drift, and separate authorization for `--write`.
- Added a public gsd-core profile with neutral `~` paths, canonical incident fields, public repository slugs, documented label groups, and loader-backed privacy mutations.

## Task Commits

1. **RED: portable workflow and profile controls** — `71e85fa` (`test`)
2. **Task 1: portable five-stage incident-triage skill** — `290d46e` (`feat`)
3. **Task 2: neutral loader-verified gsd-core profile** — `5de63bd` (`feat`)

## Files Created

- `skills/incident-triage/SKILL.md` — imperative host-neutral workflow, HOLD routing, table contract, and approval/write boundary.
- `profiles/gsd-core.example.json` — neutral public first-target profile ready for private adaptation.
- `tests/test_skill_contract.py` — ordered-stage assertions plus 12 isolated safety-guard mutations.
- `tests/test_gsd_core_profile.py` — subprocess loader proof and redacted tracked-content mutation controls.

## Contract for Plan 06-02

The single ordered review table is:

`cluster | entry_count | evidence | verdict | upstream_action | fork_action | unavailable_reason`

Missing freshness, code evidence, open/closed search coverage, mirror coverage, privacy proof, or checkout-preservation proof is a resumable blocker and keeps the row non-executable. When all read-only proof is complete but no cluster has been explicitly selected, validation may pass with write disposition `HOLD(no_operator_selection)`. The Phase 06 live proof never invokes the write form, and preview is optional unless an already approved sealed selection exists.

The tracked example loads with:

- `upstream_repo`: `open-gsd/gsd-core`
- `fork_repo`: `denniyahh/gsd-core`
- `base_ref`: `upstream/next`
- `issue_template`: `.github/ISSUE_TEMPLATE/bug_report.yml`
- fields: `Status`, `GSD version`, `Produced by`, `Artifact`, `What was wrong`, `Evidence`, `Recurrence`
- label groups: `default`, `bug`, `enhancement`, `needs_repro`
- `min_version_for_active`: `1.22.0`

## TDD Gate Compliance

- **RED:** Both named unittest targets failed at their planned missing-artifact assertions. The canonical classifier returned `RED_EVIDENCE_OK` for `.gsd/tdd-evidence/06-01/red-skill.json` and `red-profile.json`; semantic inspection confirmed one target assertion failure each and no import, setup, fixture, syntax, or unrelated failure.
- **GREEN:** `tests/test_skill_contract.py` passed after the skill was added; `tests/test_gsd_core_profile.py` and existing schema tests passed after the neutral profile was added.
- **Sequence:** signed commit `71e85fa` is an ancestor of both signed GREEN commits `290d46e` and `5de63bd`.
- **REFACTOR:** none required.

## Verification

- Focused plan gate: 45 passed, 17 subtests passed.
- Full offline suite: 757 passed, 4 existing opt-in scanner/advisory tests skipped, 17 subtests passed.
- `uv run --locked ruff check`: passed.
- `uv run --locked ruff format --check`: 46 files already formatted.
- `uv run --locked mypy src`: passed with no issues in 13 source files.
- `git diff --check`: passed.
- Graphify: the sandboxed Gemini semantic refresh failed with connection errors and external retry was denied to prevent repository-content egress; `GRAPHIFY_BACKEND=none graphify . --update --no-viz` then refreshed the structural index successfully to 3,135 nodes and 6,731 edges.

## Decisions Made

- Used the host's generic parallel read-only worker mechanism rather than naming a particular agent runtime.
- Used a read-only remote resolution plus isolated scratch repository so freshness never mutates the operator checkout.
- Kept exact outbound payloads private and screened locally; only fixed safe evidence and reasons may enter workers, queries, the table, or tracked reports.

## Deviations from Plan

None — plan scope and behavior were implemented as written.

## Issues Encountered

- The first RED command reached a read-only global `uv` cache and failed before test execution. It was discarded as invalid evidence; rerunning with `UV_CACHE_DIR=/tmp/incedental-uv-cache` produced the intentional assertion failures accepted by the classifier.
- The requested generic `Codex GPT-6` trailer was rejected by the repository hook. The hook-established exact session model, `Codex GPT-6.2-sol`, was used on all signed commits per AGENTS.md.
- One convenience full-suite duplicate hit its 180-second timeout while the original suite was still running. The original suite later completed at exit 0 and is the recorded evidence above.

## Known Stubs

None.

## User Setup Required

None. Users copy the example to private configuration and adapt its neutral paths and PII patterns without tracking that copy.

## Next Phase Readiness

Plan 06-02 can use the exact table, HOLD contract, bounded worker schema, and loaded profile values above for offline first-target controls. No live GitHub mutation was performed.

## Self-Check: PASSED

All four plan artifacts and this summary exist. Signed commits `71e85fa`, `290d46e`, and `5de63bd` are ancestors of HEAD, and GSD evaluation scope resolves all three plan commits without missing or unreachable entries.

---
*Phase: 06-portable-5-stage-agent-skill-first-target-validation*
*Completed: 2026-12-11*
