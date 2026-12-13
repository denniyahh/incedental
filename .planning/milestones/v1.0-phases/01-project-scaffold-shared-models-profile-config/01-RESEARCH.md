# Phase 1: Project Scaffold, Shared Models & Profile Config - Research

**Researched:** 2026-12-04
**Domain:** Python 3.15 stdlib CLI packaging (`uv` / `uv_build`), strict JSON config validation, `argparse` exit-code control
**Confidence:** HIGH for toolchain and stdlib behaviour (exercised in a throwaway probe project on this host); MEDIUM for GitHub name rules

## Summary

A throwaway probe package (same name, same toolchain, deleted afterwards) was built on this host with `uv 0.13.10` + Python 3.15.2. It confirmed the planned toolchain end to end: `uv_build` packaging with a `src/incedental/` layout, the `incedental` console script and `python -m incedental`, `ruff 0.17.6` accepting `target-version = "py315"`, `mypy 2.4.1` accepting `python_version = "3.15"` under `--strict`, and `pytest 9.2.0` with `--strict-config`. A negative control was run for each tool: ruff refuses an unknown target (`py399`), and mypy strict rejects an unannotated function. `uv sync` installs the `dev` dependency group without any flag.

Three findings change what the plan must contain. (1) **`argparse` exits `2` on every usage error by default.** Under D-05 that code means validation failure, so a missing `--config` would look like a bad profile. Subclassing `ArgumentParser` and overriding `error()` to exit `1` fixes this, and subparsers inherit the subclass (verified). (2) **Python 3.15 `argparse` colours its usage output when `FORCE_COLOR` is set, even off a TTY** (verified). Pass `color=False`, otherwise stderr assertions and agent parsing break depending on the environment. (3) **`pathlib` does not collapse `..`**, so `Path("/home/u/repo/../x").is_relative_to("/home/u/repo")` returns `True` (verified). The D-10 containment check must call `os.path.normpath` first.

`uv init` on this host defaulted to `requires-python = ">=3.14"` and wrote `.python-version` = `3.14`. The scaffold must therefore set both to 3.15 explicitly instead of trusting the generator.

**Primary recommendation:** Hand-write `pyproject.toml` (template below), commit `.python-version` (`3.15`) and `uv.lock`, and build `cli.py` on an `ArgumentParser` subclass with `color=False` and an `error()` that exits `1`. In `config.py`, write a collect-all-errors validator that returns a frozen `Profile`. Test mostly in-process through `main(argv) -> int` with `capsys`, plus a few `subprocess` tests that prove `python -m incedental` and the real exit codes.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
#### Already locked before this discussion (carried forward, not re-asked)
- **D-01:** Python stdlib only, `dependencies = []`; `uv` with `uv_build` backend; `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` must pass (PROJECT.md, STATE.md, `.planning/research/STACK.md`).
- **D-02:** JSON profiles (not YAML); `~` expanded in profile paths (CONF-02).
- **D-03:** `pii_patterns` entries are regular expressions; an entry that fails `re.compile` is a profile error (CONF-02).
- **D-04:** Domain models are `@dataclass(frozen=True, slots=True)` with `StrEnum` for closed vocabularies; flat `src/incedental/` layout with a `models.py` (`.planning/research/ARCHITECTURE.md`).
- **D-05:** Exit codes: `0` ok, `1` runtime/CLI error, `2` validation/PII-gate failure; stdout reserved for `schema_version`-tagged JSON, diagnostics to stderr (`.planning/research/ARCHITECTURE.md`). — **Reversibility:** one-way — the agent skill (Phase 6) branches on these codes; changing them breaks that contract.

#### Profile strictness
- **D-06:** Unknown top-level profile keys are rejected (error naming the key), not warned or ignored — catches typos such as `fork_lables` or a misspelt safety key.
- **D-07:** `fields` must map at least `status`, `component`, `artifact`, `summary`; `version`, `evidence`, `recurrence` are optional.
- **D-08:** Unknown role names inside `fields` are rejected. Format checks at load: `upstream_repo` / `fork_repo` match `owner/name`; `min_version_for_active` parses as numeric `X.Y.Z`; `fork_labels` is a map of string → list of strings; all values have the expected JSON types.

#### Path checks
- **D-09:** The loader only expands `~` and normalises paths; it does **not** check that `log_path` or `local_checkout` exist. Each subcommand checks the paths it actually reads and fails fast there (so `pii-check <file>` is not blocked by a missing log).
- **D-10:** `issue_template` must be a relative path; at load time it is resolved against `local_checkout` and rejected if absolute or if it escapes `local_checkout` (language-level containment check, no filesystem access). Its existence is checked later by `render-template`.

#### Phase-1 CLI surface
- **D-11:** Register all seven SPEC subcommands now (`parse`, `cluster`, `render-template`, `pii-check`, `check-fork-mirrors`, `apply-status`, `execute`) as stubs. Each stub loads and validates `--config` first, then writes "not implemented yet" to stderr and exits `1`. Later phases replace the stubs. — **Reversibility:** costly — the CLI shape is fixed here and every later phase plugs into it.
- **D-12:** `--config <path>` is required on every invocation; no default location and no environment-variable fallback.

#### Error reporting
- **D-13:** Schema validation collects **all** errors in one run and reports each on its own line with its JSON key path. Malformed JSON necessarily stops at the first syntax error (report line/column).
- **D-14:** An invalid profile (malformed JSON or schema errors) exits `2` with plain-text stderr lines of the form `incedental: profile <path>: <key path>: <problem>`. An unreadable profile file (missing, permission denied) exits `1`.

### Claude's Discretion
- Which shared models `models.py` defines in Phase 1 (only `Profile`/config types now vs. placeholders for later phases) — keep to what Phase 1 needs per the simplicity rule; later phases add their own types.
- Internal structure of the validator, test layout, and `pyproject.toml` details within the locked toolchain.

### Deferred Ideas (OUT OF SCOPE)
- `incedental validate` / `incedental init` — already tracked as v2 PROF-01; not added in Phase 1.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CONF-01 | User can load and validate a JSON project profile via `--config <path>` with `name`, `log_path`, `upstream_repo`, `local_checkout`, `base_ref`, `fields`, and optional `fork_repo`, `issue_template`, `fork_labels`, `pii_patterns`, and `min_version_for_active` | Profile schema table (Pattern 2), the `argparse` pattern (Pattern 1), owner/name and semver regexes, containment check |
| CONF-02 | CLI expands `~` in profile paths and fails fast with a clear stderr error on missing required fields, malformed JSON, or invalid `pii_patterns` regexes | `JSONDecodeError.lineno/colno/msg` (verified), `re.error` handling (verified), collect-all validator, exit-code mapping, Pitfalls 1–6 |
| CONF-03 | Project targets Python `>=3.15` with zero runtime dependencies (`dependencies = []`), managed via `uv`, passing `ruff check`, `ruff format --check`, `mypy --strict`, and `pytest` | `pyproject.toml` template run green in the probe; `.python-version` pitfall; tests need annotations under strict mypy; `S603` ignore for tests |
</phase_requirements>

## Project Constraints (from CLAUDE.md / GEMINI.md)

No `./CLAUDE.md` exists. `.planning/config.json` points `claude_md_path` at `./.agents/GEMINI.md`, which does not exist. The root `GEMINI.md` mirrors PROJECT.md and STACK.md and adds the GSD workflow rule. The operator's global rules that bind this phase are:

- Type hints on all public functions; `ruff check --fix && ruff format` before commit; `mypy --strict` for new modules.
- Named constants instead of magic numbers (exit codes, regexes). Functions of about 40 lines with one job each. No `TODO` without an issue reference.
- **Tests:** no process-global env mutation (so no `monkeypatch.setenv("HOME", …)`; set `env=` on a spawned subprocess instead, or compare against `Path.home()`). One scenario per test. No regex alternation where both halves are required. Every check needs a negative control, and assertions target the intended failure text, not only the exit code.
- Never fail closed silently: every abort prints what was expected and what blocked it, to stderr.
- Supply chain: commit lockfiles (`uv.lock`) and pin tool versions.
- Conventional Commits; the orchestrator commits, not this agent.
- Host: Fedora Kinoite (no `dnf`); `/tmp` is RAM-backed.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Argument parsing, exit codes, stderr formatting | CLI (`cli.py`) | — | ARCHITECTURE.md: domain modules never call `sys.exit()`/`print()` |
| Profile read, JSON decode, schema validation, `~` expansion, containment | Config (`config.py`) | — | Raises a typed `ProfileError` carrying all error lines; `cli.py` maps it to exit `2` |
| Shared vocabularies (field roles, exit codes) | Models (`models.py`) | — | Closed vocabularies consumed by later phases (D-04) |
| Packaging / entry points | Build (`pyproject.toml`, `__main__.py`) | — | `uv_build` + `[project.scripts]` |
| Filesystem existence of `log_path` / `local_checkout` / template | Later subcommands (Phases 2–5) | — | D-09/D-10: not checked at load |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.15.2 (`requires-python = ">=3.15"`) | Runtime, stdlib only | Locked D-01 [VERIFIED: `uv run python --version` in probe → `Python 3.15.2`] |
| `uv_build` | `>=0.13.10,<0.14.0` | PEP 517 backend | Exact constraint `uv init --package --build-backend uv` generated on this host [VERIFIED: probe `pyproject.toml` output] |
| `argparse`, `json`, `re`, `pathlib`, `os`, `dataclasses`, `enum` | stdlib | CLI, decode, validation | Locked D-01/D-04 |

### Supporting (dev group only)
| Library | Version resolved | Purpose | When to Use |
|---------|---------|---------|-------------|
| `ruff` | 0.17.6 | lint + format | `uv run ruff check .`, `uv run ruff format --check .` [VERIFIED: probe `uv sync` output] |
| `mypy` | 2.4.1 | `--strict` type check | `uv run mypy --strict src tests` [VERIFIED: probe] |
| `pytest` | 9.2.0 | tests | `uv run pytest` [VERIFIED: probe] |

STACK.md's floors (`ruff>=0.17.4`, `mypy>=2.4.1`, `pytest>=9.2.0`) resolve to the versions above. Keep those floors. `uv.lock` is the real pin.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Hand-written collect-all validator | `jsonschema` / `pydantic` | Forbidden: runtime dependency (D-01) |
| `ArgumentParser.error()` override | `exit_on_error=False` + catching `ArgumentError` | The override covers every error path (missing required option, unknown subcommand, subparser errors) in one place. This was verified for the override only; `exit_on_error=False` was not probed [ASSUMED that it does not cover all paths] |

**Installation:**
```bash
uv sync            # installs project + `dev` group (default group; verified in probe)
```

## Package Legitimacy Audit

`gsd-tools query package-legitimacy check --ecosystem pypi ruff mypy pytest uv-build` was run this session.

| Package | Registry | Latest publish | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| ruff | PyPI | 2026-11-19 | unknown to checker | docs.astral.sh/ruff | SUS (`too-new`, `unknown-downloads`) | Flagged by tool policy; planner adds checkpoint |
| mypy | PyPI | 2026-10-28 | unknown to checker | mypy-lang.org | SUS (`unknown-downloads`) | Flagged by tool policy; planner adds checkpoint |
| pytest | PyPI | 2026-10-27 | unknown to checker | github.com/pytest-dev/pytest | SUS (`unknown-downloads`) | Flagged by tool policy; planner adds checkpoint |
| uv-build | PyPI | 2026-12-04 | unknown to checker | pypi.org/project/uv | SUS (`too-new`, `unknown-downloads`) | Flagged by tool policy; planner adds checkpoint |

**Packages removed due to [SLOP] verdict:** none.
**Packages flagged as suspicious [SUS]:** all four. The reasons are gaps in the checker's signals: it has no PyPI download data, and `too-new` refers to the date of the latest release. Nothing was found against the packages' identity. All four names are locked in D-01 and STACK.md, and `uv` resolved exactly these names from PyPI in the probe. The `checkpoint:human-verify` can be met by reviewing the `uv.lock` package names, sources, and hashes after the first `uv lock`. No postinstall concept applies to PyPI wheels.

## Architecture Patterns

### System Architecture Diagram

```
argv ──▶ cli.main(argv) ──▶ _Parser.parse_args ──(usage error)──▶ stderr usage + msg, exit 1
                                   │ ok
                                   ▼
                      config.load_profile(path)
                        │ read_text(utf-8) ──(OSError)──────────────────▶ stderr, exit 1
                        │ json.loads ──(JSONDecodeError / UnicodeDecodeError)─▶ 1 line w/ line:col, exit 2
                        │ validate(dict) → errors[] ──(non-empty)───────▶ N lines, exit 2
                        ▼
                     Profile (frozen) ──▶ stub handler: "not implemented yet" on stderr, exit 1
```

### Recommended Project Structure
```
pyproject.toml
.python-version          # "3.15" — uv init default on this host was 3.14
uv.lock                  # committed
src/incedental/
├── __init__.py
├── __main__.py          # sys.exit(main())
├── py.typed             # ships in wheel (verified)
├── models.py            # FieldRole (StrEnum), ExitCode (IntEnum) — Phase 1 needs only these
├── config.py            # Profile dataclass, ProfileError, load_profile(), validators
└── cli.py               # _Parser, build_parser(), main(argv) -> int
tests/
├── conftest.py          # valid_profile_dict fixture + write_profile helper
├── test_config.py       # load/validate unit tests (must-pass + must-trip)
├── test_cli.py          # in-process main(argv) + few subprocess tests
└── test_packaging.py    # pyproject: dependencies == [], requires-python (tomllib)
```
On `models.py` (discretion): `Profile` stays in `config.py`, as SPEC §7 ("`config.py # Profile dataclass & loader`") and CONTEXT `code_context` say. `models.py` gets only the two closed vocabularies Phase 1 actually uses, so no types are written speculatively.

### Pattern 1: argparse with controlled exit codes
**What:** Subclass `ArgumentParser`, override `error()` → exit 1, `color=False`; `--config` on the top-level parser only (SPEC §4 shape `incedental --config <p> <subcommand>`).
**Verified in probe:** missing `--config` → exit 1; subparser missing required arg → exit 1 (subparsers use the parent's class); unknown option → exit 1; mistyped subcommand prints `maybe you meant 'parse'?` (3.15 `suggest_on_error=True` default); `color=False` stays plain under `FORCE_COLOR=1`. `ArgumentParser.__init__` signature on 3.15 includes `exit_on_error=True, *, suggest_on_error=True, color=True` [VERIFIED: `inspect.signature` in probe].
```python
class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(ExitCode.RUNTIME, f"incedental: error: {message}\n")

def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="incedental", color=False)
    parser.add_argument("--config", required=True, metavar="PATH")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in SUBCOMMANDS:          # the seven names from D-11
        sub.add_parser(name)          # pii-check etc. get their positional/flags in later phases
    return parser
```
`main(argv: Sequence[str] | None = None) -> int` returns the code. The uv-generated console script calls `sys.exit(main())` [VERIFIED: probe `.venv/bin/incedental` contents]. `-h` still exits `0`.

Stub argument shapes (discretion): reserve SPEC §4's arguments now (`pii-check <file>`, `--upstream-numbers`, `--updates`, `--plan`, `--write`) or leave them to later phases. Recommendation: register only the subcommand names now. Adding arguments later does not change the CLI shape D-11 locks, and the stub would ignore them anyway.

### Pattern 2: Collect-all validator → frozen Profile
Schema (field list quoted from `docs/SPEC.md:55-97` and D-07/D-08):

| Key | Required | JSON type | Load-time check |
|-----|----------|-----------|-----------------|
| `name` | yes | string | non-empty |
| `log_path` | yes | string | `~` expand + normalise (D-09) |
| `upstream_repo` | yes | string | owner/name regex |
| `local_checkout` | yes | string | `~` expand + normalise |
| `base_ref` | yes | string | non-empty |
| `fields` | yes | object str→str | required roles `status`,`component`,`artifact`,`summary`; optional `version`,`evidence`,`recurrence`; others rejected |
| `fork_repo` | no | string or `null` | owner/name regex |
| `issue_template` | no | string | relative + contained (D-10) |
| `fork_labels` | no | object str→array of str | types |
| `pii_patterns` | no | array of str | each `re.compile`s; reject `""` (recommendation: an empty pattern matches everything) |
| `min_version_for_active` | no | string | strict `X.Y.Z` → `tuple[int, int, int]` |

The validator shape: `validate(raw: dict[str, object]) -> tuple[Profile | None, list[str]]`, or one that raises `ProfileError(lines)` once at the end. Every check appends `"<key path>: <problem>"` and carries on. Key-path syntax (discretion, recommended): dotted plus index, e.g. `fields.status`, `pii_patterns[2]`, `fork_labels.bug[0]`. Use `(root)` for document-level errors. `cli.py` prefixes each line with `incedental: profile <path>: ` (D-14). Store `pii_patterns` as `tuple[str, ...]` of the raw strings: Phase 4 compiles them with its own flags (PITFALLS.md line 107 anticipates case-insensitive compilation), and compile validity does not depend on `IGNORECASE`. Type the mapping fields as `Mapping[str, str]` / `Mapping[str, tuple[str, ...]]` so mypy blocks mutation.

### Anti-Patterns to Avoid
- **`Path(a / b).is_relative_to(base)` without `normpath`:** lexical, so it accepts `..` escapes (verified `True` for `/home/u/repo/../x`).
- **`base / rel` when `rel` is absolute:** pathlib discards the base (verified `→ /etc/passwd`); check `is_absolute()` first.
- **`expanduser()` on `issue_template`:** `~/x` becomes absolute (verified). Reject a leading `~` with a "must be relative to local_checkout" message rather than expanding it.
- **`re.match`/`$` for format checks:** use `fullmatch` (`$` accepts a trailing `\n`) and `[0-9]` not `\d` (`\d` matches non-ASCII digits).
- **Stopping at the first schema error:** violates D-13.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON syntax error position | own tokenizer | `json.JSONDecodeError.lineno/.colno/.msg` | 1-based, verified: `'{"a":1,}'` → `1 7 Illegal trailing comma before end of object` |
| Regex validity | heuristics | `re.compile` in `try/except re.error` | `re.PatternError is re.error` → `True` on 3.15 (verified); `exc.pos` gives the offset |
| Path normalisation | string splitting | `os.path.normpath` + `PurePath.is_relative_to` | handles `.`, `..`, `//` |
| Console script wrapper | custom shim | `[project.scripts] incedental = "incedental.cli:main"` | uv generates `sys.exit(main())` |
| Reading pyproject in packaging test | regex | `tomllib` (stdlib) | test-only, no runtime dep |

## Common Pitfalls

### Pitfall 1: argparse usage errors exit 2 (collides with D-05)
**What goes wrong:** a missing `--config` exits `2`, which the Phase-6 skill reads as "profile invalid".
**How to avoid:** use the `_Parser.error()` override (Pattern 1).
**Warning signs:** a test for `main(["parse"])` sees `SystemExit(2)`. Negative control: assert `exc.value.code == 1` and the text `the following arguments are required: --config` (verified string).

### Pitfall 2: ANSI colour in stderr under `FORCE_COLOR`
Python 3.15 argparse defaults to `color=True` and honours `FORCE_COLOR` without a TTY. Verified: usage printed with `^[[1;34m` escapes. Pass `color=False`. Add a test that runs the subprocess with `env={**os.environ, "FORCE_COLOR": "1"}` and asserts no `"\x1b["` in stderr. Setting env on the child is allowed under the operator's test rule.

### Pitfall 3: Lexical containment and symlinks (D-10)
The load-time check is lexical by decision: no filesystem access. It cannot see a symlink inside `local_checkout` (for example a `.github` directory linked elsewhere) that points outside. Correct algorithm: reject absolute paths, a leading `~`, and empty paths; take `os.path.normpath(checkout / rel)`; then require `is_relative_to(checkout)` and `!= checkout`. **Route to Phase 4:** before reading, `render-template` must `resolve(strict=True)` both the template and `local_checkout` and repeat `is_relative_to`. Planner: add that to Phase 4's notes and do not build it here.

### Pitfall 4: Unreadable vs malformed classification (D-14)
`read_text(encoding="utf-8")` raises `OSError` for missing, permission-denied, and is-a-directory paths; all of these exit `1`. A non-UTF-8 file raises `UnicodeDecodeError`, which is a `ValueError` and not an `OSError`, so catch it separately: it is a malformed profile and exits `2`. A UTF-8 BOM survives `read_text` as `U+FEFF (BOM)` and makes `json.loads` fail, which is reported as malformed (`[ASSUMED]`, not probed). Top-level JSON that is not an object (`[1]` parses fine) needs an explicit `(root): expected a JSON object` error.

### Pitfall 5: Silent duplicate keys
`json.loads` keeps the last of any duplicated key. A profile with two `pii_patterns` keys would silently drop the first list and weaken the PII guard. Recommendation, within validator discretion: pass `object_pairs_hook` that records duplicates and report them as `<key>: duplicate key` (exit 2). The probe implementation raised from the hook; a recording hook is preferable because it keeps D-13's collect-all behaviour.

### Pitfall 6: Strict mypy on tests
`mypy --strict src tests` requires annotations on test functions and fixtures even though ruff's `ANN` is ignored for tests (verified: strict reports `no-untyped-def`). Annotate tests (`-> None`, `tmp_path: Path`, `capsys: pytest.CaptureFixture[str]`); the probe passed this way.

### Pitfall 7: ruff `S603` in tests
A `subprocess.run([sys.executable, "-m", "incedental", ...])` in tests trips `S603` (verified). The tests per-file-ignore must be `["S101", "S603", "ANN"]`.

### Pitfall 8: `uv init` defaults to 3.14 here
On this host `uv init` wrote `requires-python = ">=3.14"` and `.python-version` = `3.14` (verified). Set both to 3.15. `uv python find '>=3.15'` resolves `/home/linuxbrew/.linuxbrew/bin/python3`, and `uv sync` then used 3.15.2.

### Pitfall 9: Relative `log_path` / `local_checkout`
D-09 says "normalise" but does not say what a relative path is relative to. Resolving against the process CWD makes a profile's meaning depend on where it is invoked from. See Open Question 1.

## Code Examples

The snippets below were exercised in the probe (ruff, mypy --strict, and pytest green), except where marked.

### pyproject.toml
```toml
[project]
name = "incedental"
version = "0.1.0"
description = "Incident-log triage, verification, and GitHub issue/fork-mirror CLI"
readme = "README.md"
requires-python = ">=3.15"
dependencies = []

[project.scripts]
incedental = "incedental.cli:main"

[dependency-groups]
dev = ["mypy>=2.4.1", "pytest>=9.2.0", "ruff>=0.17.4"]

[build-system]
requires = ["uv_build>=0.13.10,<0.14.0"]
build-backend = "uv_build"

[tool.ruff]
target-version = "py315"
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM", "PTH", "RUF", "S", "ANN"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "S603", "ANN"]

[tool.mypy]
python_version = "3.15"
strict = true
warn_unreachable = true
enable_error_code = ["ignore-without-code", "redundant-expr", "truthy-bool"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = ["-ra", "--strict-markers", "--strict-config"]
```
(Probe differences: dev deps were unversioned and `description` differed; everything else ran as shown.)

### JSON decode with line/column
```python
try:
    data = json.loads(text)
except json.JSONDecodeError as exc:
    raise ProfileError([f"line {exc.lineno} column {exc.colno}: {exc.msg}"]) from exc
```
Verified: input `'{\n  "name": "x",\n  "log_path": \n}'` → `line 4 column 1: Expecting value`.

### Format regexes (use `fullmatch`)
```python
SEMVER_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
REPO_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
# additionally reject repo name "." or ".."
```
Verified for semver: `1.22.0` passes. These fail: `1.22.0\n`, `01.2.3`, `1.2`, Arabic-Indic `١.2.3`. The probe used a stricter owner regex (no `--`, no trailing hyphen). The recommended one above is deliberately permissive [ASSUMED]: the hyphen rules found in docs are stated for *normalized Enterprise usernames* [CITED: docs.github.com/en/enterprise-cloud@latest/admin/managing-iam/iam-configuration-reference/username-considerations-for-external-authentication], and older github.com accounts may contain characters that today's rules would reject [ASSUMED]. A too-strict regex would block a real owner, whereas the purpose of D-08 is to catch format mistakes such as a pasted URL or a missing `/`. The repo-name character set and the 100-character limit are [ASSUMED].

### Containment (D-10)
```python
def is_contained(checkout: Path, rel: str) -> bool:
    if not rel or rel.startswith("~") or Path(rel).is_absolute():
        return False
    joined = Path(os.path.normpath(checkout / rel))
    return joined != checkout and joined.is_relative_to(checkout)
```
Verified cases: `.github/ISSUE_TEMPLATE/bug.yml` ✓, `a/../b.yml` ✓, `../repo2/x.yml` ✗, `/etc/passwd` ✗, `a/../../x` ✗, `.` ✗. The `~` and empty-string branches are additions that were not probed, so add tests for them.

### Testing the CLI
```python
def test_missing_config_exits_1(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["parse"])
    assert exc.value.code == 1
    assert "the following arguments are required: --config" in capsys.readouterr().err

def test_module_entrypoint_missing_file(tmp_path: Path) -> None:
    r = subprocess.run([sys.executable, "-m", "incedental", "--config", str(tmp_path / "nope.json"), "parse"],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 1
    assert r.stdout == ""
    assert "No such file or directory" in r.stderr
```
Use in-process `main(argv)` for the bulk (each run took well under a second; the 5 probe tests finished in 0.12 s). Use `subprocess` only to prove `python -m incedental`, the real process exit code, empty stdout, and the `FORCE_COLOR` control. For `~` expansion, compare against `Path.home()` in-process; that needs no env mutation. The negative control is that a path without `~` stays unchanged.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| argparse plain output | `color=True` default, honours `FORCE_COLOR` | Python 3.14 [ASSUMED version; behaviour verified on 3.15.2] | pass `color=False` |
| silent bad-choice error | `suggest_on_error=True` default | Python 3.14+ [ASSUMED version; default verified on 3.15] | error text includes "maybe you meant"; don't assert on the full message |
| `re.error` | `re.PatternError` (alias) | Python 3.13 [ASSUMED version; alias verified on 3.15] | either name works |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Permissive owner regex is correct trade-off; repo charset `[A-Za-z0-9._-]`, ≤100 chars | Code Examples | Valid repo rejected, or typo accepted; fix is a one-line regex change |
| A2 | A UTF-8 BOM makes `json.loads` fail after `read_text("utf-8")` | Pitfall 4 | A BOM profile is accepted instead; harmless |
| A3 | `exit_on_error=False` does not cover all error paths | Alternatives | None: the override is the recommendation either way |
| A4 | Python version in which argparse colour/suggestion and `re.PatternError` appeared | State of the Art | None for this phase: behaviour was verified on 3.15.2 |

## Open Questions (RESOLVED)

1. **What are relative `log_path` / `local_checkout` values relative to?** (Pitfall 9) — **RESOLVED:** operator chose reject (CONTEXT D-15).
   - What we know: D-09 says to expand `~` and normalise, without saying more. The SPEC example uses `~/` paths only.
   - What's unclear: whether relative paths should resolve against CWD, against the profile file's directory, or be rejected.
   - Recommendation: reject a path that is still relative after `~` expansion, with the error `<key>: must be absolute or start with ~`. This is the simplest fail-fast option and it makes a profile mean the same thing from any CWD. It does narrow what D-09 accepts, so the planner should treat it as a user decision (confirm in discuss or plan-check), not as settled.
2. **Supply-chain scanning for the new `uv.lock`.** — **RESOLVED:** operator deferred it to a separate follow-up (CONTEXT Deferred Ideas; issue denniyahh/incedental#1). CONF-03 does not require it, but the operator's global rule asks for `pip-audit` or `osv-scanner` plus a gitleaks pre-commit. Recommendation: leave it out of this phase and raise it as a separate decision, so Phase 1 stays scoped to CONF-01..03.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python ≥3.15 | runtime | ✓ | 3.15.2 (`/home/linuxbrew/.linuxbrew/bin/python3.15`) | — |
| uv | packaging, runs | ✓ | 0.13.10 | — |
| PyPI network access | first `uv sync` | ✓ (probe resolved and installed 13 packages) | — | — |

No dependency is missing. `gh` is not needed in this phase.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 (+ ruff 0.17.6, mypy 2.4.1 as gates) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (none yet: Wave 0) |
| Quick run command | `uv run pytest -x -q` |
| Full suite command | `uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src tests && uv run pytest` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CONF-01 | Full SPEC example profile loads into `Profile` (must-pass control) | unit | `uv run pytest tests/test_config.py -k valid -x` | ❌ Wave 0 |
| CONF-01 | Minimal profile (required keys only; `fork_repo: null`) loads; optional fields default | unit | `uv run pytest tests/test_config.py -k minimal -x` | ❌ Wave 0 |
| CONF-01 | Each of 7 subcommands loads config then prints "not implemented yet", exit 1 | unit (in-process) | `uv run pytest tests/test_cli.py -k stub -x` | ❌ Wave 0 |
| CONF-02 | `~/x` in `log_path`/`local_checkout` → `Path.home()/x`; non-`~` path unchanged | unit | `uv run pytest tests/test_config.py -k tilde -x` | ❌ Wave 0 |
| CONF-02 | Malformed JSON → one line with `line L column C`, exit 2, stdout empty | unit + 1 subprocess | `uv run pytest tests/test_cli.py -k malformed -x` | ❌ Wave 0 |
| CONF-02 | Each must-trip case asserts its own error text: missing required key, unknown key (D-06), unknown role, missing required role (D-07), bad regex, empty regex, bad owner/name, bad semver, wrong JSON type, escaping/absolute/`~` `issue_template`, non-object root, duplicate key | unit (parametrised, one scenario per case) | `uv run pytest tests/test_config.py -k trip -x` | ❌ Wave 0 |
| CONF-02 | Two simultaneous errors → both lines reported (D-13) | unit | `uv run pytest tests/test_config.py -k collects_all -x` | ❌ Wave 0 |
| CONF-02 | Missing / directory `--config` path → exit 1 (D-14); non-UTF-8 → exit 2 | unit | `uv run pytest tests/test_cli.py -k unreadable -x` | ❌ Wave 0 |
| CONF-02 | Missing `--config` → exit 1 with argparse text (Pitfall 1) | unit | `uv run pytest tests/test_cli.py -k usage -x` | ❌ Wave 0 |
| CONF-02 | `FORCE_COLOR=1` subprocess → no `\x1b[` in stderr (Pitfall 2) | subprocess | `uv run pytest tests/test_cli.py -k color -x` | ❌ Wave 0 |
| CONF-03 | `pyproject` `dependencies == []`, `requires-python == ">=3.15"`, `build-backend == "uv_build"` (via `tomllib`) | unit | `uv run pytest tests/test_packaging.py -x` | ❌ Wave 0 |
| CONF-03 | `python -m incedental` and `incedental` console script both run | subprocess / smoke | `uv run pytest tests/test_cli.py -k entrypoint -x`; `uv run incedental --config x parse; echo $?` → `1` | ❌ Wave 0 |
| CONF-03 | Quality gates green | gate | full suite command above | ❌ Wave 0 |

Each must-trip test asserts on the problem text for its key path, not only on exit code `2`. The valid-profile test is the must-pass control and must stay green next to them.

### Sampling Rate
- **Per task commit:** `uv run pytest -x -q`
- **Per wave merge:** full suite command
- **Phase gate:** full suite green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `pyproject.toml`, `.python-version` (`3.15`), `uv.lock` via `uv sync`
- [ ] `tests/conftest.py`: `valid_profile_dict()` fixture (the SPEC §3 example with tmp paths) and a `write_profile(tmp_path, data)` helper
- [ ] `tests/test_config.py`, `tests/test_cli.py`, `tests/test_packaging.py`

## Security Domain

### Applicable ASVS Categories (L1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | — (no auth; `gh` handles it in later phases) |
| V3 Session Management | no | — |
| V4 Access Control | no | — |
| V5 Input Validation | yes | strict allow-list validator: unknown keys/roles rejected, type checks, `fullmatch` regexes |
| V6 Cryptography | no | — |
| V12 Files and Resources | yes | `issue_template` containment (`normpath` + `is_relative_to`); symlink re-check routed to Phase 4 |
| V14 Configuration | yes | fail-fast on any invalid profile; no env/default config fallback (D-12) |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Path traversal via `issue_template` (`../`, absolute, `~`) | Tampering / Info disclosure | Lexical containment at load; `resolve(strict=True)` re-check at read (Phase 4) |
| Duplicate/typo'd safety key silently weakening PII guard | Tampering | Reject unknown keys (D-06) and duplicate keys (Pitfall 5) |
| Empty or over-broad `pii_patterns` | Denial of service (every draft flagged) | Reject `""`; operator-authored regex, so ReDoS risk is low and not mitigated here |
| Repo value starting with `-` reaching `gh` argv later | Tampering | Owner regex requires an alphanumeric first character |

## Sources

### Primary (HIGH confidence)
- Throwaway probe on this host (created under the gitignored `.gsd/research-scratch-01/` and deleted; `git status` clean afterwards): `uv init` output, `uv sync` resolution, the generated console script, `ruff check`/`format`, `mypy --strict`, `pytest`, `uv build` wheel listing, and stdlib behaviour probes (`json`, `re`, `pathlib`, `argparse` signature, colour, and exit codes).
- Repo files read this session: `01-CONTEXT.md`, `docs/SPEC.md` §3/§4/§7, `.planning/research/STACK.md`, `GEMINI.md`, `.planning/config.json`, plus targeted `rg` of ARCHITECTURE.md and PITFALLS.md.

### Secondary (MEDIUM confidence)
- [GitHub Docs: username considerations for external authentication](https://docs.github.com/en/enterprise-cloud@latest/admin/managing-iam/iam-configuration-reference/username-considerations-for-external-authentication): hyphen and length rules for normalized usernames.

The research-plan/cache seam and Context7 were not used. The local probe gave a stronger check than documentation for every toolchain question, and the operator's rules ask for the cheapest check that answers each question.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (resolved, installed, and run green on the host, with negative controls)
- Architecture: HIGH (patterns exercised in the probe; the structure follows the locked decisions)
- Pitfalls: HIGH for 1–8 (each reproduced); MEDIUM for 9 (a gap in the decision text)

**Research date:** 2026-12-04
**Valid until:** 2027-01-03 (the toolchain is stable; `uv_build` is pinned `<0.14`)
