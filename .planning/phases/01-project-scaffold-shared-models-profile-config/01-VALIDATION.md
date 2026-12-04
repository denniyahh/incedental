---
phase: "1"
slug: "project-scaffold-shared-models-profile-config"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-04"
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 (plus ruff 0.17.6, mypy 2.4.1 --strict) |
| **Config file** | pyproject.toml |
| **Quick run command** | `uv run pytest -q` |
| **Full suite command** | `uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src tests && uv run pytest -q` |
| **Estimated runtime** | ~1 seconds (pytest: 122 passed in 1.08s at audit) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest -q`
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 1 seconds (pytest alone; mypy adds a few seconds)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 1-01-01 | 01 | 1 | CONF-03 | T-1-02 | uv.lock resolves only from https://pypi.org/simple | static | `test -s uv.lock && ! rg -qP 'registry = "(?!https://pypi\.org/simple")' uv.lock` | ✅ | ✅ green |
| 1-01-02 | 01 | 1 | CONF-03 | T-1-SC | Operator vets locked packages before install | manual | — (blocking-human checkpoint, answered "approved") | n/a | ✅ green |
| 1-01-03 | 01 | 1 | CONF-03 | T-1-01 | `dependencies = []`, stdlib-only imports, with must-trip controls | unit | `uv run pytest tests/test_packaging.py -q` | ✅ | ✅ green |
| 1-02-01 | 02 | 2 | CONF-01 | T-1-07 | Valid profile reaches parse stub via module and console script | integration | `uv run pytest tests/test_cli.py -q -k parse_stub` | ✅ | ✅ green |
| 1-02-02 | 02 | 2 | CONF-01, CONF-02 | T-1-03, T-1-04, T-1-05, T-1-06, T-1-07 | Usage errors exit 1, malformed exit 2, no ANSI under FORCE_COLOR, stub unreachable on bad profile | integration | `uv run pytest tests/test_cli.py -q` | ✅ | ✅ green |
| 1-03-01 | 03 | 3 | CONF-01, CONF-02 | T-1-08, T-1-09, T-1-10 | RED: schema must-trip tests | unit | `uv run pytest tests/test_config_schema.py -q -k rejects` | ✅ | ✅ green |
| 1-03-02 | 03 | 3 | CONF-01, CONF-02 | T-1-08, T-1-09, T-1-10 | Unknown/duplicate keys, wrong types, empty strings rejected; all problems reported together | unit | `uv run pytest tests/test_config_schema.py -q` | ✅ | ✅ green |
| 1-04-01 | 04 | 4 | CONF-01, CONF-02 | T-1-11, T-1-12 | RED: format must-trip tests | unit | `uv run pytest tests/test_config_formats.py -q -k rejects` | ✅ | ✅ green |
| 1-04-02 | 04 | 4 | CONF-01, CONF-02 | T-1-11, T-1-12 | Roles, repo names, version, regexes validated; pattern text never echoed | unit | `uv run pytest tests/test_config_formats.py -q` | ✅ | ✅ green |
| 1-05-01 | 05 | 5 | CONF-02 | T-1-14, T-1-15 | RED: path must-trip tests | unit | `uv run pytest tests/test_config_paths.py -q -k "rejects or expands or normalises"` | ✅ | ✅ green |
| 1-05-02 | 05 | 5 | CONF-02, CONF-03 | T-1-14, T-1-15 | `~` expansion, relative paths rejected, template contained in checkout; phase gate | unit + gate | full suite command | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

RED-task rows (1-03-01, 1-04-01, 1-05-01) were expected to fail at their own commit; after GREEN the same selections pass.

---

## Wave 0 Requirements

Existing infrastructure covers all phase requirements.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Operator vets the locked dev-toolchain package set before install | CONF-03 | Package-legitimacy judgement (T-1-SC) is a human gate by design | Compare uv.lock package list against the approved set recorded in 01-01-SUMMARY.md |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 1s (pytest)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-04

## Validation Audit 2026-12-04

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
