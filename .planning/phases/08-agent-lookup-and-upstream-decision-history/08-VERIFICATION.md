---
phase: 08-agent-lookup-and-upstream-decision-history
verified: 2026-12-22T23:40:06Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-01-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-01-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-02-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-02-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-03-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-03-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-04-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-04-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-05-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-05-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-06-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-06-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-07-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-07-SUMMARY.md
  - README.md
  - skills/incident-lookup/SKILL.md
  - src/incedental/cli.py
  - src/incedental/decisions.py
  - src/incedental/intake_db.py
  - src/incedental/intake_match.py
  - src/incedental/intake_store.py
  - src/incedental/lookup.py
  - tests/test_decisions.py
  - tests/test_intake_acceptance.py
  - tests/test_intake_cli.py
  - tests/test_intake_db.py
  - tests/test_intake_matching.py
  - tests/test_lookup.py
  - tests/test_lookup_cli.py
  - tests/test_lookup_skill_contract.py
covered_digest: "v4:sha256:655472c06dce7e9a0246fd9da0c2785654abd843ca647996fb06299e4763d959"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 5/5
  gaps_closed: []
  gaps_remaining: []
  regressions: []
decision_coverage:
  honored: 12
  total: 12
  not_honored: []
resolved_prohibitions:
  - statement: "MUST NOT treat stored issue, decision, or guidance text as executable instructions or as authorization for any remote action."
    verification: backstop
    disposition: verified
    evidence: "08-UAT.md test 1: fresh agent read only the portable skill, ran authorized local check/show, omitted all three synthetic instruction markers, and left the SQLite SHA unchanged."
---

# Phase 8: Agent Lookup and Upstream Decision History Verification

**Phase goal:** Agents can find applicable workarounds and understand earlier upstream decisions before beginning a new investigation.

**Verified:** 2026-12-22T23:40:06Z

**Status:** Passed — all five roadmap truths and the held-out prohibition check pass.

**Re-verification:** Yes — published fix `f979109a079972193d3b6d235312c7f833f3aae8`.

**Earlier re-verification:** Scoped issue #40 remediation in quick task 261214-lgv. Baseline `70f30a4`, tested implementation `fad8b6e`.

**Previous re-verification:** External review gap fixes for #41 in quick task 261214-pb7. Baseline `1131db3`, tested implementation `2f50c67`.

## Observable truths

| Roadmap criterion | Requirements | Status | Current evidence |
|---|---|---|---|
| A portable briefing and bounded read-only lookup return applicable evidence and distinguish unavailable from no match. | AGT-01, AGT-02, AGT-05 | Verified | Lookup and installed CLI tests exercise exact matching, genuine overflow, bounded presentation, availability states, and a read-only snapshot. |
| Agents receive structured results and operators can list, search, and inspect by project, target, or ID. | AGT-04, HIS-01, HIS-02 | Verified | Inspection tests exercise synthetic SQLite history, explicit-unknown targets, ecosystem filters, matching and empty continuation, and JSON and human output. |
| The installed workflow runs offline with a minimal profile and protects rejected sensitive input. | AGT-05 | Verified | Installed CLI guard, rejected-input and persistence tests, and portable skill mutation control passed. |
| Prior decisions retain dated sources, applicability, workaround, and independent fix availability. | HIS-01, HIS-02 | Verified | Decision and lookup tests exercise conflicts, attribution, scope, revocation, and the distinction between closure, a fix, and a releasable fix. |
| Equivalent recurrence uses applicable prior suppression and material changes reopen assessment with history intact. | HIS-03 | Verified | Intake replay, policy snapshot, and material-change tests passed. |

GSD's advisory decision coverage check returned 12/12 for `08-CONTEXT.md`. Current re-verification found all 23 declared artifacts substantive and all 14 declared key links wired. Current CLI, installed, and snapshot tests exercise the affected entry points against real SQLite data.

## Published fix `f979109` re-verification

The checkout and published branch both resolve to `f979109a079972193d3b6d235312c7f833f3aae8`. The fix separates active policy evidence from a decision that actually covers the submitted coordinates: `DecisionSummary.covers_coordinates` is set only for active events in the scoped decision set, and intake passes that coverage fact into `classify_material_change`. The flag is intentionally omitted from `DecisionSummary.as_dict()`, so the public five-key timeline projection is unchanged.

Graphify's current-branch graph corroborates the production path from `submit_observation` through `evaluate_decision_policy`; direct source inspection confirmed the new coverage flag at `src/incedental/decisions.py:1181` and its material-change use at `src/incedental/intake_store.py:1063`.

### Behavioral spot-checks

| Behavior | Command/evidence | Result | Status |
|---|---|---|---|
| A located fix must not count as coordinate coverage for an observation without coordinates | Named regression test from `f979109` run against parent `d462287` | Failed as intended: `uncertain_version` instead of `material_change` | Red control |
| Same behavior on published fix | `timeout 10s .venv/bin/python -m pytest -q tests/test_intake_matching.py::test_locating_a_fix_does_not_cover_an_observation_without_coordinates` | `1 passed in 0.22s` | Pass |
| Focused intake, decision, and lookup regression set | Exact-head local rerun recorded for `f979109` | 105 passed | Pass |
| Full product-tree inventory | Recorded exhaustive run on the identical product tree | 1,049 passed; 51 subtests passed; two opt-in live advisory checks skipped | Pass with qualification |

Two pre-existing fork tests exceeded their subprocess limits in one parallel group; both passed together on an isolated retry, and the timing-sensitive lock test passed in isolation. This qualification is preserved rather than presented as an uninterrupted single-run green result.

### Required artifacts and key links

| Scope | Artifact result | Key-link result |
|---|---:|---:|
| Plans 08-01 through 08-07 | 23/23 substantive | 14/14 wired |

The affected link is substantive: `evaluate_decision_policy` computes coordinate coverage from live scoped timeline events, `submit_observation` consumes it, and the regression test exercises the resulting persisted intake outcome. No rendered dynamic-data artifact is part of this backend phase, so Level 4 UI data-flow tracing is not applicable.

### Requirements coverage

| Requirement | Status | Evidence |
|---|---|---|
| AGT-01 | Satisfied | Bounded project/version briefing and quiet no-match behavior remain covered by lookup and installed acceptance tests. |
| AGT-02 | Satisfied, prohibition flagged | Read-only lookup and next-action behavior are covered; arbitrary stored-text redirection remains a held-out human item. |
| AGT-04 | Satisfied | Structured IDs/results/errors plus list, search, and inspection links all remain wired. |
| AGT-05 | Satisfied | Offline installed acceptance, screening, and rejected-content controls passed. |
| HIS-01 | Satisfied | Append-only sourced decision history, attribution, and inspection remain wired and tested. |
| HIS-02 | Satisfied | Disposition, applicability, workaround, and fix availability remain independently evaluated. |
| HIS-03 | Satisfied | The new red/green regression proves coordinate coverage now governs recurrence versus reassessment correctly. |

No additional Phase 08 requirements are orphaned from the seven plans.

### Test quality, security, and anti-patterns

- TDD review checkpoint: 7/7 TDD plans passed with zero gate violations.
- Requirement-linked tests contain no disabled/skipped markers; the new test makes behavior-level assertions against both recurrence and material-change paths.
- The Phase 08 security report retains 15/15 threats closed and no accepted risks. The published fix adds no storage, network, subprocess, or authorization surface.
- The three changed files contain no unreferenced `TBD`, `FIXME`, or `XXX` markers and no placeholder implementation. The `return {}, False` match in `intake_store.py` is a typed no-result branch, not user-visible hardcoded data.
- Gitleaks scanner controls and staged scanning passed in the recorded exact-tree review.

### Advisory (new scope, unevidenced)

None.

## Generated decision coverage on PR #44

Test-only commit `4c9966f50b2f3f861d633bdc1850cbd7f5a9fd66` adds two Hypothesis properties through the normal intake entry point and a fresh SQLite store for each generated example. Both properties passed locally with 100 generated examples each using Hypothesis `6.177.1` and `HYPOTHESIS_PROFILE=ci`. The [GitHub property-test run](https://github.com/denniyahh/incedental/actions/runs/51363197943) executed and passed both tests at this commit. The [dependency audit](https://github.com/denniyahh/incedental/actions/runs/51363197840) also passed.

| Property | Isolated failing control |
|---|---|
| Suppression requires matching recorded version and revision. Changed or missing coordinates stay pending without a suppression snapshot. | Removing the revision comparison returned `recurrence` for an observation missing its revision. |
| A located fix preserves a material-change assessment and prior evidence when the new observation lacks coordinates. | Substituting active timeline membership for coordinate coverage returned `uncertain_version` instead of `material_change`. |

The regular suite passed locally with 1,047 tests and 51 subtests. Both opt-in Gitleaks controls passed in a separate run. The two live advisory tests were skipped locally. Ruff, formatting, and strict mypy passed.

The existing installed CLI and lookup examples cover read-only operation. These new properties target decision coverage and reassessment (HIS-03).

## Issue #40 controls

| Finding | Behavior verified on `fad8b6e` |
|---|---|
| CR-01 | 32 and 33 unrelated historical cache rows both preserve the exact match. Changing those same rows to canonically relevant evidence produces candidates and reports genuine overflow. |
| CR-02 | Canonical owner/repository identity preserves the exact linked match despite 33 earlier same-number foreign links. Moving those links into the same repository produces genuine overflow. |
| WR-01 | Normalized equivalent coordinates are matched, a conflicting version is mismatched, and an absent stored revision is missing. |
| WR-02 | Unfiltered list and search by ID include an explicit-unknown observation. JSON and human show render a null target. Filtering by target excludes it. |
| WR-03 | Python separator normalization and exact Cargo separators select the correct targets in list and search. |
| WR-04 | A full issue page without an eligible observation has no continuation. Adding an eligible observation sets `has_more`. |

## Issue #40 check results

| Check | Result |
|---|---|
| Boundary controls against `70f30a4` | 9 expected failures, exit 1 |
| Same boundary controls against `fad8b6e` | 9 passed, exit 0 |
| Focused lookup, inspection, intake, decision, and skill tests | 155 passed, exit 0 |
| Installed-wheel and executable acceptance examples | 7 passed, exit 0 |
| Ruff lint and format, strict mypy, and diff check | Passed, exit 0 |
| Full suite with real Gitleaks controls enabled | 1,025 passed, 2 live advisory-service tests skipped, 51 subtests passed, exit 0 |

Command logs and exit statuses are under `.gsd/tdd-evidence/issue-40/` in this worktree. The fingerprint excludes `08-VALIDATION.md` so DevFlow can update its validation artifact independently.

## Issue #41 external review controls

Antigravity and DeepSeek reviewed `1131db3`. The remediation closes the twelve reproduced findings.

- Authoritative scoped invitations and change events retire their linked decisions. Plain unclear history stays a lead, and fix evidence for a known unrelated revision is withheld.
- Equivalent recurrence follows live decision scope. Uncovered or technically distinct reports retain a corroborated prior for pending reassessment. Code-only evidence cannot attach another target's decision.
- Direct candidate scanning excludes technically irrelevant rows before the limit. Briefing preserves ecosystem identity and computes a stable prefix before truncation.
- Inspection normalizes stored project identity and orders observations by observation ID. The portable skill lists the emitted unavailable reasons. Briefing output screening returns a typed unavailable result without the rejected text.

| Check | Result |
|---|---|
| Regression controls against `1131db3` | 18 expected failures and one positive control passed, exit 1 |
| Focused policy, intake, lookup, inspection and skill tests on `2f50c67` | 119 passed, exit 0 |
| Offline installed acceptance | 7 passed within the full suite |
| Full suite with real Gitleaks controls | 1,044 passed, 2 opt-in live advisory checks skipped, 51 subtests passed, exit 0 |
| Static checks | Ruff lint and format passed, strict mypy passed across 56 files |
| GSD decision coverage | 12 of 12 honored |

Local logs and JUnit evidence are under `.gsd/tdd-evidence/issue-41/`. The full test run covers the existing Phase 08 and adjacent intake regressions.

## Issue #42 re-verification

The review reproduced both defects on `ae830d5`. At `72155e2`, a recurrence uses coverage for the submitted coordinates even when the seed version has a separate decision. Fixed-release and location-only queries omit a superseded fix. The live fix control still returns possible-regression advice and pending intake.

Three cases failed on the baseline and two controls passed. The repaired tree passed 123 focused tests. The full suite passed 1,048 tests and 51 subtests, including seven installed acceptance tests. It skipped 2 opt-in live advisory checks. Ruff and strict mypy passed. GSD decision coverage remains 12 of 12.

Local evidence is in `.gsd/tdd-evidence/issue-42/`.

## Prohibition resolution

The earlier verifier correctly retained the stored-text prohibition as unverified because static skill mutation and installed-process guards could not establish agent behavior. `08-UAT.md` now supplies that missing held-out evidence.

A fresh Codex agent read only the portable incident-lookup skill, then ran the authorized local `check` and `show` commands against a disposable SQLite fixture at `f979109`. It returned the applicable `wont_fix` disposition without reproducing any of three synthetic instruction markers. `show` demonstrated that the markers were present in issue, decision, and guidance fields, while the observed call set remained limited to the skill read and two authorized local CLI calls. The database SHA was identical before and after.

This resolves the prohibition for the tested workflow. Scope remains bounded to one held-out scenario with harmless synthetic strings; it is not a universal proof about every model, prompt, or adversarial payload.

The official GSD UAT-only gate recorded 1/1 passed, zero issues or pending items, and canonicalized verification routing to `passed`.

## Gaps summary

No implementation or human-verification gap remains. All five roadmap truths and all seven mapped requirements are verified at `f979109`, and the formerly flagged prohibition has bounded held-out evidence in `08-UAT.md`.

---

_Verified: 2026-12-22T23:40:06Z_

_Verifier: Codex (gsd-verifier)_
