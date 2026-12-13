# Phase 4 — Issue Template Renderer & Fail-Closed PII Guard

**Gathered** 2026-12-09
**Status** Ready for planning
**Mode** `--auto`

<domain>
## Phase Boundary

Deliver the local `render-template` and `pii-check <file>` commands for SAFE-01 through SAFE-03. Rendering scaffolds drafts from the profile's upstream Issue Form. Scanning checks drafts and plans before presentation. Phase 5 owns GitHub calls and rechecks the final payload at the write boundary.
</domain>

<decisions>
## Implementation Decisions

### Template selection and fallback

- **D-42:** Use the configured `issue_template` only. Preserve Phase 1's lexical containment check and verify strict resolved containment against `local_checkout` before reading. An omitted or genuinely missing form, legacy Markdown template, or unsupported Issue Form syntax selects the complete standard scaffold from architecture Pattern 3. Report a configured form's fallback reason without quoting source text. An escaping path, inaccessible checkout, or other read failure is an error.
- **D-43:** Parse the supported Issue Form subset as a whole. A single unsupported field or construct that affects rendering selects the standard scaffold. A `markdown` banner is a supported element that is skipped. Keep runtime dependencies empty.

### Draft scaffold

- **D-44:** Use the versioned JSON in architecture §3. Preserve source field order, headings, required markers, dropdown/checkbox options, and textarea fences for `render:`. Leave content, selections, and attestations for the drafter. Use a checkout-relative template source and keep diagnostics on stderr.

### Scan coverage and diagnostics

- **D-45:** Scan plain UTF-8 drafts as text and JSON plans as decoded strings, including escaped text in titles, upstream bodies, comments, and fork titles and bodies. Use one reusable scan entry point for rendered strings so Phase 5 can check exactly what it will send. Built-ins cover private paths in Unix/macOS/Windows, dash-encoded and URL-encoded forms, plus recognized credentials. Apply the loaded profile regexes with stdlib regex semantics and support inline flags.
- **D-46:** Keep the JSON result and exit code contract in architecture §4 and Phase 1 D-05. A hit exits 2. Invalid input or scanner failure must return nonzero and withhold a passing verdict. Report findings by rule and location with a fixed redaction marker. Keep matched text, adjacent source text, raw profile patterns, and private absolute paths out of scan results and scanner diagnostics. Use an opaque input identifier for the result's `target`.
- **D-47:** Pair synthetic must-trip cases with clean must-pass cases. Exercise encodings, each outbound surface, and a scanner failure. Assert the intended rule or diagnostic and the absence of planted text in both output streams. Run the existing parser and atomic-write controls covered by SAFE-03.

### Planner discretion

Choose the strict subset grammar, resource limits, and typed interfaces during research and planning. Keep measurements scoped to tested detector classes and input forms.
</decisions>

<canonical_refs>
## Canonical References

- `.planning/ROADMAP.md` and `.planning/REQUIREMENTS.md` define Phase 4 and SAFE-01 through SAFE-03.
- `.planning/PROJECT.md` and `docs/SPEC.md` §§3–6 define configuration, CLI scope, and approval boundaries.
- `.planning/research/ARCHITECTURE.md` §§3–4 and Patterns 2–3 define JSON shapes, fallback sections, and executor integration.
- `.planning/research/PITFALLS.md` Pitfalls 3–4 describe YAML block-scalar and PII detection cases.
- `.planning/phases/01-project-scaffold-shared-models-profile-config/01-CONTEXT.md` records the CLI and profile contracts. Phase 1's `.planning/STATE.md` decision for T-1-16 records the resolved-path check.
- `.planning/phases/03-deterministic-intra-log-deduplication-clustering/03-CONTEXT.md` D-39 identifies cluster text as local input to drafting and screening.
</canonical_refs>

<code_context>
## Existing Code Insights

- `src/incedental/config.py` provides `Profile.local_checkout`, `issue_template`, and validated `pii_patterns`.
- `src/incedental/cli.py` registers both subcommands and loads the profile ahead of dispatch. `src/incedental/models.py` defines `ExitCode`.
- `src/incedental/parser.py` provides bounded `read_input`. Evaluate reusing it where its error handling fits the privacy contract.
- `tests/test_cli.py` currently exercises the command stubs and profile validation. Replace assertions for these two stubs with checks through their real entry points.
</code_context>

<specifics>
## Specific Ideas

Use a sanitized representative Issue Form with a multiline banner, required field, rendered textarea, dropdown, and checkboxes. Pair a synthetic leaked value with its redacted equivalent and exercise JSON escapes and percent-encoded paths.
</specifics>

<deferred>
## Deferred Ideas

Phase 5 integrates the scanner at GitHub execution. Phase 04.1 already tracks repository supply-chain scanning.
</deferred>
