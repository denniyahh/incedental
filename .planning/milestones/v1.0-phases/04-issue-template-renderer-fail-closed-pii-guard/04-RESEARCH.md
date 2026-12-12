# Phase 04: Issue Template Renderer & Fail-Closed PII Guard - Research

**Researched:** 2026-12-10
**Domain:** stdlib GitHub Issue Form subset parsing, safe draft rendering, and fail-closed PII scanning
**Confidence:** HIGH for repository contracts; MEDIUM for evolving GitHub schema details

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Template selection and fallback

- **D-42:** Use the configured `issue_template` only. Preserve Phase 1's lexical containment check and verify strict resolved containment against `local_checkout` before reading. An omitted or genuinely missing form, legacy Markdown template, or unsupported Issue Form syntax selects the complete standard scaffold from architecture Pattern 3. Report a configured form's fallback reason without quoting source text. An escaping path, inaccessible checkout, or other read failure is an error.
- **D-43:** Parse the supported Issue Form subset as a whole. A single unsupported field or construct that affects rendering selects the standard scaffold. A `markdown` banner is a supported element that is skipped. Keep runtime dependencies empty.

#### Draft scaffold

- **D-44:** Use the versioned JSON in architecture §3. Preserve source field order, headings, required markers, dropdown/checkbox options, and textarea fences for `render:`. Leave content, selections, and attestations for the drafter. Use a checkout-relative template source and keep diagnostics on stderr.

#### Scan coverage and diagnostics

- **D-45:** Scan plain UTF-8 drafts as text and JSON plans as decoded strings, including escaped text in titles, upstream bodies, comments, and fork titles and bodies. Use one reusable scan entry point for rendered strings so Phase 5 can check exactly what it will send. Built-ins cover private paths in Unix/macOS/Windows, dash-encoded and URL-encoded forms, plus recognized credentials. Apply the loaded profile regexes with stdlib regex semantics and support inline flags.
- **D-46:** Keep the JSON result and exit code contract in architecture §4 and Phase 1 D-05. A hit exits 2. Invalid input or scanner failure must return nonzero and withhold a passing verdict. Report findings by rule and location with a fixed redaction marker. Keep matched text, adjacent source text, raw profile patterns, and private absolute paths out of scan results and scanner diagnostics. Use an opaque input identifier for the result's `target`.
- **D-47:** Pair synthetic must-trip cases with clean must-pass cases. Exercise encodings, each outbound surface, and a scanner failure. Assert the intended rule or diagnostic and the absence of planted text in both output streams. Run the existing parser and atomic-write controls covered by SAFE-03.

### the agent's Discretion

Choose the strict subset grammar, resource limits, and typed interfaces during research and planning. Keep measurements scoped to tested detector classes and input forms.

### Deferred Ideas (OUT OF SCOPE)

Phase 5 integrates the scanner at GitHub execution. Phase 04.1 already tracks repository supply-chain scanning.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SAFE-01 | User can run `incedental render-template` to parse `.github/ISSUE_TEMPLATE/*.yml` via an indentation-aware stdlib YAML-subset parser (`input`, `textarea` with `render:` fences, `dropdown`, `checkboxes`, skipping `markdown` banners) with a clean Markdown fallback when absent or unsupported | Strict grammar, resolved-path gate, whole-form fallback, renderer rules, and template test matrix below. [VERIFIED: `.planning/REQUIREMENTS.md:29-33`; verbatim value: `SAFE-01`] |
| SAFE-02 | User can run `incedental pii-check <file>` to scan drafts and plans (including titles, upstream bodies, and fork bodies) against profile `pii_patterns` plus built-in path/secret regexes (Unix/macOS/Windows home paths, dash-encoded session paths, URL-encoded paths), failing closed on any hit or scanner error | Reusable scanner boundary, decoded-JSON traversal, detector classes, privacy-safe findings, and failure routing below. [VERIFIED: `.planning/REQUIREMENTS.md:29-33`; verbatim value: `SAFE-02`] |
| SAFE-03 | PII guard, parser edge cases, and atomic writer include must-trip and must-pass negative-control tests proving each guard catches failures | Paired controls and reuse of the existing parser/atomic suites below. [VERIFIED: `.planning/REQUIREMENTS.md:29-33`; verbatim value: `SAFE-03`] |
</phase_requirements>

## Summary

Implement two isolated stdlib modules, `template.py` and `pii.py`, and replace only the two corresponding CLI stubs. The repository already fixes the process contract: stdout is one versioned JSON object on success or a PII hit, diagnostics go to stderr, and exit values are verbatim `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`. [VERIFIED: `src/incedental/models.py:8-18`; quoted values: `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`] The registered names are verbatim `"render-template"` and `"pii-check"`, but both still reach `not implemented yet`. [VERIFIED: `src/incedental/cli.py:28-36,126-138`; quoted values: `"render-template"`, `"pii-check"`, `not implemented yet`]

The renderer should deliberately not become a general YAML implementation. It should accept the documented form elements and the narrow scalar/list/block syntax needed to extract them, reject duplicate or structurally ambiguous content, and fall back as a whole. GitHub currently documents an optional unique `id`, non-submitted `markdown`, `textarea.attributes.render`, dropdown string choices, and per-checkbox-option `required`; an `upload` element exists outside this phase's locked subset and therefore triggers whole-form fallback when encountered. [CITED: https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema]

The PII guard should scan logical outbound strings, never serialize and rescan a lossy approximation. For JSON, decode first and walk every string, preserving duplicates through `object_pairs_hook`; for plain text, scan the text directly. Findings contain stable rule identity and location but always use the fixed redaction marker, never `Match.group()` or neighboring source. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:25-29`; quoted decision values: `Scan plain UTF-8 drafts as text and JSON plans as decoded strings`, `A hit exits 2`, `fixed redaction marker`]

**Primary recommendation:** Plan three TDD slices: typed contracts and template parser/renderer, reusable PII scanner and file decoder, then CLI integration plus SAFE-03 regression controls.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|--------------|----------------|-----------|
| Resolve and read configured template | API / Backend | Database / Storage | Local CLI business logic owns validation; the filesystem supplies the untrusted file. |
| Parse and render Issue Form | API / Backend | — | Deterministic transformation produces the JSON/scaffold without browser or service work. |
| Decode and scan draft/plan | API / Backend | Database / Storage | Scanner policy belongs in reusable application code; file reading is only the CLI adapter. |
| Recheck final GitHub payload | API / Backend | — | Explicitly deferred to Phase 5; Phase 4 provides the reusable string-scanning entry point. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:8-10`; quoted boundary: `Phase 5 owns GitHub calls and rechecks the final payload at the write boundary.`] |

## Project Constraints (from supplied AGENTS.md instructions)

- Keep runtime dependencies empty; use the repository's pinned `uv` environment and Python type/format gates. [VERIFIED: task-supplied AGENTS.md; `.planning/PROJECT.md:53-57`]
- Every safety measurement needs a must-trip and must-pass control, and assertions must name the intended failure while proving planted private text is absent from both streams. [VERIFIED: task-supplied AGENTS.md; `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:27-29`]
- Preserve unrelated working-tree edits; this phase owns only implementation/test files selected by its plans. [VERIFIED: task-supplied AGENTS.md]
- The supplied rule requires `scripts/check-in-container.sh` for final verification, but that path is absent in this checkout; the planner must not claim container verification unless the project supplies it. [VERIFIED: bounded `rg --files` on 2026-12-10]
- Supply-chain setup is not a Phase 4 task because D-47's context explicitly defers it to Phase 04.1. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:62-65`; quoted scope: `Phase 04.1 already tracks repository supply-chain scanning.`]

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib | Python 3.15.3 available; project requires `>=3.15` | `pathlib`, `json`, `re`, `dataclasses`, `hashlib`, `bisect`, `argparse` | Required zero-dependency runtime. [VERIFIED: `pyproject.toml:1-7`; quoted values: `requires-python = ">=3.15"`, `dependencies = []`] |
| `pathlib.Path.resolve` | Python 3.15 | Resolve symlinks and `..`; strict mode raises for missing paths and symlink loops | Use before containment comparison and read. [CITED: https://docs.python.org/3.15/library/pathlib.html#pathlib.Path.resolve] |
| `json` | Python 3.15 | Decode JSON plans before scanning escaped strings | Existing code already preserves duplicate object keys with `object_pairs_hook`. [VERIFIED: `src/incedental/config.py:421-430`; quoted call argument: `object_pairs_hook=_ProfileObject`] |
| `re.Pattern.finditer` | Python 3.15 | Yield match positions without copying matched text into findings | Supports inline flags already validated in profile strings. [CITED: https://docs.python.org/3.15/library/re.html#re.Pattern.finditer] |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.2.0 | Unit, CLI, failure injection, negative controls | Every implementation task. [VERIFIED: `uv run pytest --version`, 2026-12-10] |
| Ruff | 0.17.6 | Lint and format | Before each task commit. [VERIFIED: `uv run ruff --version`, 2026-12-10] |
| mypy | 2.4.1 | Strict static typing | After adding typed contracts and public entry points. [VERIFIED: `uv run mypy --version`, 2026-12-10] |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Scoped stdlib parser | PyYAML | Broader YAML support, but violates the locked empty-runtime-dependency contract. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:18-19`; quoted value: `Keep runtime dependencies empty.`] |
| Fixed structured findings | Echoed/redacted source excerpts | More context, but D-46 forbids matched and adjacent source text; use rule/location plus a constant marker. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:27-28`] |
| Decode JSON then scan strings | Regex over raw JSON bytes | Simpler, but misses logically decoded path text and escaped outbound strings required by D-45. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:27-27`; quoted value: `JSON plans as decoded strings`] |

**Installation:** none. Do not change `dependencies = []`. [VERIFIED: `pyproject.toml:6-7`; quoted values: `requires-python = ">=3.15"`, `dependencies = []`]

## Package Legitimacy Audit

Not applicable: Phase 4 installs no external package. Existing dev tools remain lockfile-managed; no package recommendation is introduced.

## Architecture Patterns

### System Architecture Diagram

```text
CLI + validated Profile
        |
        +-- render-template
        |      -> resolve checkout strictly
        |      -> resolve configured template strictly
        |      -> containment decision
        |           | escape/read error -> stderr + exit 1, no success JSON
        |           | absent/missing/.md/unsupported -> complete fallback
        |           ` valid .yml/.yaml -> capped read -> subset parse -> scaffold
        |      -> versioned JSON stdout + exit 0
        |
        `-- pii-check FILE
               -> capped read -> UTF-8 decision
               -> .json? strict decode and walk all strings : one text subject
               -> reusable scan_strings(subjects, compiled rules)
                    | hit(s) -> fixed-redaction findings + exit 2
                    | clean  -> passed JSON + exit 0
                    ` failure -> stderr + nonzero, no passing verdict
```

### Recommended Project Structure

```text
src/incedental/
├── template.py          # typed form subset, parser, fallback, scaffold output
├── pii.py               # typed rules/findings, JSON string walker, reusable scanner
├── cli.py               # file/path adapters and exit routing only
└── models.py            # only contracts genuinely shared beyond one module
tests/
├── test_template.py
├── test_pii.py
└── test_cli.py          # replace the two stub assertions with real command cases
```

### Pattern 1: Strict Resolved Containment Before Read

Resolve `local_checkout` and the configured template with `strict=True`, compare the resolved paths, and read the resolved template rather than the unresolved profile path. A missing configured file selects fallback; an inaccessible checkout, symlink escape, non-file target, or other read failure is an error. This is the runtime completion of the existing lexical-only check. [VERIFIED: `src/incedental/config.py:322-357`; quoted behavior: `decided lexically (D-10)`] [CITED: https://docs.python.org/3.15/library/pathlib.html#pathlib.Path.resolve]

```python
# Source: Python 3.15 pathlib docs + D-42
checkout = profile.local_checkout.resolve(strict=True)
try:
    template_path = profile.issue_template.resolve(strict=True)
except FileNotFoundError:
    return fallback_result()
if not template_path.is_relative_to(checkout):
    raise TemplateReadError
data = read_input(template_path, MAX_TEMPLATE_BYTES)
```

The implementation must branch before dereferencing `profile.issue_template` because its verified type is verbatim `Path | None`. [VERIFIED: `src/incedental/config.py:17-31`; quoted type: `issue_template: Path | None`]

### Pattern 2: Narrow YAML State Machine, Whole-Form Verdict

Use an indentation-aware line state machine with these exact planning rules:

- UTF-8 only; cap template input at 1 MiB; spaces only for indentation; blank lines and comments are accepted outside quoted/block scalars. [ASSUMED]
- Accept one document with top-level `name`, `description`, `title`, `labels`, `assignees`, `type`, `projects`, and `body`; extract `labels` and `body`, and ignore other recognized top-level metadata that does not affect rendering. GitHub documents `labels` as an array or comma-delimited string. [CITED: https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms.md]
- Accept plain, single-quoted, and double-quoted scalar strings; block and flow string lists; booleans only where the schema requires them; and `|`, `|-`, `|+`, `>`, `>-`, `>+` block scalars. [ASSUMED]
- Accept both conventionally indented sequences and GitHub's documented indentationless `body:` sequence form (`body:` followed by `- type:` at the same indentation). [CITED: https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema]
- Accept body types `input`, `textarea`, `dropdown`, `checkboxes`, and `markdown`. Skip `markdown`; an `upload` or any other unsupported rendering element triggers complete fallback. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:18-19`; quoted values: `input`, `textarea`, `dropdown`, `checkboxes`, `markdown`] [CITED: https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema]
- Require a string `attributes.label` for rendered fields, string dropdown choices, checkbox option mappings with string labels, boolean `required`, and a string textarea `render` when present. Preserve an omitted field `id` as JSON `null`; do not invent an upstream id. [CITED: https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema]
- Reject duplicate keys or ids, aliases/anchors/tags, flow maps, complex keys, tabs, multiple YAML documents, wrong scalar types, or malformed indentation; never keep a partially parsed prefix. [ASSUMED]

Render every accepted non-markdown element in source order. Input/textarea/dropdown headings get an empty content area, required fields get the fixed required marker, dropdown choices stay guidance rather than a preselection, checkbox options render unchecked, and `textarea.render` creates an empty fenced block. This directly enforces “leave content, selections, and attestations for the drafter.” [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:21-23`; quoted value: `Leave content, selections, and attestations for the drafter.`]

### Pattern 3: Reusable Subject Scanner

The core scanner accepts an ordered sequence of typed subjects `(opaque_location, text)` and returns findings; it does not read files or write streams. `pii-check` adapts a file into subjects, while Phase 5 will adapt final outbound fields into subjects. This is the only design that lets Phase 5 scan exactly what it sends without reimplementing traversal. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:25-28`]

For `.json`, decode strictly and preserve duplicate object members with an object-pairs hook, then iteratively traverse every key and string value. For other suffixes, scan one UTF-8 text subject. Malformed `.json` must not fall back to raw-text success. [ASSUMED]

Use these detector classes, each with a stable opaque rule id:

- Unix/macOS paths: `/home/<segment>`, `/var/home/<segment>`, `/Users/<segment>`, and `/root/`.
- Windows paths: drive-qualified `Users` paths with either slash style.
- Dash-encoded session paths corresponding to Unix/macOS home roots.
- URL-encoded home paths using case-insensitive `%2F` and Windows `%5C` separators.
- Recognizable credential forms already described by the canonical Pitfall 4 research: GitHub-prefixed tokens, `sk-` tokens, AWS access-key ids, bearer tokens, and PEM private-key headers. Do not build the preset/configuration system deferred as SAFE-04. [VERIFIED: `.planning/research/PITFALLS.md:93-121`; `.planning/REQUIREMENTS.md:55-58`; quoted deferred value: `SAFE-04`]
- Profile regexes compiled exactly as supplied, with no implicit `IGNORECASE`, so a leading inline `(?i)` retains standard-library meaning. [VERIFIED: `src/incedental/config.py:233-262`; quoted behavior: `re.compile(pattern)`] [CITED: https://docs.python.org/3.15/library/re.html]

Reject a configured regex that matches the empty string when constructing the scanner; otherwise `finditer` legitimately produces empty matches and can create unbounded-looking findings from a bounded input. Report only its profile index, never its pattern. [CITED: https://docs.python.org/3.15/library/re.html#re.Pattern.finditer]

### Pattern 4: Privacy-Safe Result Construction

Precompute line starts and use `Match.start()` to calculate one-based positions. Never call `Match.group()` while constructing output. The fixed `redacted_snippet` value is exactly `<REDACTED>`; no prefix, suffix, hash of the match, source line, raw pattern, or file path is emitted. Use `sha256:<full hex digest of raw input bytes>` as `target`, and add a sanitized logical location such as a text subject ordinal or fixed Phase 5 surface id. [VERIFIED: `.planning/research/ARCHITECTURE.md:224-244`; quoted fixed marker: `<REDACTED>`] [CITED: https://docs.python.org/3.15/library/re.html#re.Pattern.finditer]

```python
# Source: Python 3.15 re.Pattern.finditer documentation
line_starts = [0, *(index + 1 for index, char in enumerate(text) if char == "\n")]
for match in pattern.finditer(text):
    line = bisect_right(line_starts, match.start())
    column = match.start() - line_starts[line - 1] + 1
    findings.append(build_finding(rule_id, location, line, column))
```

### Anti-Patterns to Avoid

- **Partial YAML success:** one unsupported rendering construct invalidates the entire extracted form; never emit the fields parsed before it.
- **Lexical-only runtime containment:** Phase 1 intentionally deferred symlink-aware containment to this phase.
- **Forced regex flags:** adding `IGNORECASE` changes operator-authored regex semantics and makes inline-flag tests misleading.
- **Raw JSON scanning:** it misses decoded escape forms and can diverge from the payload Phase 5 uses.
- **Source-bearing diagnostics:** even a “redacted snippet” with adjacent text violates D-46; emit only the fixed marker.
- **Pass on scanner exception:** read, decode, traversal, compilation, or matching failures produce no passing object.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| General YAML | Anchors, merge keys, tags, schema coercion, arbitrary YAML | The locked, whole-form scoped state machine | A complete YAML implementation is out of scope; fallback is the safety valve. |
| JSON parser | Tokenizer or escape decoder | `json.loads(..., object_pairs_hook=...)` | Correctly decodes escaped outbound strings and can preserve duplicates. |
| Canonical paths | String-prefix containment | `Path.resolve(strict=True)` then `is_relative_to` | Resolves symlinks and `..` before comparison. |
| Regex engine | Custom substring/flag parser | `re.compile` and `Pattern.finditer` | Preserves profile regex semantics and inline flags. |
| Redaction heuristics | Partial source excerpts or replacement | A constant `<REDACTED>` output marker | No source-derived text can leak through the finding. |

**Key insight:** the custom work is deliberately limited to schema recognition and orchestration; stdlib parsers and path/regex primitives own the difficult language semantics.

## Common Pitfalls

### Pitfall 1: Block Scalar Content Becomes Fake YAML Structure

**What goes wrong:** Markdown bullets or colons inside `description: |` are mistaken for body elements or options.
**Why it happens:** The parser does not consume all lines whose indentation belongs to the scalar.
**How to avoid:** Enter a block-scalar state and treat its content as opaque until indentation returns to the owning level.
**Warning signs:** A banner creates extra sections, or text inside a placeholder becomes dropdown data. [VERIFIED: `.planning/research/PITFALLS.md:62-91`]

### Pitfall 2: Valid but Unsupported Fields Leak Through Partial Rendering

**What goes wrong:** An `upload` element disappears while the rest of the form renders, so the draft no longer conforms upstream.
**Why it happens:** Element parsing and form acceptance are conflated.
**How to avoid:** Parse to a typed intermediate result and choose parsed form versus complete fallback only after every element validates.
**Warning signs:** Output has fewer rendered fields than the source form without `fallback_used: true`. [CITED: https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema]

### Pitfall 3: Symlink Escape After Lexical Profile Validation

**What goes wrong:** A relative configured path resolves outside the checkout and is read.
**Why it happens:** The current loader only normalizes and checks the relative string.
**How to avoid:** Resolve both paths strictly and recheck containment before reading.
**Warning signs:** A symlinked template outside the checkout renders successfully. [VERIFIED: `src/incedental/config.py:322-357`; `.planning/STATE.md:100-102`]

### Pitfall 4: Encoded or Escaped Outbound Strings Are Not Scanned

**What goes wrong:** JSON escapes, URL-encoded separators, dash-encoded homes, Windows roots, or titles bypass a slash-only body scan.
**Why it happens:** The scanner is coupled to one raw file representation or one payload field.
**How to avoid:** Decode JSON, walk every logical string, and call the same subject scanner for all Phase 5 surfaces.
**Warning signs:** A planted value trips in a body but passes in a title, comment, fork field, or escaped JSON form. [VERIFIED: `.planning/research/PITFALLS.md:93-126`]

### Pitfall 5: The Guard Leaks What It Finds

**What goes wrong:** stderr, a traceback, the rule description, or a snippet contains the planted path/token.
**Why it happens:** Generic exception strings or match groups are reused in diagnostics.
**How to avoid:** Map every expected failure to fixed text and assert the planted value is absent from stdout and stderr.
**Warning signs:** Tests check only exit status, or a failure includes `re.error.msg`. [VERIFIED: `src/incedental/config.py:233-262`; `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:27-29`]

## Code Examples

### Duplicate-Preserving JSON Decode

```python
# Source: existing repository pattern, src/incedental/config.py:421-430
document = json.loads(
    text,
    object_pairs_hook=_Pairs,
    parse_constant=_reject_constant,
)
```

`_Pairs` should preserve ordered pairs rather than overwrite duplicate keys; the iterative walker scans both keys and values, so no decoded string silently disappears. [ASSUMED]

### CLI Failure Routing

Reuse the existing split: unreadable file is runtime exit 1; readable but invalid UTF-8/JSON is validation exit 2; a clean scan is exit 0; findings are exit 2. These exact values are already defined as `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`. [VERIFIED: `src/incedental/models.py:8-18`; quoted values: `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`]

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Assume four Issue Form element types | GitHub's live schema conditionally documents `upload` in addition to the locked subset | Verified 2026-12-10 | Treat it as unsupported and fall back; do not silently drop it. [CITED: https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema] |
| Only legacy top-level metadata | GitHub documents optional `type` and `projects` as well as labels/assignees/title | Verified 2026-12-10 | Recognize harmless metadata without expanding the rendered-field subset. [CITED: https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms.md] |
| Lexical path containment | Strict symlink-resolving containment at read time | Locked for Phase 4 | Closes the Phase 1 T-1-16 handoff. [VERIFIED: `.planning/STATE.md:100-102`] |
| Raw file regex scan | Decode JSON and scan logical strings | Locked for Phase 4 | Escaped outbound values receive the same rules as plain text. [VERIFIED: `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:25-29`] |

**Deprecated/outdated:**

- The architecture example's source-bearing `redacted_snippet` is superseded by D-46's fixed marker and no-adjacent-text rule. [VERIFIED: `.planning/research/ARCHITECTURE.md:224-244`; `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:27-28`]
- The old Pitfall suggestion to compile profile patterns case-insensitively is not the locked contract; compile them as supplied so inline flags work. [VERIFIED: `src/incedental/config.py:233-262`; `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md:27-27`]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Use a 1 MiB template cap and 16 MiB PII-input cap, reusing the repository's bounded-read pattern. | Architecture Pattern 2/3 | Too low rejects legitimate inputs; too high increases resource cost. Planner may tune within discretion. |
| A2 | The proposed scalar/block subset (`|+`, `>+` included) is sufficient for target forms; constructs outside it fall back. | Architecture Pattern 2 | A target form may fall back more often than expected, but cannot partially render. |
| A3 | Treat profile regexes as trusted operator configuration and do not promise a cross-platform match-time timeout; retain bounded inputs and fail closed on raised errors. | Architecture Pattern 3 | A pathological valid regex can consume excessive CPU; stdlib portability and zero dependencies constrain mitigation. |
| A4 | Use a duplicate-preserving JSON pairs type and scan JSON keys as well as string values. | Code Examples | May produce conservative hits in non-outbound key text, but cannot miss a duplicate member. |

## Open Questions

None blocks planning. The planner should lock the proposed caps and exact stable rule/fallback codes in the first plan rather than leave them implicit.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| Python | Runtime | ✓ | 3.15.3 | — |
| uv | Pinned environment | ✓ | 0.13.10 | — |
| pytest | Tests | ✓ | 9.2.0 | — |
| Ruff | Lint/format | ✓ | 0.17.6 | — |
| mypy | Strict typing | ✓ | 2.4.1 | — |
| `scripts/check-in-container.sh` | Supplied final-verification rule | ✗ | — | No repository fallback; do not claim container parity |

**Missing dependencies with no fallback:**

- `scripts/check-in-container.sh` is absent; local `uv` verification is available, but it does not establish pinned-container parity. [VERIFIED: bounded `rg --files`, 2026-12-10]

**Missing dependencies with fallback:** none.

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 |
| Config file | `pyproject.toml` |
| Quick run command | `uv run pytest tests/test_template.py tests/test_pii.py tests/test_cli.py -q` |
| Full suite command | `uv run pytest -q` |

The current full suite baseline is 481 passing tests in 35.58 seconds on 2026-12-10; this measurement proves only that checkout and run. The adjacent CLI file baseline is 61 passing tests in 7.21 seconds. [VERIFIED: current-turn bounded `uv run pytest` executions]

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SAFE-01 | Valid supported form preserves order/metadata/options/fences; each unsupported/missing/path case chooses the specified fallback or error | unit + CLI | `uv run pytest tests/test_template.py tests/test_cli.py -q` | ❌ Wave 0 (`test_template.py`) |
| SAFE-02 | Every detector and decoded outbound surface trips; clean/redacted equivalents pass; scanner/read/decode failures never pass or leak text | unit + CLI | `uv run pytest tests/test_pii.py tests/test_cli.py -q` | ❌ Wave 0 (`test_pii.py`) |
| SAFE-03 | Parser fence controls and atomic write/failure controls remain green alongside new PII pairs | regression | `uv run pytest tests/test_parser_entries.py tests/test_atomic_write.py tests/test_write_guards.py tests/test_pii.py -q` | Partial; only `test_pii.py` missing |

### Required Negative-Control Pairs

| Must trip | Must pass | Required assertion |
|-----------|-----------|--------------------|
| Template block scalar containing fake `- type:` text | Same valid form with the fake text kept inside the scalar | Scalar content never becomes a field |
| Template symlink outside checkout | Real template strictly inside resolved checkout | Escape is runtime error; contained form renders |
| Unsupported `upload` or alias | Supported form with the same surrounding fields | Whole fallback versus full parsed output, never partial output |
| Each Unix/macOS/Windows/dash/URL path form | Same value with username replaced by `<REDACTED>` or `~` | Correct rule id; planted segment absent from both streams |
| Each credential class | Length-matched benign token | Correct rule id; token absent from both streams |
| JSON-escaped path in every outbound surface | Clean decoded strings in the same surface shape | Decoder exposes the hit; clean plan passes |
| Injected matcher/traversal failure | Same subject through normal scanner | Failure is nonzero with no `passed: true`; normal scan succeeds |
| Existing unclosed fence / stale file / hard link | Existing closed fence / unmodified file / single link | Intended diagnostic or conflict plus opposite success |

### Sampling Rate

- **Per task commit:** targeted command from the requirement map plus `uv run ruff check` and `uv run mypy --strict src`.
- **Per wave merge:** `uv run pytest -q` plus `uv run ruff format --check`.
- **Phase gate:** full local suite and all static gates green; container parity remains unverified until the missing script exists.

### Wave 0 Gaps

- [ ] `tests/test_template.py` — supported form, block scalars, fallback, resolved containment.
- [ ] `tests/test_pii.py` — subject scanner, decoded JSON traversal, detector pairs, privacy assertions, failure injection.
- [ ] Update `tests/test_cli.py` — remove only the two stub cases and add real argument/exit/stdout/stderr cases.
- [ ] No framework installation is needed.

## Security Domain

Security enforcement is verbatim `"security_enforcement": true` at ASVS level `1`. [VERIFIED: `.planning/config.json:23-54`; quoted values: `"security_enforcement": true`, `"security_asvs_level": 1`]

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No identity or authentication boundary in this local phase. |
| V3 Session Management | no | No sessions or tokens are issued or stored. |
| V4 Access Control | no | No authorization decision or remote resource mutation occurs. |
| V5 Input Validation | yes | Capped UTF-8 reads, strict JSON decode, narrow whole-form YAML acceptance, typed traversal, fixed diagnostics. |
| V6 Cryptography | no | SHA-256 is used only as an opaque input identifier, not as a security or secrecy control. |

### Known Threat Patterns for the Phase

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Symlinked template escapes checkout | Information Disclosure | Strict resolution of checkout and target, then resolved containment before read. |
| YAML structure confusion or duplicate keys | Tampering | Narrow typed parser, duplicate rejection, whole-form fallback. |
| Encoded private path or credential reaches outbound text | Information Disclosure | Layered detectors over decoded logical strings and all Phase 5 surface adapters. |
| Scanner exception yields a clean verdict | Elevation of Privilege | Nonzero failure path with no passing JSON. |
| Finding/exception echoes private text | Information Disclosure | Stable rule/location plus constant `<REDACTED>`; privacy assertions on both streams. |
| Excessive input or empty-matching pattern amplifies work/output | Denial of Service | Bounded read, reject empty-matching profile regex, optional finding ceiling that fails closed. |

## Sources

### Primary (HIGH confidence)

- `.planning/phases/04-issue-template-renderer-fail-closed-pii-guard/04-CONTEXT.md` — D-42 through D-47 and scope boundary.
- `.planning/REQUIREMENTS.md` — SAFE-01 through SAFE-03 and SAFE-04 deferment.
- `src/incedental/config.py`, `src/incedental/cli.py`, `src/incedental/models.py`, `src/incedental/parser.py` — current source-of-truth types, path checks, CLI stubs, exit codes, and bounded reader.
- `pyproject.toml` and current `uv` probes — runtime/toolchain/test configuration.

### Secondary (MEDIUM confidence)

- https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema — current form element schema.
- https://github.com/github/docs/blob/main/content/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms.md — current top-level issue-form keys and labels representation.
- https://docs.python.org/3.15/library/pathlib.html#pathlib.Path.resolve — strict resolution semantics.
- https://docs.python.org/3.15/library/re.html#re.Pattern.finditer — match iteration and positions.

### Tertiary (LOW confidence)

- None; design assumptions are isolated in the Assumptions Log.

## Metadata

**Confidence breakdown:**

- Standard stack: HIGH — exact repository metadata and current environment probes.
- Architecture: HIGH for locked boundaries and integration seams; MEDIUM for planner-discretion caps and subset details.
- Pitfalls: HIGH for repository-recorded failures; MEDIUM for evolving GitHub schema additions.

**Research date:** 2026-12-10
**Valid until:** 2027-01-09 for GitHub schema details; repository claims remain valid only for the inspected checkout.
