# Phase 2: Lossless Markdown Parser & Atomic Status Updater - Research

**Researched:** 2026-12-06
**Domain:** Python 3.15 stdlib line-oriented markdown parsing, unified diffs, crash-safe in-place file update
**Confidence:** HIGH (every stdlib behaviour below was probed on the target interpreter, CPython 3.15.2; CommonMark rules cited from spec 0.31.2)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
### Carried forward (Phase 1, not re-asked)
- Stdlib only; frozen slotted dataclasses + `StrEnum`; exit codes 0/1/2; stdout is one `schema_version` JSON object, diagnostics to stderr; `--config` required; subcommands check their own paths (D-09: missing/unreadable `log_path` exits 1); field labels come from the profile `fields` map (Phase 1 D-01, D-04, D-05, D-09, D-11, D-12).
- The JSON contracts in `.planning/research/ARCHITECTURE.md` §"1. parse Output" and §"6. apply-status" are the starting shape; the decisions below override them where they differ.

### Entry boundaries and anchors
- **D-16:** An entry starts at a line beginning `## ` followed by an ISO date `YYYY-MM-DD`, outside any fenced code block, and runs to the line before the next entry heading or EOF. Fence tracking follows CommonMark: a backtick or `~` run of length ≥3 opens; only the same character with length ≥ the opener closes. Text before the first entry (preamble, the example template inside a fence) is not an entry.
- **D-17:** A `## ` heading outside a fence with no leading ISO date is a parse error: exit 2, stderr names the line number. (The real log has none; relaxing later is cheap.)
- **D-18:** `anchor = f"{date}:{sha256(normalized_heading)[:8]}"`, where `normalized_heading` is the heading text after `## `, NFC-normalised, outer whitespace stripped, internal whitespace runs collapsed to one space, UTF-8 encoded. Identical normalised headings get `-2`, `-3` suffixes in file order (stable because the log is append-only). — **Reversibility:** one-way — anchors are written into approved plan files and `apply-status` inputs consumed by Phases 5–6; changing the recipe orphans every saved anchor.

### Fields, status and version
- **D-19:** A field is a top-level bullet `- **<Label>:** <value>` whose label matches a profile `fields` value; its value runs through continuation lines (indented lines, nested lists) until the next top-level bullet, blank-line-separated non-indented text, or entry end. Fields are emitted by role; labelled bullets not in the profile map go in `extra_fields` (label → value) so nothing is silently dropped.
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

### Tests
- **D-30:** Fixtures are synthetic excerpts that mirror the real log's patterns (fenced `## ` heading, parenthetical/trailing status notes, multi-line fields, missing Status, three version formats, CRLF file, symlinked log). The real log is not copied into the repo (personal data); reading it read-only is Phase 6's SKILL-03 check. Each guard (fence, CAS, atomic write, symlink, mode) gets a must-trip and a must-pass case (SAFE-03).

### Claude's Discretion
- Internal parser structure (line state machine per ARCHITECTURE.md), dataclass names (`IncidentEntry` etc.), module/test layout, diff header paths.

### Deferred Ideas (OUT OF SCOPE)

- Inserting a `Status:` line into entries that lack one — not in PARSE-03/04; would need its own requirement.
- File locking for concurrent writers — not needed for a single-operator tool.

</deferred>
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PARSE-01 | `incedental parse` emits `schema_version: 1` JSON with stable anchors, `status_kind`, `inline_urls`, normalized version, line spans | Line model (Pattern 1), anchor recipe + golden vector (Pattern 3), field/version/URL extraction (Patterns 4-6), JSON output rule (Pitfall 9) |
| PARSE-02 | Fences, multi-line fields, parenthetical Status notes, missing Status, mixed version formats | CommonMark fence state machine (Pattern 2), field continuation rules (Pattern 4), real-log version shapes table (Pattern 5) |
| PARSE-03 | `apply-status --updates` dry run shows a unified diff, never mutates `log_path` | Plan/diff pipeline (Pattern 7), difflib no-final-newline defect (Pitfall 3), read-only dry-run control (Validation) |
| PARSE-04 | `--write` atomic same-dir temp + fsync + replace, preserves symlink/mode/endings/untouched bytes, CAS | Atomic write sequence (Pattern 8), symlink/mode probes (Pitfalls 4-5), failure-injection tests (Validation) |
</phase_requirements>

## Summary

Everything this phase needs is in the stdlib already used by Phase 1: `re`, `hashlib`, `unicodedata`, `json`, `difflib`, `tempfile`, `os`, `stat`, `pathlib`. No package is installed. The work is a small line-oriented state machine over **bytes lines split on LF only**, plus a byte-splicing writer. The parser never re-serialises markdown; `apply-status` replaces whole `Status:` lines in the original `list[bytes]` and writes the join.

Three probe results change how the plan must be written. (1) `difflib.unified_diff` emits a corrupt diff when the changed line is the file's last line and has no trailing newline (`'-s open+s closed'`, no `\ No newline at end of file` marker), so the diff builder must post-process. (2) `os.replace` onto a symlink replaces the symlink with a regular file, and `tempfile.mkstemp` creates files `0o600`, so both `resolve(strict=True)` and an explicit `fchmod` are load-bearing, and each needs a test that fails without it. (3) `json.loads` accepts a lone surrogate (`"\ud800"`) that later raises `UnicodeEncodeError` on `.encode("utf-8")`: an `--updates` file can crash the writer with a traceback unless `new_status` is validated as UTF-8-encodable.

The real log (read-only probe, no content copied) has 207 lines beginning `## `: 206 dated entries plus one template heading inside the only fence (lines 11-21, a ````markdown` block). That fenced template also contains a `- **Status:** open | ...` line, so real-entry status counts are open **155** (CONTEXT.md's 156 includes the template line), upstreamed 27, triaged 10, wont-fix 6, bypassed 3, closed 1 = 202 Status lines, i.e. **4 entries without Status**. LF only, no BOM, ends with `\n`, no indented fences, no multi-line Status or version values.

**Primary recommendation:** one `parser.py` with three layers — `split_lines(bytes) -> list[bytes]` (LF-only, endings kept), `parse_entries(lines, profile) -> ParseResult` (fence-aware state machine), `plan_status_updates(...)` + `write_atomically(...)` — and a test per guard with a must-trip and a must-pass case, the must-trip asserting the exact conflict/diagnostic text.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Line splitting, fence tracking, entry boundaries, anchors | Library (`parser.py`, pure functions) | — | Pure over `bytes`; testable without files; Phases 3/5 import it |
| Field/status/version/URL extraction | Library (`parser.py`) | `models.py` (`StatusKind`, dataclasses) | Vocabulary lives with `ExitCode`/`FieldRole` per Phase 1 |
| Update planning, CAS, diff | Library (`parser.py`, pure) | — | Phase 5 `execute` calls `apply_status_updates` directly |
| Atomic write (resolve, temp, fsync, replace, dir fsync) | Library, single I/O function | — | The only mutating code sits in one function, so failure injection targets one place |
| Arg parsing, exit codes, stdout JSON, stderr escaping | CLI (`cli.py`) | — | Phase 1 D-05/D-09/D-11 contract lives there |

## Standard Stack

### Core (stdlib only — locked)
| Module | Purpose | Notes |
|--------|---------|-------|
| `re` | heading/field/fence/URL/version patterns | compile at module level |
| `hashlib.sha256` | anchor hash | `hexdigest()[:8]` |
| `unicodedata.normalize("NFC", …)` | heading normalisation | |
| `json` | read `--updates`, parse JSON version values, emit output | catch `ValueError` **and** `RecursionError` (Pitfall 6) |
| `difflib.unified_diff` | dry-run/write diff | needs no-EOL post-processing (Pitfall 3) |
| `tempfile.mkstemp` | temp file in target dir | returns fd + path; mode `0o600` (probe) |
| `os.fsync`, `os.fchmod`, `os.replace`, `os.open(dir, O_RDONLY\|O_DIRECTORY)` | durability + atomic swap | dir fsync probed OK on this Linux host |
| `pathlib.Path.resolve(strict=True)` | symlink resolution | raises `FileNotFoundError` on a dangling link (probe) |

Tooling present: ruff 0.17.6, mypy 2.4.1, pytest 9.2.0, CPython 3.15.2 via `uv` [VERIFIED: `uv run … --version` this session]. Baseline suite: 181 passed [VERIFIED: `uv run pytest -q` this session].

## Package Legitimacy Audit

No external packages are installed in this phase (`dependencies = []` in `pyproject.toml`; dev group unchanged). **Packages removed:** none. **Packages flagged:** none.

## Architecture Patterns

### System Architecture Diagram

```
log_path ──read_bytes──► raw bytes ──UTF-8 decode check (byte offset on failure → exit 2)
                              │
                              ▼
                    split_lines: list[bytes] (LF only, ending kept)
                              │
                              ▼
         line state machine: in fence? ─yes─► content line (never heading/field)
                              │no
                              ├─ "## " + ISO date → new entry (anchor = date:sha8 [+ -N])
                              ├─ "## " w/o date  → ParseError (exit 2, line no.)
                              ├─ "- **Label:** v" → field start (mapped role / extra_fields / dup → ParseError)
                              └─ other            → continuation or prose
                              │
                              ▼
                 ParseResult(preamble, entries[spans, fields, status_line])
        ┌─────────────────────┴─────────────────────┐
        ▼                                           ▼
  parse: JSON stdout                    apply-status: load --updates JSON
                                                    │
                                      validate + CAS per update (collect all conflicts)
                                                    │
                                   conflicts? ─yes─► JSON {conflicts, applied 0}, exit 2
                                                    │no
                                      splice Status lines → new list[bytes]
                                                    │
                                     unified diff (str field, no-EOL fixed)
                                                    │
                                --write? ─no─► JSON {dry_run:true}, exit 0 (file never opened for write)
                                                    │yes
            resolve → mkstemp(dir) → fchmod → write → fsync → re-read == original? ─no─► unlink tmp, conflict, exit 2
                                                    │yes
                                     os.replace → fsync(dir) → JSON {dry_run:false}, exit 0
```

### Recommended Project Structure
```
src/incedental/
├── models.py     # + StatusKind StrEnum, IncidentEntry / ParseResult / StatusUpdate / ApplyResult (frozen, slots)
├── parser.py     # split_lines, parse_entries, plan_status_updates, render_diff, write_atomically
└── cli.py        # wire parse + apply-status --updates PATH [--write]
tests/
├── test_parser_lines.py      # LF-only split, BOM, CRLF, decode offset, losslessness
├── test_parser_entries.py    # fences, boundaries, D-17 error, anchors, duplicates
├── test_parser_fields.py     # fields, continuation, D-20 dup, status_kind, version, urls
├── test_apply_status.py      # updates schema, CAS, all-or-nothing, diff text
├── test_atomic_write.py      # symlink, mode, CRLF, failure injection, re-read guard
└── test_cli_parse.py         # subprocess exit codes, stdout JSON shape
```

### Pattern 1: LF-only bytes lines (D-24, D-25)
Keep the file as `list[bytes]`, each element ending in `b"\n"` (or `b"\r\n"`), the last possibly without an ending. Decode the whole file once up front only to validate UTF-8 and get the error offset; then decode each line for matching. Byte `0x0A` never occurs inside a multi-byte UTF-8 sequence, so per-line decode of an already-valid file cannot fail [ASSUMED: UTF-8 design property, consistent with probes].
```python
def split_lines(data: bytes) -> list[bytes]:
    lines: list[bytes] = []
    start = 0
    while (end := data.find(b"\n", start)) != -1:
        lines.append(data[start : end + 1])
        start = end + 1
    if start < len(data):
        lines.append(data[start:])
    return lines
```
Probes [VERIFIED: CPython 3.15.2 this session]: `str.splitlines(keepends=True)` on `"a\u2028b\x0bc\x1cd\re\r\nf\n"` yields 6 pieces (splits on U+2028, VT, FS, lone CR); `bytes.splitlines` still splits a lone `\r`. The loop above yields `[b'x\r\n', b'y\n']` and `[b'x\r\n', b'y']`. Use neither `splitlines` (ARCHITECTURE.md Pattern 1's `splitlines(keepends=True)` sample is superseded by D-24).
- Undecodable input: `b"ok\n\xff\xfe".decode("utf-8")` raises `UnicodeDecodeError` with `.start == 3` (absolute byte offset) [VERIFIED: probe] → exit 2 naming byte 3.
- BOM: after a plain `utf-8` decode, `"\ufeff## 2026-…".startswith("## ")` is `False` [VERIFIED: probe]. Strip a leading U+FEFF from line 1's *text* before matching; keep the bytes untouched.
- Matching text = decoded line with its ending removed (`removesuffix("\n")` then `removesuffix("\r")`).

### Pattern 2: CommonMark fence state (D-16)
Rules [CITED: spec.commonmark.org/0.31.2/#fenced-code-blocks]: the opener is ≥3 backticks or tildes "preceded by up to three spaces of indentation"; "If the info string comes after a backtick fence, it may not contain any backtick characters"; the closer is "of the same type … with at least as many backticks or tildes as the opening code fence", "may be preceded by up to three spaces of indentation" and "may be followed only by spaces or tabs"; an unclosed block runs to the end of the document.
```python
FENCE_OPEN = re.compile(r"^ {0,3}(?P<run>`{3,}|~{3,})(?P<info>.*)$")
FENCE_CLOSE = re.compile(r"^ {0,3}(?P<run>`{3,}|~{3,})[ \t]*$")

def _fence_opener(text: str) -> str | None:
    match = FENCE_OPEN.match(text)
    if match is None or (match["run"][0] == "`" and "`" in match["info"]):
        return None
    return match["run"]

def _closes(text: str, opener: str) -> bool:
    match = FENCE_CLOSE.match(text)
    return match is not None and match["run"][0] == opener[0] and len(match["run"]) >= len(opener)
```
Probe of the opener regex [VERIFIED: probe]: ````markdown` opens; a 4-space-indented ````` does not; `~~~~` opens; ```` a\`b` matches the regex, so the info-string rule in the helper is what rejects it. Fence lines and lines inside a fence are never headings and never field starts; inside an entry they are continuation text of the current field (if any). Container-level fences (inside list items indented ≥4) are not tracked; harmless because D-16 headings must start at column 0 [VERIFIED: real log has 0 indented fences] [ASSUMED: other logs may differ].

### Pattern 3: Anchor recipe (D-18) with a golden vector
```python
def normalize_heading(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())

def heading_hash(text: str) -> str:
    return hashlib.sha256(normalize_heading(text).encode("utf-8")).hexdigest()[:8]
```
- Golden vector [VERIFIED: probe]: `"Caf\u00e9  x "` and `"Cafe\u0301 x"` normalise equal; hash `a4eba87b`. Pin it in a test: D-18 is one-way.
- `str.split()` with no argument splits on all Unicode whitespace (probe: NBSP U+00A0, U+3000 and `\x1c` all split; `re.split(r"[ \t]+")` does not split NBSP). That is the "whitespace run" definition this recipe freezes; pin one NBSP case so a later switch to `[ \t]+` is caught.
- `str.strip()` removes a trailing `\r` [VERIFIED: probe], so LF and CRLF copies of a log give identical anchors — test it.
- Heading text = text after `## ` (includes the date). Duplicates: count normalised headings in file order; the 2nd gets `-2`.

### Pattern 4: Fields and continuation (D-19, D-20, D-21)
```python
FIELD = re.compile(r"^- \*\*(?P<label>[^*\n]+?):\*\*(?: (?P<value>.*))?$")
```
- Map label→role by inverting `profile.fields` (`Mapping[FieldRole, str]`, src/incedental/config.py:26). `STATUS` is required, `VERSION` is optional [VERIFIED: src/incedental/config.py:70-75 — `REQUIRED_FIELD_ROLES: tuple[FieldRole, ...] = (FieldRole.STATUS, FieldRole.COMPONENT, FieldRole.ARTIFACT, FieldRole.SUMMARY,)`], so a profile without a version label yields `version_*` nulls.
- Continuation per D-19: after a field start, a line belongs to it if it is indented, inside a fence, or a non-blank non-bullet line directly following (no blank between); a blank line stays pending until the next non-blank line decides (indented → continue; non-indented → end). Trailing blank lines are not part of the value.
- `status_raw`: exact text after `**Status:** ` on the first line; continuation lines appended as `"\n" + line_text_without_ending` (indentation kept). Recommended join (discretion): it keeps `\r` out of JSON, and multi-line statuses are unwritable anyway (D-27).
- `status_kind`: `re.match(r"[^\s(]+", status_raw)` lower-cased, mapped to `StatusKind`, else `other`; no line → `missing`. Real-log shapes: `open`, `open (`, `triaged (`, `upstreamed (`, `wont-fix (`, `bypassed (`, `closed (` [VERIFIED: rg on the real log, structure only].
- Field detection only outside fences: a `- **Status:**` inside a fenced block in an entry must not become the status line (it would make code-block text CAS-writable).

### Pattern 5: Version shapes (D-22)
Real-log value shapes (digits replaced by N) [VERIFIED: rg on the real log this session]:

| Count | Shape | Expected `(package, norm)` |
|------:|-------|------------------|
| 119 | `{"packageName":"@opengsd/gsd-core","version":"N.N.N"}` | pkg, N.N.N |
| 72 | `@opengsd/gsd-core N.N.N` | pkg, N.N.N |
| 6 | backtick-wrapped JSON | pkg, N.N.N |
| 2 | `@opengsd/gsd-core N.N.N (note …)` | pkg, N.N.N |
| 1 | `source checkout @opengsd/gsd-core N.N.N` | pkg, N.N.N (package found mid-string) |
| 2 | `@opengsd/gsd-core unknown`, `… unknown (phase N.N closed N-N-N/N)` | pkg, null — the `N.N` and the dashed date must not match |
| 1 | `gsd-core (installed ~/…, N-N-N)` | null, null |
| 1 | `<output of …>` — inside the fenced template, not an entry | — |

Algorithm: strip; strip one surrounding pair of backticks; if it starts with `{` → `json.loads` inside `try/except (ValueError, RecursionError)`, take `packageName`/`version` only when they are `str`; else search `(?P<pkg>@[\w.-]+/[\w.-]+)\s+(?P<ver>\S+)`; else a bare leading `\d+\.\d+\.\d+`. Set `version_norm` only when the version token fully matches `(\d{1,9})\.(\d{1,9})\.(\d{1,9})` (bounded digits avoid the `int()` digit-limit `ValueError` class Phase 1 hit for `min_version_for_active`). Recommend keeping the matched text verbatim rather than re-formatting leading zeros (discretion).

### Pattern 6: URLs and upstream refs (D-23)
```python
URL = re.compile(r"https?://[^\s<>\"'`]+")
TRAIL = ").,`"   # D-23's list; trim repeatedly from the right
issue_url = re.compile(rf"https://github\.com/{re.escape(repo)}/issues/(\d+)", re.IGNORECASE)
shorthand = re.compile(rf"(?<![\w./-]){re.escape(repo)}#(\d+)\b", re.IGNORECASE)
```
De-duplicate preserving first appearance (`dict.fromkeys`). `/issues/123#issuecomment-9` → 123. `/pull/N` is not an issue ref per D-23. `IGNORECASE` assumes GitHub owner/repo names are case-insensitive [ASSUMED]; drop the flag for exact matching.

### Pattern 7: Status rewrite, plan, diff (D-26..D-28)
- Rewrite: `prefix = line[: end of b"**Status:** "]`; `new = prefix + new_status.encode("utf-8") + ending`, where `ending` is `b"\r\n"`, `b"\n"` or `b""` taken from the old line. Every other list element is the original object.
- The plan is pure: `(lines, parse_result, updates) -> (new_lines, conflicts)`. Validate every update before splicing (collect-all). Recommended (discretion, consistent with D-27): with any conflict, `applied_count = 0` and `unified_diff = ""` even in dry run, so dry run shows exactly what `--write` would do.
- `new_status` is invalid when: empty or whitespace-only; `new_status.splitlines() != [new_status]` (catches `\n`, `\r`, VT, FF, FS–RS, NEL, U+2028/2029); or not UTF-8-encodable (a lone surrogate from JSON — probe: `json.loads` returns U+D800 and `.encode` raises `surrogates not allowed`) [VERIFIED: probe].
- Diff: decode old/new lines (endings kept), `difflib.unified_diff(old, new, f"a/{name}", f"b/{name}")`, then fix no-EOL lines (Pitfall 3). Use the basename in headers: the absolute path contains the home directory, which later PII-guard phases scan for.

### Pattern 8: Atomic write (D-29)
```python
def write_atomically(path: Path, planned_against: bytes, new_data: bytes) -> None:
    target = path.resolve(strict=True)
    mode = stat.S_IMODE(target.stat().st_mode)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), mode)
            handle.write(new_data)
            handle.flush()
            os.fsync(handle.fileno())
        if target.read_bytes() != planned_against:
            raise StaleLogError(target)          # → conflict, exit 2
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    dir_fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
```
Probes [VERIFIED: CPython 3.15.2, this host]: `mkstemp` mode `0o600`; after `chmod` to an original `0o640` the temp reports `0o640`; `os.replace(tmp, link)` leaves `link.is_symlink() == False` and the real file unchanged (symlink clobbered); `link.resolve(strict=True) == real`; a dangling link raises `FileNotFoundError`; `os.open(dir, O_RDONLY|O_DIRECTORY)` + `fsync` succeeds. The re-read compares whole bytes (D-29); a window between re-read and replace remains (accepted: no locking, D-29). After `os.replace` there is no temp to remove; a dir-fsync failure after it is reported (exit 1) with the new content already in place.

### Anti-Patterns to Avoid
- **`str.splitlines`/`bytes.splitlines`:** split on more than LF; breaks spans and losslessness (D-24).
- **Re-serialising entries:** ARCHITECTURE.md Anti-Pattern 1; only ever splice whole original line objects.
- **`NamedTemporaryFile()` without `dir=`:** `/tmp` is tmpfs on this host → `EXDEV` on replace (PITFALLS.md Pitfall 2).
- **Replacing via the symlink path:** clobbers the link (probed).
- **Field match inside fences:** makes fenced example text CAS-writable.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Diff generation | custom hunk builder | `difflib.unified_diff` + no-EOL post-fix | hunk headers/context are easy to get wrong |
| Temp naming/creation | `path + ".tmp"` | `tempfile.mkstemp(dir=…)` | unique names, `O_EXCL`, never clobbers a stale temp |
| Unicode normalisation | manual tables | `unicodedata.normalize("NFC")` | |
| Duplicate-key detection in `--updates` | ad-hoc checks | Phase 1's `object_pairs_hook` pattern (`_ProfileObject`, config.py:95) | same collect-all semantics as profiles |
| Stderr escaping of log-derived text | a new escaper | `cli._escaped` | headings are untrusted text |

## Common Pitfalls

### Pitfall 1: Template entry counted / template Status miscounted
The fenced preamble example is a heading plus a `- **Status:** open | …` line; naive counts give 207 entries and open 156. Verification on the real log expects 206 entries, 4 `missing`, open 155 [VERIFIED: rg line counts this session; template is lines 11-21].

### Pitfall 2: CRLF and anchors
A `\r` left on heading text changes the hash unless stripped; `str.strip()` handles it. Test the same log as LF and CRLF → same anchors, CRLF preserved on rewrite.

### Pitfall 3: difflib and a last line without newline
Probe [VERIFIED]: `unified_diff(["x\n","s open"], ["x\n","s closed"], "a", "b")` returns `'--- a\n+++ b\n@@ -1,2 +1,2 @@\n x\n-s open+s closed'`. Fix: for each yielded line not ending in `"\n"`, emit it + `"\n\\ No newline at end of file\n"` (GNU diff convention). Must-trip fixture: a log whose last line is the targeted Status line with no final newline.

### Pitfall 4: Symlink clobber — see the Pattern 8 probe.

### Pitfall 5: Mode drift — `mkstemp` is `0o600`; test with an original mode that is neither `0o600` nor the umask default (use `0o640`).

### Pitfall 6: Hostile `--updates` input crashes with a traceback
Lone surrogates, non-object items, non-string fields, `schema_version` not `1`, deeply nested JSON (`json.loads("["*200000)` raises `RecursionError`, not `ValueError` [VERIFIED: probe]). Phase 1 established "hostile input exits 2, never a traceback". The same `RecursionError` path applies to version values starting with `{`.

### Pitfall 7: Unclosed fence swallows the rest of the log
Under CommonMark an unclosed fence runs to EOF, so every later entry silently disappears (entry_count drops, no error). D-16 does not say what to report — see Open Questions.

### Pitfall 8: `tmp_path` is tmpfs here
Tests cannot reproduce `EXDEV`; assert the structure instead (spy on `tempfile.mkstemp` and check `dir == target.parent`).

### Pitfall 9: Terminal control text via stdout JSON
Log text can carry C1 controls or U+2028. Keep `json.dumps` at its default `ensure_ascii=True`, which escapes all non-ASCII [ASSUMED: `ensure_ascii=False` would emit C1 controls raw].

### Pitfall 10: Phase 1 stub tests break
`tests/test_cli.py` asserts `parse` and `apply-status` print `not implemented yet` and exit 1 (`PARSE_STUB_LINE`, `test_parse_stub_reached_through_module_entrypoint`, `…_console_script`, `…_not_reached_when_profile_is_missing`, and the `test_subcommand_stub_runs_after_profile_load` parametrize list) [VERIFIED: read tests/test_cli.py:15-131]. Retarget them to a still-stubbed subcommand (e.g. `cluster`) in the same task that wires `parse`, or the suite goes red.

## Code Examples

Exit codes [VERIFIED: src/incedental/models.py — `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`]; stdout is one JSON object, diagnostics one per line on stderr through `_escaped` (Phase 1 D-05/D-11).

Losslessness test (D-25):
```python
def test_spans_reassemble_file_exactly(sample_bytes: bytes, profile: Profile) -> None:
    lines = split_lines(sample_bytes)
    result = parse_entries(lines, profile)
    first = result.entries[0].heading_line
    pieces = lines[: first - 1] + [
        line for e in result.entries for line in lines[e.heading_line - 1 : e.end_line]
    ]
    assert b"".join(pieces) == sample_bytes
```

## State of the Art

| Old (ARCHITECTURE.md) | Current (CONTEXT.md) | Impact |
|-----------------------|----------------------|--------|
| `splitlines(keepends=True)` | LF-only split (D-24) | Pattern 1 helper |
| `status_line_index` 0-based | `heading_line`/`end_line`/`status_line` 1-based inclusive (D-24) | rename fields |
| `status_kind` incl. `fixed` | `closed`, `missing`; no `fixed` (D-21) | `StatusKind` |
| `version_norm` only | `version_raw`, `version_package`, `version_norm` (D-22) | three fields |
| `NamedTemporaryFile(delete=False)` | `mkstemp` + fchmod + re-read guard + dir fsync (D-29) | Pattern 8 |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Per-line decode of a valid UTF-8 file cannot fail | Pattern 1 | Low: one more error path |
| A2 | Other logs may use indented (container) fences | Pattern 2 | A missed boundary in such logs |
| A3 | GitHub owner/repo names are case-insensitive → `IGNORECASE` | Pattern 6 | Spurious or missed refs |
| A4 | `ensure_ascii=False` would emit C1 controls raw | Pitfall 9 | None if the default is kept |
| A5 | `os.replace` gives a new inode: hard links keep old text; owner, xattrs and ACLs are not copied; SELinux label comes from the directory default | Open Q2 | Metadata beyond mode bits not preserved |

## Open Questions (RESOLVED)

1. **Unclosed fence at EOF.** Known: CommonMark runs it to EOF and later entries vanish silently. Recommendation: make a fence still open at EOF a parse error (exit 2, opener line), matching D-17's strictness. A behaviour choice not covered by D-16. **RESOLVED: D-31** (Plan 02).
2. **Hard links / metadata beyond mode.** `os.replace` makes a new inode (A5). Recommendation: refuse `--write` when `st_nlink > 1` (conflict, exit 2) and define "metadata" in tests as mode bits. Not decided by D-29. **RESOLVED: D-32** (Plans 08, 09).
3. **File-level `--updates` errors vs D-28 "always the JSON object".** Recommendation: unreadable file → exit 1 (like D-09); not JSON / wrong `schema_version` / wrong shape → stderr lines, exit 2, no stdout (like an invalid profile); per-update problems (unknown anchor, CAS, no Status line, multi-line status, duplicate anchor, invalid `new_status`) → `conflicts[]` in the stdout object, exit 2. **RESOLVED: D-33** (Plans 05, 06).
4. **Conflict object shape** (D-28 costly to change). Recommendation: `{"index": int, "anchor": str | null, "reason": <code>, "detail": str}` with a closed `reason` StrEnum (`unknown_anchor`, `cas_mismatch`, `no_status_line`, `multiline_status`, `duplicate_anchor`, `invalid_new_status`, `stale_file`) so Phase 6 branches on codes, not text. **RESOLVED: D-34**, which adds `hard_links` (Plans 05, 07, 09).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CPython | all | ✓ | 3.15.2 | — |
| uv | test/lint runs | ✓ | used this session | — |
| pytest / ruff / mypy | gates | ✓ | 9.2.0 / 0.17.6 / 2.4.1 | — |

Symlinks, `fchmod` and `O_DIRECTORY` dir fsync work on this host [VERIFIED: probe]. No missing dependencies.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (`[tool.pytest.ini_options]` in pyproject.toml) |
| Config file | pyproject.toml |
| Quick run command | `uv run pytest -q tests/test_parser_lines.py tests/test_parser_entries.py tests/test_parser_fields.py tests/test_apply_status.py tests/test_atomic_write.py` |
| Full suite command | `uv run ruff check && uv run ruff format --check && uv run mypy --strict src tests && uv run pytest -q` |

### Phase Requirements → Test Map
Each guard has a must-trip (the opposite result must appear; assert the exact diagnostic or conflict `reason`) and a must-pass case.

| Req | Guard | Must-trip | Must-pass |
|-----|-------|-----------|-----------|
| PARSE-02 | fence | `## 2026-01-01 …` inside ````` is not an entry; `~~~` inside a backtick fence does not close it; a shorter closer does not close; ```` a\`b` does not open | the same heading outside the fence is an entry (count +1); a longer closer closes |
| PARSE-02 | D-17 | `## Notes` outside a fence → exit 2, stderr names line N | `## Notes` inside a fence → exit 0 |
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
| PARSE-04 | re-read guard | a spy wraps `os.fsync` so its first call appends a byte to the target → `stale_file`, target keeps the appended byte, no temp left | unmodified target → replaced |
| PARSE-04 | symlink | control: a raw `os.replace` onto the link makes `is_symlink()` False | via `apply-status --write` the link stays a symlink and the real file has the new content |
| PARSE-04 | mode | control: a fresh `mkstemp` file is `0o600` ≠ `0o640` | the written file keeps `0o640` |
| PARSE-04 | temp cleanup | monkeypatch `os.replace` to raise `OSError` → original bytes intact, directory listing equal to before | success leaves no `.*.tmp` |
| PARSE-04 | untouched bytes | control: target line differs | CRLF file: every non-target line is byte-identical and the target keeps `\r\n` |
| PARSE-04 | new_status | `"a\nb"`, `""`, `"\u2028"`, a lone surrogate → `invalid_new_status`, no traceback | plain text → applied |

### Sampling Rate
- Per task commit: quick run command. Per wave merge and phase gate: full suite command green.

### Wave 0 Gaps
- [ ] Synthetic fixture builder (conftest helper returning bytes; CRLF variant via `replace(b"\n", b"\r\n")`); no real-log content (D-30).
- [ ] Retarget the Phase 1 stub tests in `tests/test_cli.py` (Pitfall 10).
- Optional, read-only, nothing committed: `incedental parse` on the real log should report 206 entries and open 155 / upstreamed 27 / triaged 10 / wont-fix 6 / bypassed 3 / closed 1 / missing 4.

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | — |
| V3 Session Management | no | — |
| V4 Access Control | no | single-operator local tool |
| V5 Input Validation | yes | strict `--updates` schema, collect-all, `new_status` single-line and encodable; log text treated as untrusted |
| V6 Cryptography | no | sha256 is an identifier here, not a security control |
| V12 Files and Resources | yes | resolve symlinks, same-dir `mkstemp` (O_EXCL), mode preserved, temp removed on failure |

### Known Threat Patterns
| Pattern | STRIDE | Mitigation |
|---------|--------|------------|
| Stale overwrite of a concurrent edit | Tampering | CAS + whole-file re-read before replace |
| Control characters from the log reaching a terminal | Tampering | `ensure_ascii=True` JSON; `_escaped` on stderr |
| Crash leaves a half-written log | Tampering/DoS | temp + fsync + replace + dir fsync |
| Symlink clobber | Tampering | `resolve(strict=True)` |
| Home path in diff headers | Information disclosure | basename-only headers |

## Sources

### Primary (HIGH)
- Probes on CPython 3.15.2 this session: splitlines, decode offsets, BOM, difflib (incl. the no-EOL defect), NFC/whitespace, mkstemp mode, replace over a symlink, resolve(strict), dir fsync, json surrogate and recursion.
- CommonMark Spec 0.31.2 §4.5 Fenced code blocks — https://spec.commonmark.org/0.31.2/#fenced-code-blocks
- Repo files read this session: 02-CONTEXT.md, REQUIREMENTS.md, STATE.md, models.py, cli.py, config.py (15-33, 70-75), tests/test_cli.py (15-131), conftest.py, pyproject.toml, ARCHITECTURE.md §1/§6/Pattern 1, PITFALLS.md Pitfalls 1-2.
- Real log: structure-only `rg` counts; no content copied.

## Metadata
**Confidence:** stack HIGH (stdlib, probed); architecture HIGH (decisions locked, patterns probed); pitfalls HIGH for probed items, MEDIUM for A1-A5.
**Research date:** 2026-12-06. **Valid until:** 2027-01-05.
