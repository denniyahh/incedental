---
phase: "07"
slug: sqlite-intake-and-duplicate-detection
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-13"
---

# Phase 07 — Validation Strategy

Use the current checkout's project virtual environment, pytest and isolated file-backed SQLite. All new tests are created by the owning task before its production change. Existing infrastructure needs no Wave 0 setup.

- After each task, run its bounded pytest command and capture the red and green outcomes for behavior changes.
- After each wave, run `timeout 300s .venv/bin/python -m pytest -q`. Review skipped tests and record their reasons.
- Before phase verification, also run `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .` and `.venv/bin/mypy src tests`.

| Task | Wave | Requirement | Threat | Automated verification |
|---|---:|---|---|---|
| 07-01-01 | 1 | AGT-03, DUP-01, DB-01 | T-07-01 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_cli.py tests/test_cli.py` |
| 07-01-02 | 1 | AGT-03, DUP-01 | T-07-01 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_cli.py tests/test_cli.py` |
| 07-02-01 | 2 | DUP-01, DB-01 | T-07-03 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_db.py tests/test_intake_cli.py` |
| 07-03-01 | 3 | DUP-01, DUP-02, DUP-03 | T-07-02 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_matching.py tests/test_intake_cli.py` |
| 07-04-01 | 4 | All five | T-07-04 | `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_acceptance.py` |
| 07-04-02 | 4 | All five | T-07-04 | Full suite, lint, format and typing commands above |

## Results

| Task | Status | Evidence |
|---|---|---|
| 07-01-01 | Covered | The CLI RED failed at the expected entry-point assertion. The first GREEN run passed 91 CLI tests. |
| 07-01-02 | Covered | The RED detected a Git call on replay. The 97-test GREEN run covered the unlocked lookup and winning-key recheck. |
| 07-02-01 | Covered | The migration RED observed v1. The 47-test GREEN run covered migration, rollback, interrupted writers, private paths, and concurrency. |
| 07-03-01 | Covered | The RED returned pending for an applicable reference. The 36-test GREEN run covered resolution, guidance screening, and candidate evidence. |
| 07-04-01 | Covered | The RED found the installed child's offline guard absent. Three tests passed against the locally built wheel, including the guard control and README examples. |
| 07-04-02 | Covered | At implementation commit `4b3d3e2`, 921 tests and 51 subtests passed. Four opt-in tests skipped. Ruff lint, formatting, and strict mypy passed. |

The Wave 3 integrated run timed out at 300 seconds. The Wave 4 integrated run completed in 192.76 seconds and covered the Wave 3 tests. After the review fixes in issue #36, implementation commit `7ec11b3` passed 928 tests and 51 subtests, with four skips, in 182.39 seconds. Ruff lint, formatting, and strict mypy passed again. All three acceptance tests also passed against an offline wheel built from `7ec11b3`. The four skips require the opt-in pip-audit and Gitleaks test settings. macOS execution remains unverified.

## Manual-Only

No phase requirement depends on manual validation. The complete intake suite ran on Linux. The prior native macOS run covered six database path cases.

## Validation Audit 2026-12-13

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

## Revision audit for #37

Validate ran on clean `6b76499`. All 79 intake tests passed. The four plans and summaries map six automated tasks to five requirements. No coverage gap or manual check remains.

| Tasks | Coverage confirmed |
|---|---|
| 07-01-01 and 07-01-02 | CLI submission, provenance, key conflicts, replay and distinct revision-only occurrences cover AGT-03 and DUP-01. SQLite persistence also covers DB-01. |
| 07-02-01 | Concurrent writes, recovery, upgrades and platform path selection cover DUP-01 and DB-01. Six path cases also passed on native Darwin. |
| 07-03-01 | The linked issue matrix, optional codes, malformed references, stored association, guidance and exact replay cover DUP-01 through DUP-03. |
| 07-04-01 and 07-04-02 | All three installed wheel controls passed. The unchanged code at clean `4cf977d` passed 940 Linux tests and 51 subtests with four scanner skips. Ruff and mypy passed. The unrelated Darwin profile fixture failure reproduced on the parent and is tracked in #38. |

In a disposable copy, editing this audit left verification passed. Editing intake_match.py then made verification stale and identified only that source file.

## Checkout audit at `40bff46`

All six task rows remain covered for AGT-03, DUP-01, DUP-02, DUP-03 and DB-01. The four intake suites passed all 79 tests on Linux, including the three offline CLI acceptance scenarios and the stale-read concurrency control. The sandboxed integrated run reached the 300-second limit and exited 124. The host run under the same limit exited 0 in 202.31 seconds with 940 tests and 51 subtests passing. Four opt-in pip-audit and Gitleaks cases were skipped. Ruff lint and formatting and strict mypy passed. This audit did not rerun macOS checks.
