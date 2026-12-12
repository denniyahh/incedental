# Phase 1: Project Scaffold, Shared Models & Profile Config - Context

**Gathered:** 2026-12-04
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver the zero-runtime-dependency Python `>=3.15` package `incedental` managed with `uv`, the shared typed domain models module, and a strict, fail-fast JSON profile loader (`config.py`) wired into an `argparse` CLI (`incedental --config <path> <subcommand>` and `python -m incedental`). Covers CONF-01, CONF-02, CONF-03. No parsing, clustering, templating, PII scanning or `gh` behaviour is built here — only the stubs that reserve those subcommands.

</domain>

<decisions>
## Implementation Decisions

### Already locked before this discussion (carried forward, not re-asked)
- **D-01:** Python stdlib only, `dependencies = []`; `uv` with `uv_build` backend; `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` must pass (PROJECT.md, STATE.md, `.planning/research/STACK.md`).
- **D-02:** JSON profiles (not YAML); `~` expanded in profile paths (CONF-02).
- **D-03:** `pii_patterns` entries are regular expressions; an entry that fails `re.compile` is a profile error (CONF-02).
- **D-04:** Domain models are `@dataclass(frozen=True, slots=True)` with `StrEnum` for closed vocabularies; flat `src/incedental/` layout with a `models.py` (`.planning/research/ARCHITECTURE.md`).
- **D-05:** Exit codes: `0` ok, `1` runtime/CLI error, `2` validation/PII-gate failure; stdout reserved for `schema_version`-tagged JSON, diagnostics to stderr (`.planning/research/ARCHITECTURE.md`). — **Reversibility:** one-way — the agent skill (Phase 6) branches on these codes; changing them breaks that contract.

### Profile strictness
- **D-06:** Unknown top-level profile keys are rejected (error naming the key), not warned or ignored — catches typos such as `fork_lables` or a misspelt safety key.
- **D-07:** `fields` must map at least `status`, `component`, `artifact`, `summary`; `version`, `evidence`, `recurrence` are optional.
- **D-08:** Unknown role names inside `fields` are rejected. Format checks at load: `upstream_repo` / `fork_repo` match `owner/name`; `min_version_for_active` parses as numeric `X.Y.Z`; `fork_labels` is a map of string → list of strings; all values have the expected JSON types.

### Path checks
- **D-09:** The loader only expands `~` and normalises paths; it does **not** check that `log_path` or `local_checkout` exist. Each subcommand checks the paths it actually reads and fails fast there (so `pii-check <file>` is not blocked by a missing log).
- **D-10:** `issue_template` must be a relative path; at load time it is resolved against `local_checkout` and rejected if absolute or if it escapes `local_checkout` (language-level containment check, no filesystem access). Its existence is checked later by `render-template`.

### Phase-1 CLI surface
- **D-11:** Register all seven SPEC subcommands now (`parse`, `cluster`, `render-template`, `pii-check`, `check-fork-mirrors`, `apply-status`, `execute`) as stubs. Each stub loads and validates `--config` first, then writes "not implemented yet" to stderr and exits `1`. Later phases replace the stubs. — **Reversibility:** costly — the CLI shape is fixed here and every later phase plugs into it.
- **D-12:** `--config <path>` is required on every invocation; no default location and no environment-variable fallback.

### Error reporting
- **D-13:** Schema validation collects **all** errors in one run and reports each on its own line with its JSON key path. Malformed JSON necessarily stops at the first syntax error (report line/column).
- **D-14:** An invalid profile (malformed JSON or schema errors) exits `2` with plain-text stderr lines of the form `incedental: profile <path>: <key path>: <problem>`. An unreadable profile file (missing, permission denied) exits `1`.

### Decided after research (operator, via devflow_ask)
- **D-15:** `log_path` and `local_checkout` must be absolute after `~` expansion; a path that is still relative is a profile error (exit 2). A profile therefore means the same files from any working directory.

### Claude's Discretion
- Which shared models `models.py` defines in Phase 1 (only `Profile`/config types now vs. placeholders for later phases) — keep to what Phase 1 needs per the simplicity rule; later phases add their own types.
- Internal structure of the validator, test layout, and `pyproject.toml` details within the locked toolchain.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product spec
- `docs/SPEC.md` §3 — profile schema example and field notes (`fork_repo` optional, `issue_template` relative to `local_checkout`, `fields` role mapping, `min_version_for_active`).
- `docs/SPEC.md` §4 — CLI shape and the seven subcommands the stubs must reserve.
- `docs/SPEC.md` §7 — planned repo layout and build order.

### Project planning
- `.planning/REQUIREMENTS.md` — CONF-01, CONF-02, CONF-03 (acceptance text for this phase).
- `.planning/ROADMAP.md` — Phase 1 goal and success criteria.
- `.planning/PROJECT.md` — constraints (zero deps, Python `>=3.15`, `uv`, `mypy --strict`, negative-control tests).

### Research
- `.planning/research/STACK.md` — toolchain versions, ruff rule set and per-file ignores, pytest config, `argparse` parent-parser pattern.
- `.planning/research/ARCHITECTURE.md` — module responsibilities, `models.py` rationale, exit-code and stdout/stderr contract.
- `.planning/research/PITFALLS.md` — known failure modes to guard against.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — greenfield repo (only `docs/`, `.planning/`, `README.md`, `GEMINI.md`, `.gitignore` are tracked).

### Established Patterns
- None in code yet; patterns are set by the research docs above and decisions D-01–D-14.

### Integration Points
- `src/incedental/cli.py` subcommand stubs are the plug-in points for Phases 2–5.
- `src/incedental/config.py` `Profile` is consumed by every later module.

</code_context>

<specifics>
## Specific Ideas

- Stderr error format: `incedental: profile <path>: <key path>: <problem>`, one line per error.
- Negative controls expected in tests: a valid profile must load (must-pass) alongside each must-trip case (unknown key, unknown role, missing required role, bad regex, bad `owner/name`, bad semver, escaping `issue_template`), asserting on the error text, not only the exit code.

</specifics>

<deferred>
## Deferred Ideas

- `incedental validate` / `incedental init` — already tracked as v2 PROF-01; not added in Phase 1.
- Supply-chain scanning (pip-audit/osv on `uv.lock`, gitleaks pre-commit, CI push/PR/weekly, Dependabot, bite-proofs) — operator chose a separate follow-up tracked as a GitHub issue; Phase 1 only commits `uv.lock`.

</deferred>

---

*Phase: 01-project-scaffold-shared-models-profile-config*
*Context gathered: 2026-12-04*
