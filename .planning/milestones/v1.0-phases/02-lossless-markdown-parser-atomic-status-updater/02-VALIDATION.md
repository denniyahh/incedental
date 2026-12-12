---
phase: "02"
slug: "lossless-markdown-parser-atomic-status-updater"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 classifies validated reports with nyquist_compliant: false as PARTIAL.
status: validated
nyquist_compliant: true
wave_0_complete: true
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

| Req | Guard | Must-trip | Must-pass | Tests (tests/) | Status |
|-----|-------|-----------|-----------|----------------|--------|
| PARSE-02 | fence | `## 2026-01-01 …` inside ````` is not an entry; `~~~` inside a backtick fence does not close it; a shorter closer does not close; ```` a\`b` does not open; a list-item fence never closed is an unclosed-fence error | the same heading outside the fence is an entry (count +1); a longer closer closes; a list-item fence's indented closer does not open a new fence, and the list item ending ends its fence | test_parser_entries.py: heading_inside_backtick_fence_is_not_an_entry, tilde_line_does_not_close_backtick_fence, shorter_closer_does_not_close_fence, info_string_with_backtick_does_not_open_fence, unclosed_list_item_fence_is_an_error, heading_after_longer_closer_is_an_entry, list_item_fence_closer_does_not_hide_next_heading, list_item_fence_ends_with_its_list_item | ✅ green |
| PARSE-02 | D-17 | `## Notes`, `## 2026-01-15999 y` and `## 2026-02-30 x` outside a fence → exit 2, stderr names line N | `## Notes` inside a fence → exit 0 | test_parser_entries.py: undated_heading_outside_fence_is_an_error, undated_heading_exits_2_in_real_process, date_running_into_digits_is_an_undated_heading, impossible_calendar_date_is_an_undated_heading, undated_heading_inside_fence_is_allowed | ✅ green |
| PARSE-02 | D-20 | two Status bullets in one entry → exit 2 naming the anchor and both lines | the same label in two entries → OK | test_parser_fields.py: duplicate_status_label_in_one_entry_is_an_error, duplicate_mapped_label_exits_2_in_real_process, same_label_in_two_entries_is_allowed | ✅ green |
| PARSE-02 | field in fence | `- **Status:** x` inside a fenced block in an entry is not `status_line` | the same bullet outside the fence is | test_parser_entries.py: status_bullet_inside_fence_is_not_the_status_line; test_parser_fields.py: fenced_block_inside_a_field_belongs_to_it | ✅ green |
| PARSE-02 | version | `unknown (phase 54.1 closed 2026-01-01)` → norm null | the five shapes in Pattern 5 give the listed pairs | test_parser_values.py: unknown_version_keeps_package, json_version_gives_package_and_norm, plain_package_version, backtick_wrapped_json_version, bare_unknown_version_has_no_package_or_norm, bare_semver_version | ✅ green |
| PARSE-01 | anchor | different heading text → different anchor; duplicate heading → `-2` | NBSP vs space, NFD vs NFC, LF vs CRLF → same anchor; golden `a4eba87b` | test_parser_entries.py: different_heading_text_gives_different_anchor, duplicate_heading_gets_numbered_suffix, nbsp_and_nfd_heading_give_same_anchor, anchor_hash_golden_vector; test_parser_lines.py: crlf_log_gives_same_anchors_and_status_as_lf | ✅ green |
| PARSE-01 | spans/lossless | dropping one line from the reassembly makes bytes differ (control) | reassembly == original for LF, CRLF, BOM and no-final-newline fixtures | test_parser_lines.py: reassembly_without_one_line_differs, spans_reassemble_{lf,crlf,bom}_…, spans_reassemble_log_without_final_newline | ✅ green |
| PARSE-01 | UTF-8 | `\xff` at byte K → exit 2 naming K | a valid multibyte heading parses | test_parser_lines.py: non_utf8_byte_offset_is_reported, multibyte_heading_parses | ✅ green |
| PARSE-03 | dry run read-only | the same input with `--write` changes the file (control) | dry run: bytes and `st_mtime_ns` unchanged, and it succeeds with the file at `0o444` (skip when `os.geteuid() == 0`) | test_atomic_write.py: write_replaces_status_line_and_reports_not_dry_run; test_apply_status.py: dry_run_leaves_log_bytes_and_mtime_unchanged, dry_run_succeeds_on_read_only_log | ✅ green |
| PARSE-03 | diff no-EOL | targeted last line without newline → diff contains `\ No newline at end of file` | a middle-line target → no marker | test_apply_status.py: diff_marks_last_line_without_newline, middle_line_target_has_no_no_newline_marker | ✅ green |
| PARSE-04 | CAS | `expected_status_raw` differing by one trailing space → `cas_mismatch`, file unchanged | exact match → applied | test_apply_status.py: cas_mismatch_by_one_trailing_space_is_a_conflict; test_atomic_write.py: write_replaces_status_line_and_reports_not_dry_run | ✅ green |
| PARSE-04 | all-or-nothing | 1 valid + 1 unknown anchor → nothing written, `unknown_anchor` listed, exit 2 | 2 valid → both lines changed | test_apply_status_conflicts.py: one_valid_and_one_unknown_anchor_apply_nothing, two_valid_updates_change_both_lines | ✅ green |
| PARSE-04 | re-read guard | a spy wraps `os.fsync` so its first call appends a byte to the target → `stale_file`, target keeps the appended byte, no temp left; a spy that adds a hard link on the first `os.fsync` → `hard_links`, both links keep the old bytes | unmodified target → replaced | test_write_guards.py: log_changed_after_read_is_a_stale_file_conflict, hard_link_added_during_temp_fsync_is_refused, unmodified_log_is_replaced | ✅ green |
| PARSE-04 | symlink | control: a raw `os.replace` onto the link makes `is_symlink()` False | via `apply-status --write` the link stays a symlink and the real file has the new content | test_atomic_write.py: raw_replace_onto_symlink_clobbers_it, write_keeps_symlink_and_updates_real_file | ✅ green |
| PARSE-04 | mode | controls: a fresh `mkstemp` file is `0o600`; a plain write after chmod turns `0o4640` into `0o640` (skipped as root) | the written file keeps `0o4640` | test_atomic_write.py: fresh_temp_file_mode_is_0o600, write_after_chmod_clears_setuid_on_this_host, write_keeps_mode_with_setuid_bit | ✅ green |
| PARSE-04 | temp cleanup | monkeypatch `os.replace` to raise `OSError` → original bytes intact, directory listing equal to before | success leaves no `.*.tmp` | test_atomic_write.py: failed_replace_leaves_original_and_no_temp, successful_write_leaves_no_temp_file | ✅ green |
| PARSE-04 | untouched bytes | control: target line differs | CRLF file: every non-target line is byte-identical and the target keeps `\r\n` | test_atomic_write.py: write_keeps_crlf_and_untouched_bytes | ✅ green |
| PARSE-04 | new_status | `"a\nb"`, `""`, `"\u2028"` → `invalid_new_status`, no traceback; a lone surrogate in the --updates file is a file-level error (D-33: stderr, exit 2, no stdout); a lone surrogate passed by a library caller to `plan_status_updates` → `invalid_new_status`, no traceback | plain text → applied | test_apply_status_conflicts.py: new_status_with_newline_is_invalid, empty_new_status_is_invalid, new_status_with_line_separator_is_invalid, lone_surrogate_new_status_from_library_caller_is_invalid; test_updates_file.py: lone_surrogate_in_new_status_exits_2_without_traceback | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/conftest.py` — synthetic fixture builder returning bytes (LF, CRLF, BOM, no-final-newline variants); no real-log content (D-30)
- [x] `tests/test_cli.py` — retarget Phase 1 `parse`/`apply-status` stub tests to a still-stubbed subcommand (e.g. `cluster`)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real-log parse counts | PARSE-01/02 | Real log is personal data and is not committed (D-30) | Run `uv run incedental --config <profile> parse` read-only against the configured incident log and compare the count with that run's independently observed baseline. The append-only log can grow between runs. The Phase 06 live ledger records the latest bounded run and byte-preservation evidence. |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-06 (validate-phase audit: 18/18 guard rows covered, full suite 328 passed)

At milestone close, the nine mapped parser and updater test files passed 159 tests at `7dd5025`.
The earlier approval and all 18 green rows support compliant status. The Phase 06 rerun recorded
235 entries and equal log bytes before and after the read-only validation.

## Validation Audit 2026-12-06

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

## Validation Audit 2026-12-12

| Metric | Count |
|---|---|
| Gaps found | 1 |
| Resolved | 1 |
| Escalated | 0 |
