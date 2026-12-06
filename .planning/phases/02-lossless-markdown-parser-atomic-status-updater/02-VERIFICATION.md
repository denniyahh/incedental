---
phase: 02-lossless-markdown-parser-atomic-status-updater
verified: 2026-12-06T17:19:00Z
status: human_needed
score: 4/4 roadmap success criteria verified; 62/63 plan truths verified, 1 routed to human (real-log count)
covered_files: [".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-01-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-01-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-02-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-02-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-03-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-03-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-04-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-04-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-05-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-05-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-06-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-06-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-07-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-07-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-08-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-08-SUMMARY.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-09-PLAN.md", ".planning/phases/02-lossless-markdown-parser-atomic-status-updater/02-09-SUMMARY.md", "src/incedental/cli.py", "src/incedental/models.py", "src/incedental/parser.py", "tests/conftest.py", "tests/test_apply_status.py", "tests/test_apply_status_conflicts.py", "tests/test_atomic_write.py", "tests/test_cli.py", "tests/test_parser_entries.py", "tests/test_parser_fields.py", "tests/test_parser_lines.py", "tests/test_parser_values.py", "tests/test_updates_file.py", "tests/test_write_guards.py"]
covered_digest: "v4:sha256:6a5d50941a50aa6b1e658a2ec9a9ae41b16643965b1cccc73829583f0ecb7183"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Real log, read-only (harvested from 02-04-PLAN human-check): with a profile whose log_path is the operator's incident log, run `uv run incedental --config PROFILE parse` and confirm entry_count 206 and status_kind counts open 155, upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1, missing 4 (RESEARCH Pitfall 1). Any difference is a finding for the verifier, not a reason to edit the log."
    expected: "entry_count 206; open 155, upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1, missing 4"
    why_human: "The real log may not be copied into the repo (D-30) and the verifier was told not to read it. Evidence on file from the orchestrator's read-only run: exit 0, entry_count 207 (open 155, upstreamed 28, triaged 10, wont-fix 6, bypassed 3, closed 1, missing 4), independent dated-heading count 207, log sha256 and mtime unchanged. The +1 upstreamed difference is attributed to an entry appended on 2026-12-06; only the operator can confirm that entry is new."
  - test: "Judgment-tier prohibitions (10, all status unresolved / flagged in PLAN frontmatter): review the non-authoritative LLM-judge verdicts in the Prohibitions table of this report and record a resolution for each."
    expected: "Each prohibition marked held or not held by the operator (or by the orchestrator from the cited test evidence, recorded in UAT resolution)"
    why_human: "unverified-prohibition - human review recommended. Policy: judgment-tier prohibitions are never silently passed; the verifier's verdict is non-authoritative."
---

# Phase 2: Lossless Markdown Parser & Atomic Status Updater Verification Report

**Phase Goal:** Users can losslessly parse real-world append-only markdown incident logs into versioned JSON and atomically update targeted `Status:` lines without corrupting untouched prose, symlinks, or file metadata.
**Verified:** 2026-12-06T17:19:00Z
**Status:** human_needed
**Re-verification:** No - initial verification

Nothing was found that blocks the goal. Status is human_needed only because of policy items: the plan's real-log count check (planned 206/27; actual 207/28 against a log that grew by one entry today) and ten judgment-tier prohibitions that policy forbids passing silently.

## Goal Achievement

### Roadmap Success Criteria

| # | Success criterion | Status | Evidence |
|---|---|---|---|
| 1 | `incedental parse` emits `schema_version: 1` JSON with stable anchors, status_kind, inline_urls, normalized version, line spans | VERIFIED | Verifier's own CLI run on a scratch CRLF log: exit 0, empty stderr, `schema_version` 1, keys entries/entry_count/log_path/schema_version; each entry has `anchor` (`2026-03-02:98a6f8ff` form), heading_line/end_line/status_line, status_kind, version_package/version_norm, inline_urls (trailing `).` trimmed). Preamble + every entry's heading_line..end_line reassembled the file byte-for-byte; dropping each entry's last line made it differ (negative control). |
| 2 | Fences with `## ` headings, multi-line fields, parenthetical Status, missing Status, mixed versions | VERIFIED | Same run: a `~~~~` fence holding `## 2026-03-01` and a `- **Status:**` bullet produced no entry/status (3 entries, first at line 8); `open (recurrence; seen twice)` -> kind open; `bypassed (manual)` -> bypassed; entry without Status -> status_line null, kind missing; `@o/p 1.23.0 (note)` -> `@o/p`/`1.23.0`. `_version_parts` direct call: backtick JSON and bare JSON -> (`@o/p`, `1.2.3`); `1.2.3` -> (None, `1.2.3`); `unknown` and `1.2` -> (None, None). |
| 3 | `apply-status --updates` dry-run shows a unified diff, log untouched | VERIFIED | Dry run: exit 0, `dry_run: true`, applied_count 1, diff `--- a/link.md`/`+++ b/link.md` with the one Status line changed and CRLF kept; target sha256, st_mtime_ns, inode and mode identical before/after. |
| 4 | `--write` atomically updates only targeted lines; symlinks, permissions, line endings, untouched prose preserved; stale lines rejected via CAS | VERIFIED | `--write` through a symlink to a 0o640 file: exit 0, `dry_run: false`; link still a symlink to the same target; mode 0o640; line count equal and exactly one line differs (the Status line, CRLF kept); no temp file left. Re-run with same updates: exit 2, `cas_mismatch`, file unchanged. Batch with no-Status entry + unknown anchor: exit 2, `no_status_line`, `unknown_anchor`, file unchanged. Code: `write_atomically` (parser.py:767) resolves strict, refuses st_nlink>1, mkstemp in target dir, write/flush/fchmod/fsync, re-reads target bytes and link count before `os.replace`, unlinks temp on any failure, fsyncs the directory. |

**Score:** 4/4 roadmap criteria verified; 62/63 plan truths verified (0 present-behavior-unverified); the 63rd (real-log counts) is a human item.

### Plan Truths

Plan truths for 02-01..02-09 are backed by each plan's test file (all present, all in the one full run: 329 passed, 0 failures/errors/skips per junit). Behavior-dependent truths (ordering, cleanup, cancellation) map to named tests that passed in that run:

| Truth (plan) | Test |
|---|---|
| Symlink kept, real file written (08) | test_atomic_write::test_write_keeps_symlink_and_updates_real_file, control test_raw_replace_onto_symlink_clobbers_it |
| Mode incl. setuid kept (08) | test_write_keeps_mode_with_setuid_bit, controls test_fresh_temp_file_mode_is_0o600, test_write_after_chmod_clears_setuid_on_this_host |
| Failed replace leaves original, no temp (08) | test_failed_replace_leaves_original_and_no_temp, test_successful_write_leaves_no_temp_file, test_temp_file_is_created_in_the_target_directory |
| Conflict with --write writes nothing; no-op update keeps inode; rerun gives cas_mismatch (08) | test_conflict_with_write_changes_nothing, test_write_with_no_byte_change_does_not_replace, test_rerun_after_write_reports_cas_mismatch_and_changes_nothing |
| Stale file / hard links / dir-sync failure (09) | test_write_guards::test_log_changed_after_read_is_a_stale_file_conflict, test_stale_check_reads_the_resolved_target_through_a_symlink, test_hard_linked_log_is_refused, test_hard_link_added_during_temp_fsync_is_refused, test_directory_sync_failure_after_replace_is_reported_as_replaced; must-pass controls test_unmodified_log_is_replaced, test_single_link_log_is_written |

The verifier did not map each of the 63 truths to an individual test name; 02-VALIDATION.md carries that map and the verifier relied on the full-suite pass plus its own spot checks above.

| # | Truth | Status | Evidence |
|---|---|---|---|
| 02-04 #5 | Real log parse: 206 entries; open 155, upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1, missing 4 | HUMAN | Orchestrator's read-only run: 207 entries, upstreamed 28, all other counts as planned; independent heading count 207; sha256/mtime unchanged. Not re-run by the verifier (instructed not to read the log). |

### Required Artifacts

`verify.artifacts` exit 0 for all nine plans (24/24 artifacts pass). `parser.py` 854 lines with all exported functions; `models.py`, `cli.py`, and the 10 test files exist and are exercised by the CLI runs above.

### Key Link Verification

`verify.key-links` exit 0 for all nine plans (13/13 links found). Wiring confirmed behaviourally: the CLI `parse` and `apply-status` (with and without `--write`) produced the outputs above, so cli -> parser -> models and `write=args.write` -> `write_atomically` -> `os.replace` are live.

### Data-Flow Trace

| Artifact | Data | Source | Real data | Status |
|---|---|---|---|---|
| parse JSON | entries | `read_input(profile.log_path)` -> `parse_log` | yes (scratch log content round-tripped) | FLOWING |
| apply-status JSON | unified_diff, conflicts | `apply_status_updates` re-reads and parses log | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Full suite (run once) | `uv run pytest -q` | 329 passed | PASS |
| Lint/format/types | `ruff check`, `ruff format --check`, `mypy --strict src` | all exit 0 | PASS |
| End-to-end parse / dry-run / write / rerun / conflicts | scratch script driving `uv run incedental` on a CRLF, symlinked, 0o640 log | as in SC table | PASS |

### Probe Execution

Step 7c: not applicable (no probe scripts declared or present).

### Requirements Coverage

| Requirement | Source plans | Status | Evidence |
|---|---|---|---|
| PARSE-01 | 01, 02, 03, 04 | SATISFIED | SC1 |
| PARSE-02 | 02, 03, 04 | SATISFIED | SC2 |
| PARSE-03 | 05, 06, 07 | SATISFIED | SC3 |
| PARSE-04 | 06, 07, 08, 09 | SATISFIED | SC4 |

No orphaned requirements: REQUIREMENTS.md maps exactly PARSE-01..04 to Phase 2.

### Prohibitions (judgment-tier, non-authoritative LLM-judge verdicts, flagged)

| Plan | Prohibition | Verdict | Basis |
|---|---|---|---|
| 01 | No stdout / exit 0 on unreadable or non-UTF-8 log | held | plan 01 tests passed |
| 01 | Real log text never copied into repo/fixtures (D-30) | held | `rg -i` for the operator's username/home path over src and tests: only synthetic `/home/example-user`-style strings |
| 02 | No heading/Status/field start inside a fence | held | spot check (fenced `## ` and Status bullet ignored) + plan 02 tests |
| 03 | No parse result with a duplicated mapped label | held | plan 03 tests |
| 04 | No traceback from Version/URL/issue text | held | plan 04 tests (deep JSON nesting case) |
| 05 | Dry run never writes, creates a sibling, or changes bytes/mtime | held | spot check (sha256, mtime, inode unchanged) + plan 05 tests |
| 06 | No stdout/log read/traceback on bad --updates | held | plan 06 tests |
| 07 | No partial batch apply; never insert a Status line | held | spot check (`no_status_line` + `unknown_anchor`, file unchanged) + plan 07 tests |
| 08 | No symlink replacement, no byte outside target lines, no temp left | held | spot check + plan 08 tests |
| 09 | No replace of a changed or multiply-linked log | held | plan 09 tests (stale, hard-link, hard link added mid-write) |

### Anti-Patterns Found

No TBD/FIXME/XXX/TODO/HACK/PLACEHOLDER markers in src or tests. Code review (02-REVIEW.md) left 7 warnings and 5 info items open; none breaks a must-have. The one closest to the goal is WR-04: ATX headings, thematic breaks and block quotes after a field are glued into it, which makes apply-status refuse that entry (`multiline_status`). That fails closed (no write), so it limits which real entries can be updated but does not corrupt the log.

| File | Pattern | Severity | Impact |
|---|---|---|---|
| src/incedental/parser.py | WR-04 field continuation absorbs headings/breaks/quotes | Warning | apply-status refuses affected entries; no corruption |
| src/incedental/parser.py | WR-01 unbounded reads, FIFO blocks | Warning | hang on a FIFO log/updates path |

### Human Verification Required

1. **Real-log count** - see frontmatter; evidence on file shows 207/28 versus planned 206/27; operator confirms the 2026-12-06 entry is new.
2. **Ten judgment-tier prohibitions** - verdicts above; record a resolution for each.

### Gaps Summary

No gaps. MemPalace capture: enabled, but the verifier confirmed no new problem->fix pair in this phase, so nothing was filed.

---

_Verified: 2026-12-06T17:19:00Z_
_Verifier: Claude (gsd-verifier)_
