---
phase: "05"
slug: github-cli-wrapper-plan-executor-unified-cli
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-10"
---

# Phase 05 — Validation Strategy

## Test Infrastructure

Use the existing pytest environment configured in `pyproject.toml` and locked by `uv.lock`. Each task uses a targeted command against synthetic plans, temporary logs and an offline GitHub CLI double. Run `uv run --locked pytest -q` at each wave boundary and before phase verification. Follow the repository’s Ruff and mypy gates.

## Sampling Rate

Capture a failing control before implementing each guard. Run the same targeted check after implementation and after a refactor. Keep targeted command feedback under 60 seconds where practical.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 05-01-01 | 01 | 1 | GHUB-02, GHUB-03 | T-05-01, T-05-03 | Bound targets, unchanged dry-run bytes, ordered and nonoverlapping selections, fail-closed scan and explicit local write | CLI | `uv run --locked pytest -q tests/test_execute.py tests/test_cli.py -k 'execute or link_only or subcommand_stub or stub_not_reached'` | Yes | Covered |
| 05-01-02 | 01 | 1 | GHUB-02, GHUB-03 | T-05-02 | Stable lock, read-only concurrent preview, hard-link preflight and interrupted CAS recovery | Process and filesystem | `uv run --locked pytest -q tests/test_execute.py tests/test_apply_status.py tests/test_atomic_write.py tests/test_write_guards.py` | Yes | Covered |
| 05-02-01 | 02 | 2 | GHUB-02, GHUB-03 | T-05-04–T-05-06 | Exact create stdin, UTF-8 and argv NUL controls, zero posts for hard-linked destination, and one create after a race or lost reply | Offline CLI | `uv run --locked pytest -q tests/test_execute_remote.py -k 'create or preflight'` | Yes | Covered |
| 05-02-02 | 02 | 2 | GHUB-02, GHUB-03 | T-05-04–T-05-07 | Scoped comment recovery, LINK_ONLY open and closed issue verification, and ordered partial failure | Offline CLI | `uv run --locked pytest -q tests/test_execute_remote.py tests/test_execute.py tests/test_pii.py` | Yes | Covered |
| 05-03-01 | 03 | 3 | GHUB-01 | T-05-08, T-05-11 | Complete paginated matches, exact integer boundaries and privacy-safe partial listing failure | Offline CLI | `uv run --locked pytest -q tests/test_fork_mirrors.py tests/test_cli.py -k 'mirror or subcommand_stub or stub_not_reached'` | Yes | Covered |
| 05-03-02 | 03 | 3 | GHUB-02, GHUB-03 | T-05-08–T-05-11 | Concrete mirror preview, exact configured labels, later-cluster transport controls and scoped recovery | Offline CLI | `uv run --locked pytest -q tests/test_execute_fork.py tests/test_fork_mirrors.py tests/test_execute_remote.py` | Yes | Covered |
| 05-03-03 | 03 | 3 | GHUB-02, GHUB-03 | T-05-01, T-05-09 | Producer fixture binds the exact selection and scans only outgoing fields | Offline CLI | `uv run --locked pytest -q tests/test_execute_fork.py -k 'producer or selective'` | Yes | Covered |

## Wave 0 Requirements

Use the existing pytest runner. Create fake GitHub CLI and temporary plan, profile and log fixtures in the tasks that first need them.

## Manual-Only Verifications

The Phase 05 behavior uses offline verification through the normal CLI. Live target validation belongs to Phase 06.

## Validation Sign-Off

- [x] Every task has an automated verification command.
- [x] Every guard has a control that fails before the guard is present.
- [x] Full regression suite and static checks pass.
- [x] Implementation verification evidence is recorded.

## Execution Evidence

The locked offline suite on `06373d8` exited 0 with 709 passes and four opt-in skips. The skipped cases cover live advisory-service queries and the standalone scanner harness. Ruff lint, Ruff format, and mypy passed on the same inputs. The scoped regression run against code and prior-phase tests unchanged from `707cb81` passed 587 tests across 22 paths, with four opt-in skips.

- Wave 1 proved exact approval binding, per-cluster checkpoint order and recovery, and bounded contention. Removing only lock acquisition from the second writer changed the outcome to an unsafe success. [Plan 05-01 execution record](05-01-SUMMARY.md)
- Wave 2 proved issue and comment recovery with exact process input, target checks, transport rejection, and an ordered partial batch. Isolated removal of the unique-marker and comment-parent guards each allowed an unsafe result. [Plan 05-02 execution record](05-02-SUMMARY.md)
- Wave 3 proved the later-page closed match, mirror reuse or creation, ambiguity and recovery, and the documented producer's selected subset and payload-only scan. First-page-only, ordinary-match recovery, and transient inventory-lag controls each failed on the expected assertion. [Plan 05-03 execution record](05-03-SUMMARY.md)

## Validation Audit 2026-12-11

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

## Review Remediation Evidence

The final integrated code at `cc9c9aa` passed 752 locked offline tests with four opt-in skips. The 46 targeted controls and static gates passed. The repair requires a digest-bound `status_label` in every approved envelope. [Review repair evidence](05-REVIEW-FIX.md)
