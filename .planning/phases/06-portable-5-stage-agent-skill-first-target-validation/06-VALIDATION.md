---
phase: "06"
slug: portable-5-stage-agent-skill-first-target-validation
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-11"
---

# Phase 06 — Validation Strategy

## Test Infrastructure

| Property | Value |
|---|---|
| Framework | pytest |
| Config | `pyproject.toml` |
| Quick run | `uv run --locked pytest -q tests/test_skill_contract.py tests/test_gsd_core_profile.py tests/test_first_target_validation.py` |
| Full suite | `uv run --locked pytest -q` |
| Static checks | Ruff lint, Ruff format check, strict mypy, Git diff check |

## Sampling Rate

Run the affected automated check after each task. Run the full suite after each wave and before acceptance.

## Per-Task Verification Map

| Requirement | Expected behavior | Test type | Automated command | Status |
|---|---|---|---|---|
| SKILL-01 | Pinned evidence, open and closed searches, selective approval and preview before an authorized write | Contract and offline integration | `uv run --locked pytest -q tests/test_skill_contract.py` | Passed |
| SKILL-02 | Existing loader accepts the example with public repository slugs and neutral paths | Unit | `uv run --locked pytest -q tests/test_gsd_core_profile.py` | Passed |
| SKILL-03 | Simulated read-only run preserves bytes, reports exact mirrors and blocks invalid or ambiguous input | Offline integration | `uv run --locked pytest -q tests/test_first_target_validation.py` | Passed |
| SKILL-03 | Actual incident log and mirror mappings verified through the skill's read-only procedure | Live acceptance | Validate the sanitized evidence with the offline report controls | Passed |

## Wave 0 Requirements

- [x] Add skill contract checks.
- [x] Add example-profile loader and privacy checks.
- [x] Add offline first-target controls using the existing fake GitHub CLI patterns.
- [x] Pair each claimed guard with a passing case and a targeted failing case.

## Manual-Only Verifications

Run the first-target workflow with a private local profile. Record the pinned commit, aggregate counts, PII result, verified upstream mappings for fork issues #1–#10, the GitHub read operations, and equality of the original log bytes. Stop at preview or document the hold. Keep the raw log, drafts, and operator-specific configuration local.

## Validation Sign-Off

- [x] Each planned task names an automated check or identifies its live dependency.
- [x] Offline controls pass.
- [x] Full suite and static checks pass.
- [x] Live result is recorded with its evidence and scope.
- [x] Validation reviewed and frontmatter updated.

**Validation:** Passed at `537e57f`.

The actual live ledger passed with the expected source revision explicitly bound to the run. The locked suite recorded 825 passes, four opt-in skips, and 17 passing subtests. The isolated failure controls also ran against the actual evidence. [Live evidence](06-FIRST-TARGET-VALIDATION.md) · [Re-review](06-RE-REVIEW.md)

## Validation Audit 2026-12-12

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
