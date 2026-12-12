---
phase: "02"
slug: "lossless-markdown-parser-atomic-status-updater"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-06"
---

# Phase 02 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| log file → parser | the log is operator-written but free text, edited by hand and by agents; any byte sequence can appear | log text and update batches (operator-owned, not secret) |
| parser → stdout JSON → Phase 3 / Phase 6 skill | the skill and later phases trust the shape and the anchors | log text and update batches (operator-owned, not secret) |
| parser → stderr → terminal | diagnostics may quote log-derived text | log text and update batches (operator-owned, not secret) |
| log file → parser | fenced example text and hand edits can look like headings or Status bullets | log text and update batches (operator-owned, not secret) |
| anchors → Phase 5/6 plan files | anchors select which line `apply-status` rewrites | log text and update batches (operator-owned, not secret) |
| log file → parser | labels and values are free text; an entry may repeat a label by mistake | log text and update batches (operator-owned, not secret) |
| parse result → apply-status CAS | status_raw is the CAS comparand | log text and update batches (operator-owned, not secret) |
| log Version text → `json.loads` | arbitrary text that starts with "{" is decoded | log text and update batches (operator-owned, not secret) |
| log text → regexes | URLs and issue numbers of any length | log text and update batches (operator-owned, not secret) |
| --updates file → planner | written by the Phase 6 skill or by hand; names anchors and new text | log text and update batches (operator-owned, not secret) |
| stdout JSON → Phase 6 skill | the skill branches on dry_run, applied_count and conflict codes | log text and update batches (operator-owned, not secret) |
| --updates file → load_updates | agent-generated JSON; may be malformed, hostile or truncated | log text and update batches (operator-owned, not secret) |
| update batch → log rewrite | each update names an anchor and replacement text | log text and update batches (operator-owned, not secret) |
| incedental → filesystem | the only code path that mutates the operator's log | log text and update batches (operator-owned, not secret) |
| other writers (operator, agents) → log file | the log may change between preview and write | log text and update batches (operator-owned, not secret) |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-2-01 | Tampering | stdout JSON carrying log text | medium | mitigate | `json.dumps` keeps `ensure_ascii=True`, so C1 controls and U+2028 are escaped (RESEARCH Pitfall 9); exact-dict test pins the shape | closed |
| T-2-02 | Information disclosure | stderr diagnostics | low | mitigate | problems name byte offsets and line numbers, never heading text; every interpolated value passes `_escaped` | closed |
| T-2-03 | Denial of service | non-UTF-8 log bytes | medium | mitigate | strict decode mapped to one `byte K` problem, exit 2; real-process test asserts no traceback | closed |
| T-2-04 | Denial of service | `read_input` on a FIFO or huge file at log_path | low | accept | log_path is the operator's own configured file in a single-operator tool; no cap was decided in CONTEXT | closed |
| T-2-05 | Tampering | fence tracking in `parse_log` | high | mitigate | lines inside fences are never headings or field starts, so fenced example text cannot become a CAS-writable Status line; must-trip tests for backtick, tilde, shorter closer and fenced Status bullet | closed |
| T-2-06 | Denial of service | unclosed fence at EOF | medium | mitigate | D-31 problem names the opener line, exit 2, instead of silently dropping every later entry | closed |
| T-2-07 | Tampering | anchor collisions | medium | mitigate | suffix counter keyed by base anchor keeps every anchor unique; duplicate-heading test pins `-2`/`-3` | closed |
| T-2-08 | Tampering | duplicate mapped label | high | mitigate | D-20 parse error names the anchor and both lines, exit 2, so the CAS target is never ambiguous; unit and real-process tests | closed |
| T-2-09 | Information disclosure | D-20 stderr line | low | mitigate | the problem quotes only the profile label and the hash anchor, never entry text; `_escaped` applies | closed |
| T-2-10 | Denial of service | backtick-JSON version decode | medium | mitigate | `ValueError` and `RecursionError` caught → nulls; deeply nested control test | closed |
| T-2-11 | Denial of service | issue-number and version digit runs | low | mitigate | digit runs bounded to 1-9 in the patterns, so `int()` never meets the digit limit; over-nine-digit tests | closed |
| T-2-12 | Spoofing | upstream_refs for a look-alike repo | low | mitigate | `re.escape` of the configured repo and a path-character lookbehind; other-repo and preceded-by-path tests | closed |
| T-2-13 | Tampering | dry run mutating the log | high | mitigate | `apply_status_updates` only reads; read-only 0o444 test, bytes and `st_mtime_ns` unchanged, directory listing unchanged | closed |
| T-2-14 | Tampering | stale or wrong-entry rewrite | high | mitigate | byte-exact CAS on status_raw and anchor lookup; any conflict empties the plan (applied_count 0, empty diff) | closed |
| T-2-15 | Information disclosure | diff headers | low | mitigate | basename-only headers; the pinned diff proves no directory appears | closed |
| T-2-16 | Denial of service | `load_updates` decode | high | mitigate | decode, syntax, recursion and digit-limit errors each map to one problem, exit 2; real-process tests assert no traceback | closed |
| T-2-17 | Tampering | duplicate keys silently dropping updates | high | mitigate | `_ProfileObject` hook reports every duplicate key; test for a doubled `updates` key | closed |
| T-2-18 | Tampering | terminal control text in keys | medium | mitigate | stderr lines go through `_escaped`; control-character key test asserts the backslash form | closed |
| T-2-19 | Denial of service | FIFO or huge --updates path | low | accept | `read_input` uses a plain read; the path is chosen by the operator's own skill run, no cap was decided in CONTEXT | closed |
| T-2-20 | Tampering | new_status with a line break injecting extra log lines | high | mitigate | `splitlines` single-line rule plus non-empty check; LF, U+2028 and NEL tests | closed |
| T-2-21 | Tampering | partial batch application | high | mitigate | any conflict empties the plan; mixed-batch control test | closed |
| T-2-22 | Tampering | ambiguous double update of one anchor | medium | mitigate | duplicate_anchor conflict | closed |
| T-2-23 | Tampering | symlink clobber | high | mitigate | `resolve(strict=True)` before replace; symlink test plus raw-replace control | closed |
| T-2-24 | Tampering | half-written log after crash | high | mitigate | temp in the same directory, fsync, `os.replace`, directory fsync; failure-injection test leaves original bytes | closed |
| T-2-25 | Information disclosure | mode drift to 0o600 or umask default | medium | mitigate | `os.fchmod` with the original mode; 0o4640 test after write-then-chmod, plus mkstemp and setuid-clearing controls | closed |
| T-2-26 | Tampering | leftover temp files | medium | mitigate | unlink on any failure before replace; listing-equality tests on failure and success | closed |
| T-2-27 | Tampering | overwrite of a concurrent edit | high | mitigate | whole-file re-read compare immediately before replace → stale_file; spy test plus unmodified-log control; residual window accepted (no locking, D-29) | closed |
| T-2-28 | Tampering | hard links keeping stale text after replace | medium | mitigate | refuse `st_nlink > 1` before any temp exists; os.link test plus single-link control | closed |
| T-2-29 | Repudiation | misleading "cannot write" after a successful replace | low | mitigate | `replaced` flag gives a distinct message; injected directory-fsync failure test | closed |
| T-2-SC | Tampering | package installs | high | mitigate | no package is added or installed in this phase (`dependencies = []`); Phase 1's `uv sync --locked` covers the toolchain | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

Evidence (file:line per threat) was gathered by gsd-security-auditor against commit 4ff716c; the full suite passed in that run (328 passed).

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-2-01 | T-2-04 | `read_input` reads the log with a plain `read_bytes`; log_path is the operator's own configured file in a single-operator tool and CONTEXT decided no size cap | plan-time disposition (02-01-PLAN), confirmed by gsd-security-auditor | 2026-12-06 |
| AR-2-02 | T-2-19 | `--updates` uses the same plain read; the path is chosen by the operator's own skill run and CONTEXT decided no size cap | plan-time disposition (02-06-PLAN), confirmed by gsd-security-auditor | 2026-12-06 |
| AR-2-03 | T-2-27 (residual) | the window between the whole-file re-read and `os.replace` stays open; no locking, per D-29 | plan-time disposition (02-09-PLAN, D-29) | 2026-12-06 |

*Accepted risks do not resurface in future audit runs.*

### Backlog (non-blocking)

- T-2-01 test gap: no test asserts that `parse` stdout is ASCII-only or that U+2028/C1 characters are escaped; the exact-dict test uses ASCII input and compares after `json.loads`, so switching to `ensure_ascii=False` would pass every test. The mitigation itself was confirmed by one live run with a negative control.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-06 | 30 | 30 | 0 | gsd-security-auditor (/gsd-secure-phase 2, unattended --auto) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-06

## Security Audit 2026-12-11

| Metric | Count |
|---|---|
| Threats found | 30 |
| Closed | 30 |
| Open | 0 |
