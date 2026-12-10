---
phase: "04"
slug: issue-template-renderer-fail-closed-pii-guard
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-10"
---

# Phase 04 — Validation Strategy

## Test Infrastructure

| Property | Value |
| --- | --- |
| Framework | pytest 9.2.0 |
| Configuration | `pyproject.toml` and `uv.lock` |
| Quick command | `uv run --locked pytest -q tests/test_template.py tests/test_pii.py tests/test_cli.py` after the paired test files exist |
| Full suite | `uv run --locked pytest -q` |
| Baseline | 481 tests passed in 50.13 seconds during pre-push verification of the Phase 3 base |

## Sampling Rate

Run the targeted command for each task after its RED and GREEN steps. Run the full suite, Ruff and strict mypy after each wave. Require the full suite before phase verification.

## Per-Task Verification Map

The planner assigns task and threat IDs once plans have been drafted.

| Requirement | Secure behavior | Automated command | Status |
| --- | --- | --- | --- |
| SAFE-01 | Complete scaffold for supported inputs, complete fallback for unsupported inputs, error on escaping path | `uv run --locked pytest -q tests/test_template.py tests/test_cli.py` | Passed on `8f81490` |
| SAFE-02 | Detect decoded outbound strings and stop on scanner errors without printing planted text | `uv run --locked pytest -q tests/test_pii.py tests/test_cli.py` | Passed on `8f81490` |
| SAFE-03 | Verify synthetic must-trip and must-pass controls alongside parser and atomic-write regressions | `uv run --locked pytest -q tests/test_pii.py tests/test_parser_entries.py tests/test_atomic_write.py tests/test_write_guards.py` | Passed on `8f81490` |

## Wave 0 Requirements

Create the renderer and scanner fixtures in their TDD tasks and exercise both commands through the CLI. The project already has a test runner.

## Manual-Only Verifications

The planned phase behaviors have automated checks. The repository has no `scripts/check-in-container.sh`; the local suite establishes the tested behavior in the local environment.

## Validation Sign-Off

- [x] Each task has an automated check.
- [x] Each detector and guard has a matched must-trip and must-pass case.
- [x] Parser and atomic-write controls pass with the complete suite.
- [x] Nyquist compliance verified.

**Approval** The operator approved the locked local gate. The complete suite passed all 564 tests, Ruff and strict mypy on `8f81490`.

## Validation Audit 2026-12-10

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
