# Phase 2: Lossless Markdown Parser & Atomic Status Updater - Context

**Gathered:** 2026-12-06
**Status:** Ready for planning
**Mode:** `--auto` (every gray area resolved to its recommended option; see 02-DISCUSSION-LOG.md)

<domain>
## Phase Boundary

Implement `parse` and `apply-status` (replacing their Phase 1 stubs) in `src/incedental/parser.py`:
`parse` turns `log_path` into `schema_version: 1` JSON entries with stable anchors, `status_kind`,
`inline_urls`, normalised version and 1-based line spans; `apply-status` rewrites only targeted
`Status:` lines, dry-run by default, atomic and compare-and-swap guarded with `--write`.
Requirements PARSE-01..04. Clustering, PII, templates and GitHub calls are other phases.

</domain>

<decisions>
## Implementation Decisions

### Carried forward (Phase 1, not re-asked)
- Stdlib only; frozen slotted dataclasses + `StrEnum`; exit codes 0/1/2; stdout is one `schema_version` JSON object, diagnostics to stderr; `--config` required; subcommands check their own paths (D-09: missing/unreadable `log_path` exits 1); field labels come from the profile `fields` map (Phase 1 D-01, D-04, D-05, D-09, D-11, D-12).
- The JSON contracts in `.planning/research/ARCHITECTURE.md` §"1. parse Output" and §"6. apply-status" are the starting shape; the decisions below override them where they differ.

### Entry boundaries and anchors
- **D-16:** An entry starts at a line beginning `## ` followed by an ISO date `YYYY-MM-DD`, outside any fenced code block, and runs to the line before the next entry heading or EOF. Fence tracking follows CommonMark: a backtick or `~` run of length ≥3 opens; only the same character with length ≥ the opener closes. Text before the first entry (preamble, the example template inside a fence) is not an entry.
- **D-17:** A `## ` heading outside a fence with no leading ISO date is a parse error: exit 2, stderr names the line number. (The real log has none; relaxing later is cheap.)
- **D-18:** `anchor = f"{date}:{sha256(normalized_heading)[:8]}"`, where `normalized_heading` is the heading text after `## `, NFC-normalised, outer whitespace stripped, internal whitespace runs collapsed to one space, UTF-8 encoded. Identical normalised headings get `-2`, `-3` suffixes in file order (stable because the log is append-only). — **Reversibility:** one-way — anchors are written into approved plan files and `apply-status` inputs consumed by Phases 5–6; changing the recipe orphans every saved anchor.

### Fields, status and version
- **D-19:** A field is a top-level bullet `- **<Label>:** <value>` whose label matches a profile `fields` value; its value runs through continuation lines (indented lines, nested lists) until the next top-level bullet, blank-line-separated non-indented text, or entry end. Fields are emitted by role; labelled bullets not in the profile map go in `extra_fields` (label → value) so nothing is silently dropped.
  **2026-12-09 operator amendment:** An unindented ATX heading, thematic break, or block quote also ends the open field, even immediately after its value. Ordinary unindented prose directly after the field and indented continuation still join the value. This supersedes the corresponding continuation rule in Plan 02-03.
- **D-20:** The same mapped label twice in one entry is a parse error (exit 2, entry anchor + both line numbers): it would make the CAS target ambiguous. A missing optional or required role yields `null`; the entry is still emitted (clustering decides what to do with gaps).
- **D-21:** `status_kind` StrEnum: `open | triaged | upstreamed | bypassed | wont-fix | closed | other | missing`, taken from the lower-cased leading token of the status value before whitespace or `(`. Unrecognised token → `other`; no Status line → `missing`. ARCHITECTURE.md's `fixed` is dropped (0 uses in the real log; `closed` has 1). `status_raw` is the exact value text after `**Status:** ` (multi-line included).
- **D-22:** Version is emitted as `version_raw` (exact text), `version_package` (e.g. `@opengsd/gsd-core` or `null`) and `version_norm` (`X.Y.Z` string or `null`). Handles `@org/pkg 1.23.0`, backtick-wrapped JSON `{"packageName":…,"version":…}` (parsed with `json`), bare `X.Y.Z`, and `unknown`/absent → `null`s. No version comparison here (Phase 3).
- **D-23:** `inline_urls`: every `http(s)://` URL in the entry (heading and body), in order of first appearance, de-duplicated, trailing `)`/`.`/`,`/backtick punctuation trimmed. `upstream_refs`: issue numbers for the profile's `upstream_repo` from full issue URLs (comment fragments included) and `owner/name#N` shorthand, sorted unique.

### Line spans and losslessness
- **D-24:** Spans are 1-based inclusive line numbers: `heading_line`, `end_line`, `status_line` (`null` when missing). Lines split on LF only (not `str.splitlines`, which also splits on U+000B, U+001C, U+2028 and others), keeping each line's own ending (LF or CRLF) and any BOM.
- **D-25:** Parse output does not carry raw entry text. Losslessness is proven by test: slicing the original bytes by the emitted spans plus the preamble reproduces the file byte-for-byte. Non-UTF-8 log content exits 2 with the byte offset.

### apply-status contract
- **D-26:** Input file (`--updates <path>`): `{"schema_version": 1, "updates": [{"anchor", "expected_status_raw", "new_status"}]}`. CAS compares `expected_status_raw` byte-exactly with the entry's current `status_raw`. `new_status` must be non-empty and single-line; the rewritten line keeps the original label, bullet prefix and line ending.
- **D-27:** All-or-nothing: any unknown anchor, CAS mismatch, entry with no Status line, multi-line current status, duplicate anchor in the batch, or invalid `new_status` → nothing is written; every problem is listed in `conflicts[]` (collect-all, like Phase 1 D-13) and the exit code is 2. No Status line is ever inserted.
- **D-28:** Output is always the JSON object on stdout (`dry_run`, `applied_count`, `conflicts`, `unified_diff`) — the diff is a string field, not raw stdout, preserving D-05; humans read it with `jq -r .unified_diff`. Dry run never opens `log_path` for writing. — **Reversibility:** costly — the Phase 6 skill parses this object.
- **D-29:** `--write`: resolve symlinks to the real target; write a temp file in the target's directory; copy the original mode bits; `fsync` the temp file; immediately before `os.replace`, re-read the target and abort (exit 2, conflict) if its bytes differ from what was planned against; `os.replace`, then `fsync` the directory. The symlink itself is untouched; untouched lines are copied as original bytes. Temp file is removed on any failure. No file locking (single-operator tool).

### Resolved after research (`--auto`: research recommendation adopted)
- **D-31:** A fence still open at EOF is a parse error: exit 2, stderr names the opener line (otherwise every later entry vanishes silently).
- **D-32:** `--write` refuses a target with `st_nlink > 1` (conflict `hard_links`, exit 2), because `os.replace` creates a new inode and other links would keep the old text. "Preserved metadata" means mode bits; owner, xattrs and ACLs are not copied.
- **D-33:** `--updates` file errors: unreadable → exit 1 (like D-09); not JSON / wrong `schema_version` / wrong shape / invalid text (e.g. lone surrogates) → one stderr line per problem, exit 2, no stdout. Per-update problems go in `conflicts[]` on stdout, exit 2.
- **D-34:** Conflict object: `{"index": int, "anchor": str | null, "reason": <code>, "detail": str}` with a closed `ConflictReason` StrEnum: `unknown_anchor`, `cas_mismatch`, `no_status_line`, `multiline_status`, `duplicate_anchor`, `invalid_new_status`, `stale_file`, `hard_links`. — **Reversibility:** costly — the Phase 6 skill branches on these codes.

### Tests
- **D-30:** Fixtures are synthetic excerpts that mirror the real log's patterns (fenced `## ` heading, parenthetical/trailing status notes, multi-line fields, missing Status, three version formats, CRLF file, symlinked log). The real log is not copied into the repo (personal data); reading it read-only is Phase 6's SKILL-03 check. Each guard (fence, CAS, atomic write, symlink, mode) gets a must-trip and a must-pass case (SAFE-03).

### Claude's Discretion
- Internal parser structure (line state machine per ARCHITECTURE.md), dataclass names (`IncidentEntry` etc.), module/test layout, diff header paths.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements and scope
- `.planning/REQUIREMENTS.md` — PARSE-01..04, SAFE-03 (negative controls), SKILL-03 (real-log dry run, later phase)
- `.planning/ROADMAP.md` §"Phase 2" — success criteria 1–4
- `docs/SPEC.md` — CLI table (`parse`, `apply-status`), lossless-update principle, build order item 2

### Contracts and design
- `.planning/research/ARCHITECTURE.md` §"1. parse Output", §"6. apply-status Input & Output", parser.py row, fence anti-pattern — base JSON shapes (overridden by D-16..D-29)
- `.planning/research/PITFALLS.md` — parser and atomic-write pitfalls
- `.planning/phases/01-project-scaffold-shared-models-profile-config/01-CONTEXT.md` — D-01..D-15 (exit codes, stdout contract, profile `fields`)

### Real-world input (read-only)
- `~/.config/agents/gsd-manual-fix-incidents.md` — the log this must parse (206 entries + 1 fenced example whose own Status line is not an entry; statuses open 155, upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1; ~4 without Status; LF only). Do not copy into the repo.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/incedental/models.py`: `ExitCode`, `FieldRole` (status, version, component, artifact, summary, evidence, recurrence) — add `StatusKind` and entry dataclasses here.
- `src/incedental/config.py`: `load_profile` gives `log_path` (absolute), `fields`, `upstream_repo`.
- `src/incedental/cli.py`: `build_parser`, `_Parser` (usage errors exit 1), `_escaped` for stderr text, stub dispatch for `parse`/`apply-status` to replace.

### Established Patterns
- Collect-all error reporting with one stderr line per problem; hostile input must exit 2, never a traceback (Phase 1 gap plans 06–08).
- Tests in `tests/` per concern; `ruff`, `mypy --strict`, `pytest` gates.

### Integration Points
- New `src/incedental/parser.py`; CLI wires `parse` and `apply-status --updates <path> [--write]`. Phase 3 `cluster` consumes `list[IncidentEntry]`; Phase 5 `execute` calls `apply_status_updates`.

</code_context>

<specifics>
## Specific Ideas

- Real status values carry trailing notes after the parenthetical (`upstreamed (…) — recurrence`); `status_raw` must keep them verbatim.

</specifics>

<deferred>
## Deferred Ideas

- Inserting a `Status:` line into entries that lack one — not in PARSE-03/04; would need its own requirement.
- File locking for concurrent writers — not needed for a single-operator tool.

</deferred>

---

*Phase: 02-lossless-markdown-parser-atomic-status-updater*
*Context gathered: 2026-12-06*
