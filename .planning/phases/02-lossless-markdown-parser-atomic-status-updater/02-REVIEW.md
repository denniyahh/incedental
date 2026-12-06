---
phase: 02-lossless-markdown-parser-atomic-status-updater
reviewed: 2026-12-06T17:13:48Z
depth: deep
files_reviewed: 16
files_reviewed_list:
  - src/incedental/cli.py
  - src/incedental/models.py
  - src/incedental/parser.py
  - tests/conftest.py
  - tests/test_apply_status.py
  - tests/test_apply_status_conflicts.py
  - tests/test_atomic_write.py
  - tests/test_cli.py
  - tests/test_parser_entries.py
  - tests/test_parser_fields.py
  - tests/test_parser_lines.py
  - tests/test_parser_values.py
  - tests/test_profile_edge_inputs.py
  - tests/test_profile_hardening.py
  - tests/test_updates_file.py
  - tests/test_write_guards.py
findings:
  critical: 0
  warning: 7
  info: 5
  total: 12
  necessity: 1
status: issues_found
---

# Phase 02: Code Review Report

**Reviewed:** 2026-12-06T17:13:48Z
**Depth:** deep
**Files Reviewed:** 16
**Status:** issues_found

## Summary

Reviewed the parser, models and CLI wiring added this phase, plus the phase's tests, tracing calls into `config.py` (Profile, `_ProfileObject`, field-label validation). No critical defect was found. The write path (resolve, hard-link refusal, temp in the target directory, fchmod after write, stale re-read, replace, directory fsync) matches D-29/D-32 and is tested. The defects are at the input edges. `--updates` (and the log) are read with no size cap and no non-blocking open, so a FIFO hangs the CLI, a gap the profile loader already closes. Several Markdown shapes are either dropped with no diagnostic or merged into the Status value, which blocks `apply-status` on that entry. A profile-level problem is reported against the log file. A write that did replace the log returns exit 1 with no JSON on stdout.

Each finding below was reproduced by a probe against the working tree (scratch scripts, since removed). The suite was green at review time: `uv run pytest -q` gave 328 passed.

## Warnings

### WR-01: `--updates` and log reads are unbounded and block on a FIFO

**File:** `src/incedental/parser.py:100-108` (used from `src/incedental/cli.py:90`, `src/incedental/cli.py:99`, `src/incedental/parser.py:817`)
**Issue:** `read_input` is a plain `path.read_bytes()`. `config.py:85-90` documents and implements the opposite for the profile: a 1 MiB cap and an `O_NONBLOCK` open, so `/dev/zero` or a writerless named pipe cannot hang or exhaust memory. Both are tested (`test_named_pipe_without_writer_does_not_hang`, `test_unbounded_profile_does_not_exhaust_memory`). The same inputs through `--updates` are not guarded. Reproduced: `timeout 5 incedental --config p.json apply-status --updates <fifo>` was killed by the timeout (exit 124) instead of returning a diagnostic. `--updates /dev/zero` reads until memory runs out. `--updates` is the input Phase 6 automation will pass, so this is the most exposed path.
**Fix:** Reuse the profile's capped, non-blocking reader for both inputs, with its own caps:
```python
def read_input(path: Path, cap: int) -> bytes:
    try:
        raw = _read_capped(path, cap)          # shared with config.load_profile
    except OSError as exc:
        raise InputReadError(exc.strerror or str(exc)) from exc
    except ValueError as exc:
        raise InputReadError(str(exc)) from exc
    if len(raw) > cap:
        raise InputError((f"(root): larger than {cap} bytes",))
    return raw
```
Add FIFO and over-cap tests for `--updates` that mirror the profile ones.

### WR-02: A profile error (shared field label) is reported against the log file

**File:** `src/incedental/parser.py:314-331`, `src/incedental/parser.py:419`; `src/incedental/cli.py:91-92`, `src/incedental/cli.py:104-105`
**Issue:** `config._check_field_roles` does not reject two roles that share a label. The check lives in `parse_log`, which raises `InputError`, and the CLI reports every `InputError` from `parse_log` as a log problem. Reproduced with `summary: "Status"`: `incedental: log /…/l.md: profile fields: roles status, summary share the label "Status"` (exit 2). The fault is in the profile, but the prefix names the log. The check also runs only after the log is read, so if the log is also missing, the user gets `cannot read` (exit 1) and no word about the broken profile. `parse` and `apply-status` both hit this. Tests cover only the library-level problem text (`tests/test_parser_fields.py:169-184`), not the CLI attribution.
**Fix:** Move the shared-label check into `config.py` as a `fields` value check, so it surfaces as a `ProfileError` with the `incedental: profile <path>:` prefix before any log I/O. `_label_roles` then builds the map without validating it.

### WR-03: Near-miss labelled bullets are dropped silently, against D-19's "nothing is silently dropped"

**File:** `src/incedental/parser.py:38`, `src/incedental/parser.py:338-350`
**Issue:** `FIELD_PATTERN` needs exactly `- **Label:**` followed by one space or end of line. Common variants fail the match and are then handled as plain text: they are not a field, not an `extra_fields` entry, and produce no diagnostic. Reproduced, each giving `status_kind: missing` and `extra_fields: {}`:
- `- **Status**: open` (colon outside the bold, a very common Markdown style)
- `- **Status:**open` (no space)
- `- **Status:**\topen` (tab)
- `* **Status:** open` (`*` bullet)

The negative control `- **Status:** open` parses as `open`. For `apply-status`, the entry then reports `no_status_line` even though a Status bullet is plainly there, and `parse` hands clustering a `missing` status with no hint why.
**Fix:** Either accept the variants (`[ \t]` after `:**`, an optional `:` outside the bold, `[-*+]` bullets), or report a near-miss as a problem, for example `line N: bullet looks like field "Status" but is not in "- **Label:** value" form`. If they are accepted, `_rewrite_status` and `FIELD_LABEL_END` must handle the same forms.

### WR-04: ATX headings, thematic breaks and block quotes are glued into the preceding field, which blocks apply-status on the entry

**File:** `src/incedental/parser.py:343-348`
**Issue:** Lazy continuation accepts any unindented, non-bullet line right after a field. CommonMark lets only paragraph text continue lazily: `### …`, `---` and `> …` start new blocks. Reproduced:
- `- **Status:** open\n### Notes\nmore` gives `status_raw == "open\n### Notes\nmore"`
- `- **Status:** open\n---` gives `"open\n---"`
- `- **Status:** open\n> quote` gives `"open\n> quote"`

Each now holds a newline, so `_entry_conflict` returns `multiline_status` for every update to that entry. A sub-heading or rule placed under the Status bullet makes the entry permanently unupdatable, and its text leaks into `status_raw` and the summary fields. D-19's wording ("blank-line-separated non-indented text") allows this, but D-16 commits the parser to CommonMark block structure for fences, and this is the same kind of block-boundary rule.
**Fix:** In `_next_field_state`, end the open field (as a top-level bullet does) when an unindented line matches an ATX heading (`^#{1,6}(?:[ \t]|$)`), a thematic break (`^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$`) or a block-quote marker (`^ {0,3}>`). Add one test per shape.

### WR-05: A profile field label containing `*` is accepted but can never match

**File:** `src/incedental/parser.py:38`; validation gap in `src/incedental/config.py:243`
**Issue:** `FIELD_PATTERN` captures labels as `[^*]+?`, but `fields` values are validated only as non-empty strings. A profile with `"status": "Sta*tus"` loads cleanly, and `- **Sta*tus:** open` then parses as `status_kind: missing` (reproduced). Every entry silently loses that role. With the Status role, `apply-status` returns `no_status_line` for everything.
**Fix:** Reject labels the parser cannot match when the profile is loaded. At minimum reject `*` and a leading or trailing `:`, for example `fields.status: label must not contain "*"`.

### WR-06: A write that replaced the log exits 1 with empty stdout, the same as a write that changed nothing

**File:** `src/incedental/cli.py:106-110`; `src/incedental/parser.py:801-804`
**Issue:** When only the directory fsync fails, the log already holds the new bytes (`replaced=True`), but the CLI prints nothing on stdout and exits 1, which is the same exit code and stdout as `cannot write`, where the file is unchanged. D-28 says the JSON object is always on stdout, and the Phase 6 skill branches on it. The only way such a caller can tell "applied but unsynced" from "not applied" is to parse the stderr prose. A retry then hits `cas_mismatch` (`tests/test_atomic_write.py:233`), which hides the fact that the first attempt succeeded. `tests/test_write_guards.py:167-192` asserts the empty stdout, so the behaviour is deliberate, but it leaves the consumer blind.
**Fix:** On `replaced=True`, still emit the normal JSON (`dry_run: false`, `applied_count`, `unified_diff`) and return a distinct non-zero exit, or add a `durable: false` key. Settle the contract before Phase 6 consumes it, since D-28 is marked costly to reverse.

### WR-07: Impossible-state guard: the `(root): could not be validated` backstop in `load_updates` cannot fire

**File:** `src/incedental/parser.py:605-608`
**Category:** necessity
**Issue:** `_updates_problems` (`parser.py:574-594`) and its helpers `_object_key_problems` and `_item_problems` call only `isinstance`, dict membership and iteration, f-strings, `config._json_type_name` (a pure type switch, `config.py:108-119`) and `str.encode`. The `UnicodeEncodeError` from `str.encode` is already caught inside `_item_problems` (`parser.py:567-570`). None of them recurses, so no `ValueError` or `RecursionError` can reach `parser.py:607`. The guard was copied from `config.load_profile`, where the path and regex checks can raise. No test reaches `UNVALIDATED_UPDATES_PROBLEM` (rg finds only its definition and use).
**Fix:** Drop the `try`/`except` and the `UNVALIDATED_UPDATES_PROBLEM` constant, or, if the backstop is kept deliberately, give it a test that injects a failure, as `tests/test_cli.py:422` does for the profile.

## Info

### IN-01: Parser depends on private names from `config`

**File:** `src/incedental/parser.py:18`
**Issue:** `parser.py` imports `_ProfileObject` and `_json_type_name` from `config.py`. A rename or refactor of config internals now breaks the updates loader, and nothing marks those names as shared.
**Fix:** Move the strict-JSON helpers (`_ProfileObject`, `_json_type_name`, the constant rejector, the capped reader from WR-01) into a small shared module with public names.

### IN-02: `new_status` accepts C0 control characters (NUL, ESC) and writes them into the log

**File:** `src/incedental/parser.py:635-643`
**Issue:** `_new_status_is_valid` rejects only line breaks (by `str.splitlines`) and unencodable text, so `"closed\x00"` or `"\x1b[31mclosed"` is written verbatim into a Markdown file. Later `cat` or `git diff` output of the log then carries terminal escapes. The CLI's own diagnostics escape these characters (`cli.py:34-46`); the log write does not.
**Fix:** Also reject characters in the `Cc` category (tab could be allowed) and report them as `invalid_new_status`.

### IN-03: Indented (1-3 spaces) `## YYYY-MM-DD` headings silently merge into the previous entry

**File:** `src/incedental/parser.py:473`
**Issue:** CommonMark, and so GitHub's rendering, treats ` ## 2026-01-02 b` as a heading, but `text.startswith("## ")` does not. The line becomes a lazy continuation of the previous field, and the following bullets are credited to the previous entry. Reproduced: the "entry" fails only because it now holds a duplicate Status. Without a duplicate, the fields would be misattributed silently. This is spec-literal to D-16 ("a line beginning `## `").
**Fix:** Either accept up to three leading spaces (`^ {0,3}## `) or report an indented dated heading as a problem, the same way D-17 treats undated headings.

### IN-04: Temp cleanup can replace the original exception

**File:** `src/incedental/parser.py:796-798`
**Issue:** If `temp.unlink()` raises `OSError` while a `WriteConflict` is propagating, the conflict is replaced by `LogWriteError`. The caller then sees exit 1 `cannot write` instead of the exit 2 `stale_file`/`hard_links` conflict JSON.
**Fix:** Wrap the cleanup in `contextlib.suppress(OSError)`. The `.tmp` name stays recognisable for manual cleanup.

### IN-05: Stale `ExitCode.VALIDATION` docstring; weak fsync assertion in one test

**File:** `src/incedental/models.py:13-14`; `tests/test_write_guards.py:195-214`
**Issue:** `VALIDATION` is documented as "a profile validation or PII-gate failure", but this phase also returns it for log parse problems, `--updates` schema problems and apply conflicts. `test_unmodified_log_is_replaced` asserts at least two `fsync` calls but never that one was on a directory descriptor, so dropping `_fsync_directory` while adding a second file fsync would still pass.
**Fix:** Update the docstring. In the test, record `stat.S_ISDIR(os.fstat(fd).st_mode)` per call and assert that one regular-file sync and one directory sync happened.

---

_Reviewed: 2026-12-06T17:13:48Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
