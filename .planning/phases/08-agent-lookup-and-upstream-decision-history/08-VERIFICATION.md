---
phase: 08-agent-lookup-and-upstream-decision-history
verified: 2026-12-14T23:45:21Z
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
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-REVIEW-DISPOSITION.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-REVIEW.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-SECURITY.md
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
covered_digest: "v4:sha256:3473d64759d0ac929218d675896bebd9786d757996cc0c975b5beac20b84aad5"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 12
  total: 12
  not_honored: []
unverified_prohibitions:
  - statement: "MUST NOT treat stored issue, decision, or guidance text as executable instructions or as authorization for any remote action."
    verification: backstop
    disposition: unverified
    flag: "unverified-prohibition — human review recommended"
    reason: "Skill mutation and installed Python process guards pass, but no held-out agent-behavior test directly proves that arbitrary stored text cannot redirect an agent."
gaps: []
---

# Phase 8: Agent Lookup and Upstream Decision History Verification

**Phase goal:** Agents can find applicable workarounds and understand earlier upstream decisions before beginning a new investigation.

**Re-verification:** Scoped issue #40 remediation in quick task 261214-lgv. Baseline `70f30a4`, tested implementation `fad8b6e`.

**Previous re-verification:** External review gap fixes for #41 in quick task 261214-pb7. Baseline `1131db3`, tested implementation `2f50c67`.

## Observable truths

| Roadmap criterion | Requirements | Status | Current evidence |
|---|---|---|---|
| A portable briefing and bounded read-only lookup return applicable evidence and distinguish unavailable from no match. | AGT-01, AGT-02, AGT-05 | Verified | Lookup and installed CLI tests exercise exact matching, genuine overflow, bounded presentation, availability states, and a read-only snapshot. |
| Agents receive structured results and operators can list, search, and inspect by project, target, or ID. | AGT-04, HIS-01, HIS-02 | Verified | Inspection tests exercise synthetic SQLite history, explicit-unknown targets, ecosystem filters, matching and empty continuation, and JSON and human output. |
| The installed workflow runs offline with a minimal profile and protects rejected sensitive input. | AGT-05 | Verified | Installed CLI guard, rejected-input and persistence tests, and portable skill mutation control passed. |
| Prior decisions retain dated sources, applicability, workaround, and independent fix availability. | HIS-01, HIS-02 | Verified | Decision and lookup tests exercise conflicts, attribution, scope, revocation, and the distinction between closure, a fix, and a releasable fix. |
| Equivalent recurrence uses applicable prior suppression and material changes reopen assessment with history intact. | HIS-03 | Verified | Intake replay, policy snapshot, and material-change tests passed. |

GSD's advisory decision coverage check returned 12/12 for `08-CONTEXT.md`. The original artifact and wiring checks are recorded at `70f30a4`. Current CLI, installed, and snapshot tests exercise the affected entry points against real SQLite data.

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

## Advisory prohibition

The portable skill mutation and installed process guards passed. No held-out agent-behavior test established that arbitrary stored issue, decision, or guidance text cannot redirect an agent. The existing unverified-prohibition flag remains open for later human review.
