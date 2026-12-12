---
phase: 02-lossless-markdown-parser-atomic-status-updater
fixed_at: 2026-12-06T18:52:12Z
review_path: .planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-REVIEW.md
iteration: 1
findings_in_scope: 6
fixed: 6
skipped: 0
status: all_fixed
---

# Phase 02: Code Review Fix Report

**Fixed at:** 2026-12-06T18:52:12Z
**Source review:** .planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 6 (WR-01..WR-06; fix scope `critical_warning`)
- Fixed: 6
- Skipped: 0

Out of scope and left open in REVIEW.md: WR-07 (`Category: necessity`, which `critical_warning` excludes) and IN-01..IN-05.

**Where verification ran:** the main checkout at /var/home/denniyahh/Github/incedental on `feature/phase-02`, not an isolated worktree. The task pinned that tree and required the gate to run there (a fresh worktree has no `.venv`), so no worktree, temp branch or recovery sentinel was created. Each commit was gated on `uv run pytest -q && uv run ruff check && uv run ruff format --check && uv run mypy --strict src` exiting 0; the last gate run gave 344 passed (329 before the fixes). Each new or changed test was run against the unfixed code first and failed with an assertion failure (`pytest.fail` on a 10 s timeout for the FIFO cases).

**Attribution:** no GitHub issue exists for these findings, so it is recorded here. Every defect came from phase 02 plan commits authored by Claude Opus 5.5 (co-author trailer), and the phase's tests and plan checks did not cover the inputs involved. WR-01: 491fb81 (02-01). WR-02 and WR-04: f838f8e (02-03). WR-03 and WR-05: `FIELD_PATTERN` from 491fb81 (02-01). WR-06: e92a44c (02-09). Why each got past review is unknown beyond "no test covered the case".

## Fixed Issues

### WR-01: `--updates` and log reads are unbounded and block on a FIFO

**Files modified:** `src/incedental/parser.py`, `src/incedental/config.py`, `src/incedental/cli.py`, `tests/test_updates_file.py`, `tests/test_cli.py`, `tests/test_apply_status.py`
**Commit:** cfdab4f
**Applied fix:** `read_input(path, cap)` now uses the profile loader's `_read_capped` (generalised to take a cap): non-blocking open, at most `cap + 1` bytes read, an over-cap file becomes the exit-2 problem `file is larger than N bytes`. Caps chosen: 64 MiB for the log, 16 MiB for `--updates`. Side effect: a NUL byte in the `--updates` path now reports `open: embedded null character in path` (os.open's wording, the same as the profile path) instead of `embedded null byte`; the existing test was updated.

### WR-02: A profile error (shared field label) is reported against the log file

**Files modified:** `src/incedental/config.py`, `src/incedental/parser.py`, `tests/test_parser_fields.py`
**Commit:** 6101a7c
**Applied fix:** The shared-label check moved into the profile's `fields` validation, so it is reported as `incedental: profile <path>: fields: roles status, summary share the label "Status"` before any log I/O. `_label_roles` no longer validates; for a `Profile` built directly with a shared label, the first role in `FieldRole` order keeps it.

### WR-03: Near-miss labelled bullets are dropped silently, against D-19's "nothing is silently dropped"

**Files modified:** `src/incedental/parser.py`, `tests/test_parser_fields.py`
**Commit:** 5f2d9e7
**Status:** fixed: requires human verification
**Applied fix:** Took the review's "report" option, not "accept the variants": a top-level bullet whose bold label is a profile label but is not in `- **Label:** value` form (colon outside the bold, no space or a tab after `:**`, a `*` or `+` marker) is now the parse problem `line N: bullet looks like field "Status" but is not in "- **Status:** value" form`. Like every other parse problem, this rejects the whole log. Near-misses of labels the profile does not map are still not reported (a negative-control test pins this). Accepting the variants instead would widen the D-19 grammar and the status rewrite; that remains an option.

### WR-04: ATX headings, thematic breaks and block quotes are glued into the preceding field, which blocks apply-status on the entry

**Files modified:** `src/incedental/parser.py`, `tests/test_parser_fields.py`
**Commit:** 4b6d042
**Status:** fixed: requires human verification
**Applied fix:** An unindented line that starts an ATX heading (`#{1,6}` then space, tab or end), a block quote (`>`) or a thematic break (three or more of the same `-`, `*` or `_`) now ends the open field instead of continuing it. Indented lines still continue the field, and plain unindented text right after a field still continues it (existing test).

### WR-05: A profile field label containing `*` is accepted but can never match

**Files modified:** `src/incedental/config.py`, `tests/test_config_schema.py`
**Commit:** 52fe7c3
**Applied fix:** The profile loader rejects a `fields` label containing `*` or a newline (`fields.<role>: label must not contain "*" or a newline`). Leading or trailing `:` was not rejected: the parser's lazy label match still reads such labels, so they are not unmatchable.

### WR-06: A write that replaced the log exits 1 with empty stdout, the same as a write that changed nothing

**Files modified:** `src/incedental/parser.py`, `src/incedental/cli.py`, `tests/test_write_guards.py`
**Commit:** cb018a1
**Status:** fixed: requires human verification
**Applied fix:** When only the directory fsync after the replace fails, `LogWriteError` now carries the applied result and the CLI prints the normal D-28 object (`dry_run: false`, `applied_count`, `unified_diff`) on stdout, still with exit 1 and the same stderr line. A caller can now tell "applied, not yet durable" (exit 1 with JSON) from "not written" (exit 1, empty stdout). No new key and no new exit code were added, so D-28's key set is unchanged. The test that asserted empty stdout now asserts the object.

---

_Fixed: 2026-12-06T18:52:12Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
