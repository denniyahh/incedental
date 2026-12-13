---
phase: "07"
slug: sqlite-intake-and-duplicate-detection
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| 07-03-01 | 3 | DUP-02, DUP-03 | T-07-02 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_matching.py tests/test_intake_cli.py` |
| 07-04-01 | 4 | All five | T-07-04 | `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_acceptance.py` |
| 07-04-02 | 4 | All five | T-07-04 | Full suite, lint, format and typing commands above |

All behaviors here have automated verification plans. Record macOS execution only if a macOS runner is available. Mark unavailable coverage explicitly. The phase starts in draft until tests run.
