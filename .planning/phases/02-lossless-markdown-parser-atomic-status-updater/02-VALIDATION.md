---
phase: "02"
slug: "lossless-markdown-parser-atomic-status-updater"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-06"
---

# Phase 02 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 (`[tool.pytest.ini_options]` in pyproject.toml) |
| **Config file** | pyproject.toml |
| **Quick run command** | per task: the `<automated>` commands in that task's `<verify>` block, which name only test files that exist at that commit |
| **Full suite command** | `uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src tests && uv run pytest -q` |
| **Estimated runtime** | ~15 seconds (unmeasured estimate) |

---

## Sampling Rate

- **After every task commit:** Run that task's own `<verify>` commands. A RED task expects pytest exit 1 with the exact `N failed, M deselected` summary its plan states (every target fails on its intended assertion, `DID NOT RAISE`, or the named exception; every control passes in its separate run). A GREEN task expects exit 0 with the stated `N passed` summary, then the full suite command.
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

Task IDs are assigned by the planner; this map lists the guard-level tests each requirement needs (must-trip and must-pass, per SAFE-03 and CONTEXT D-30).

| Req | Guard | Must-trip | Must-pass |
|-----|-------|-----------|-----------|
| PARSE-02 | fence | `## 2026-01-01 …` inside ````` is not an entry; `~~~` inside a backtick fence does not close it; a shorter closer does not close; ```` a\`b` does not open; a list-item fence never closed is an unclosed-fence error | the same heading outside the fence is an entry (count +1); a longer closer closes; a list-item fence's indented closer does not open a new fence, and the list item ending ends its fence |
| PARSE-02 | D-17 | `## Notes`, `## 2026-01-15999 y` and `## 2026-02-30 x` outside a fence → exit 2, stderr names line N | `## Notes` inside a fence → exit 0 |
| PARSE-02 | D-20 | two Status bullets in one entry → exit 2 naming the anchor and both lines | the same label in two entries → OK |
| PARSE-02 | field in fence | `- **Status:** x` inside a fenced block in an entry is not `status_line` | the same bullet outside the fence is |
| PARSE-02 | version | `unknown (phase 54.1 closed 2026-01-01)` → norm null | the five shapes in Pattern 5 give the listed pairs |
| PARSE-01 | anchor | different heading text → different anchor; duplicate heading → `-2` | NBSP vs space, NFD vs NFC, LF vs CRLF → same anchor; golden `a4eba87b` |
| PARSE-01 | spans/lossless | dropping one line from the reassembly makes bytes differ (control) | reassembly == original for LF, CRLF, BOM and no-final-newline fixtures |
| PARSE-01 | UTF-8 | `\xff` at byte K → exit 2 naming K | a valid multibyte heading parses |
| PARSE-03 | dry run read-only | the same input with `--write` changes the file (control) | dry run: bytes and `st_mtime_ns` unchanged, and it succeeds with the file at `0o444` (skip when `os.geteuid() == 0`) |
| PARSE-03 | diff no-EOL | targeted last line without newline → diff contains `\ No newline at end of file` | a middle-line target → no marker |
| PARSE-04 | CAS | `expected_status_raw` differing by one trailing space → `cas_mismatch`, file unchanged | exact match → applied |
| PARSE-04 | all-or-nothing | 1 valid + 1 unknown anchor → nothing written, `unknown_anchor` listed, exit 2 | 2 valid → both lines changed |
| PARSE-04 | re-read guard | a spy wraps `os.fsync` so its first call appends a byte to the target → `stale_file`, target keeps the appended byte, no temp left; a spy that adds a hard link on the first `os.fsync` → `hard_links`, both links keep the old bytes | unmodified target → replaced |
| PARSE-04 | symlink | control: a raw `os.replace` onto the link makes `is_symlink()` False | via `apply-status --write` the link stays a symlink and the real file has the new content |
| PARSE-04 | mode | controls: a fresh `mkstemp` file is `0o600`; a plain write after chmod turns `0o4640` into `0o640` (skipped as root) | the written file keeps `0o4640` |
| PARSE-04 | temp cleanup | monkeypatch `os.replace` to raise `OSError` → original bytes intact, directory listing equal to before | success leaves no `.*.tmp` |
| PARSE-04 | untouched bytes | control: target line differs | CRLF file: every non-target line is byte-identical and the target keeps `\r\n` |
| PARSE-04 | new_status | `"a\nb"`, `""`, `"\u2028"` → `invalid_new_status`, no traceback; a lone surrogate in the --updates file is a file-level error (D-33: stderr, exit 2, no stdout); a lone surrogate passed by a library caller to `plan_status_updates` → `invalid_new_status`, no traceback | plain text → applied |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/conftest.py` — synthetic fixture builder returning bytes (LF, CRLF, BOM, no-final-newline variants); no real-log content (D-30)
- [ ] `tests/test_cli.py` — retarget Phase 1 `parse`/`apply-status` stub tests to a still-stubbed subcommand (e.g. `cluster`)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real-log parse counts | PARSE-01/02 | Real log is personal data and is not committed (D-30) | `uv run incedental --config <profile> parse` against `~/.config/agents/gsd-manual-fix-incidents.md`: expect 206 entries; open 155 / upstreamed 27 / triaged 10 / wont-fix 6 / bypassed 3 / closed 1 / missing 4. Read-only. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
