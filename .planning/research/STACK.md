# Stack Research

**Domain:** Zero-dependency Python 3.15+ CLI wrapping `gh` CLI for incident-log triage, GitHub issue-form rendering, PII guarding, and fork-mirror management (paired with a portable AI agent skill)
**Researched:** 2026-12-04
**Confidence:** HIGH (local runtime, `uv`, and `gh` CLI flags verified directly on host; PyPI dev-tool latest versions verified via web search — MEDIUM on exact patch numbers)

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended | Confidence |
|------------|---------|---------|-----------------|------------|
| Python | `>=3.15` (`3.15.2` verified locally) | Runtime & sole runtime dependency (stdlib only) | Zero-dependency portability, minimal supply-chain surface, modern typing (`StrEnum`, `slots=True` dataclasses, `type` aliases, PEP 695 generics), fast startup for CLI invocations | HIGH (verified `python3 --version` on host) |
| `uv` + `uv_build` | `uv 0.13.10` (`uv_build>=0.13,<0.14`) | Project, venv, lockfile, script runner, and PEP 517 pure-Python build backend | Native fast-path pure-Python builds with zero setuptools boilerplate; manages PEP 735 `[dependency-groups]` for dev tools while keeping `[project.dependencies] = []` cleanly separated; supports `uv run` and `uv tool install` | HIGH (`uv --version` & `uv init --help` verified locally; `uv_build` version constraint verified via docs) |
| GitHub CLI (`gh`) | `>=2.106` (`2.106.1` verified locally) | GitHub search, issue listing, issue creation, and commenting | Delegates OAuth/SSO/keyring auth, pagination, and API transport to the operator's already-authenticated CLI without adding `requests`/`httpx`/`PyGithub` runtime dependencies | HIGH (verified `gh --version` and all subcommand `--help` outputs locally) |

### Stdlib Modules (Zero-Dependency Runtime Architecture)

No external runtime libraries are permitted. Every domain capability maps cleanly to specific Python 3.15 stdlib modules:

| Module | Purpose | When / How to Use | Confidence |
|--------|---------|-------------------|------------|
| `argparse` | CLI entrypoint (`incedental --config <path> <subcommand>`) | Parent parser with `--config` + `add_subparsers(dest="command", required=True)`. Pair with `src/incedental/__main__.py` so both `incedental` and `python -m incedental` work. | HIGH |
| `dataclasses` + `enum` (`StrEnum`) | Immutable domain models (`Profile`, `IncidentEntry`, `Cluster`, `PiiFinding`, `TemplateField`, `ActionPlan`) | Use `@dataclass(frozen=True, slots=True)` for memory efficiency, immutability, and strict `mypy` compatibility. Use `StrEnum` for closed vocabularies (`StatusKind`, `Verdict`, `UpstreamAction`). | HIGH |
| `json` | Profile loading (`config.py`), CLI machine-readable stdout, and `gh --json` parsing | Profiles use JSON specifically to avoid a `PyYAML` runtime dependency. Use `json.loads` with explicit runtime schema validation into typed dataclasses. | HIGH |
| `pathlib` | Cross-platform path handling (`expanduser()`, `resolve()`, `read_text(encoding="utf-8")`) | Normalize `~` in profile paths (`log_path`, `local_checkout`) and resolve relative `issue_template` paths safely inside `local_checkout`. | HIGH |
| `re` + `hashlib` | Lossless markdown parsing, PII scanning, semver parsing, and stable entry anchors | Pre-compile module-level `re.Pattern` constants. Compute stable anchors via `hashlib.sha256(f"{date}\0{heading}".encode("utf-8")).hexdigest()[:12]`. | HIGH |
| `tempfile` + `os` + `difflib` | Lossless atomic `Status:` updates and dry-run unified diffs | Write to `tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=log_path.parent, delete=False, newline="")`, `flush()` + `os.fsync()`, copy permissions (`st_mode`), and swap via `os.replace()` (atomic on POSIX when same directory/filesystem). Use `difflib.unified_diff` for dry-run previews. | HIGH |
| `difflib` + `collections` | Deterministic intra-log clustering (stdlib-only text similarity) | Combine normalized `(component, artifact)` bucketing with token Jaccard similarity (`re.findall` + stopword filter) and `difflib.SequenceMatcher.ratio()`, merged via a ~20-line Union-Find (Disjoint Set Union) so clustering is order-independent. | HIGH |
| `subprocess` | Safe `gh` CLI wrapper (`github.py`) | Always pass explicit `list[str]` argv (never `shell=True`), `capture_output=True`, `text=True`, `timeout=30`, `check=False`, and feed markdown bodies via `input=body` with `--body-file -`. | HIGH |

### Development Tools

Installed exclusively in PEP 735 `[dependency-groups] dev` (never in `[project.dependencies]`):

| Tool | Version | Purpose | Configuration Notes | Confidence |
|------|---------|---------|---------------------|------------|
| `ruff` | `>=0.17.4` | Linting + formatting (`ruff check` & `ruff format`) | `target-version = "py315"`, `line-length = 100`. Enable `["E", "F", "I", "UP", "B", "SIM", "PTH", "RUF", "S", "ANN"]` with per-file ignores: `tests/**` ignores `S101`/`ANN`, `src/incedental/github.py` ignores `S603`/`S607` (explicit argv `gh` invocation). | MEDIUM (version via web search; Python 3.15 support confirmed) |
| `mypy` | `>=2.4.1` | Static type checking (`mypy --strict`) | `python_version = "3.15"`, `strict = true`, `warn_unreachable = true`, `enable_error_code = ["ignore-without-code", "redundant-expr", "truthy-bool"]`. Mypy 2.4+ natively supports Python 3.15 syntax. | MEDIUM (version via web search; Python 3.15 support confirmed) |
| `pytest` | `>=9.2.0` | Unit & integration test runner | `testpaths = ["tests"]`, `addopts = ["-ra", "--strict-markers", "--strict-config"]`. Use `tmp_path` for atomic-write/filesystem tests and protocol-injected `SubprocessRunner` for `gh` tests (zero live network calls). | MEDIUM (version via web search; Python 3.15 support confirmed) |

## Key Domain Practices (Prescriptive)

### 1. Parsing GitHub `.github/ISSUE_TEMPLATE/*.yml` with Stdlib Only

GitHub Issue Forms follow a narrow, fixed YAML schema (verified against `open-gsd/gsd-core/.github/ISSUE_TEMPLATE/bug_report.yml` and GitHub's Issue Forms syntax):
- Top-level scalars/lists: `name`, `description`, `title`, `labels` (flow or block list), `assignees`.
- `body:` is a block sequence of form items, each with:
  - `type`: `markdown` | `input` | `textarea` | `dropdown` | `checkboxes` (and optional `file-upload`)
  - `id`: field identifier string
  - `attributes`: `label`, `description`, `placeholder`, `value`, `options` (list of strings for `dropdown`; list of `{label, required}` dicts for `checkboxes`), `multiple`, `default`
  - `validations`: `required: true|false`

**Prescriptive approach:**
- Implement a dedicated indentation-driven YAML-subset parser in `src/incedental/template.py` (~150–200 lines) rather than trying to parse full YAML 1.2.
- Support: `---` document start, `#` comments (outside quotes), block mappings, block sequences (`- item` and `- key: value`), flow string lists (`["bug", "needs-triage"]`), single/double quoted strings with escapes, block scalars (`|`, `|-`, `|+`, `>`, `>-`, `>+`), booleans (`true`/`false`), and integers.
- **Fail-safe fallback:** If an `issue_template` is absent or contains unsupported YAML constructs (anchors `&`/`*`, merge keys `<<`, nested flow mappings), emit a clear stderr warning and fall back to a clean standard Markdown bug/enhancement template rather than crashing.
- **Bot-compatible rendering:** Render each non-`markdown` body item using GitHub's exact Issue Form output headings (`### <attributes.label>\n\n<value>`), skip `type: markdown` static instruction blocks, and render `checkboxes` options as `- [x] <label>` so upstream triage bots parse drafts identically to web-form submissions.

### 2. Deterministic Text Similarity & Clustering with Stdlib Only

- **Stage 1 (Exact bucket):** Group un-triaged `open` entries by normalized `(component, artifact)` (lowercase, strip backticks/quotes, collapse whitespace, normalize path slashes).
- **Stage 2 (Text similarity within/across buckets):**
  - Tokenize `summary` + `artifact` with `re.findall(r"[a-z0-9_./-]+", text.lower())`, dropping high-frequency English stopwords and single-character tokens.
  - Score pairs using **Jaccard similarity** (`len(a & b) / len(a | b)`) combined with `difflib.SequenceMatcher(None, norm_a, norm_b).ratio()` for short headings/summaries.
  - Merge pairs exceeding deterministic thresholds (e.g., same `(component, artifact)` bucket automatically links; cross-bucket or empty-artifact entries link when Jaccard ≥ 0.45 or SequenceMatcher ≥ 0.65) using **Union-Find (Disjoint Set Union)** so cluster membership is strictly deterministic and independent of log entry order.
- **Stage 3 (Version recency tagging):** Extract semver `(major, minor, patch)` from mixed version formats (plain `1.23.0`, `@org/pkg 1.23.0`, JSON `{"version": "1.23.0"}`, or `unknown` → `None`) and compare each cluster's max version against `min_version_for_active`.

### 3. Verified `gh` CLI Flags, JSON Fields & Gotchas

All flags below were verified directly against `gh 2.106.1` on the host:

| Operation | Exact Command Pattern | Verified JSON Fields / Output | Critical Pitfall Avoided |
|-----------|-----------------------|-------------------------------|--------------------------|
| Upstream duplicate search (open + closed) | `gh search issues --repo <owner/repo> --limit 100 --json number,title,state,url,body,labels,createdAt,updatedAt,closedAt -- <query>` | `number`, `title`, `state`, `url`, `body`, `labels`, `createdAt`, `updatedAt`, `closedAt` | **Do NOT pass `--state all`** — `gh search issues` only accepts `{open\|closed}`; omitting `--state` searches both! Always pass `--` before `<query>` so hyphenated queries aren't parsed as flags. |
| Fork mirror inventory (idempotency check) | `gh issue list --repo <fork_repo> --state all --limit 1000 --json number,title,state,url,body,labels` | `number`, `title`, `state`, `url`, `body`, `labels` | Default `--limit` is `30` (silently truncates once a fork exceeds 30 issues) and default `--state` is `open` (misses closed mirrors). Always pass `--state all --limit 1000`. |
| Create upstream or fork issue | `gh issue create --repo <owner/repo> --title <title> --body-file - [--label <l1> --label <l2>]` (stdin = body) | Stdout prints created issue URL (parse issue number from trailing `/issues/(\d+)$`) | Passing `--body <text>` risks `ARG_MAX` overflow and flag-parsing bugs if body starts with `-`. Piping via `--body-file -` avoids both and leaves zero temp files on disk. |
| Comment on existing upstream issue | `gh issue comment <number> --repo <owner/repo> --body-file -` (stdin = body) | Stdout prints created comment URL | Same `--body-file -` safety; never invokes an interactive editor (`--editor` omitted). |

## Installation & Project Scaffold

```toml
[build-system]
requires = ["uv_build>=0.13,<0.14"]
build-backend = "uv_build"

[project]
name = "incedental"
version = "0.1.0"
description = "Generic incident-log triage, verification, and GitHub issue/fork-mirror CLI"
readme = "README.md"
requires-python = ">=3.15"
dependencies = []

[project.scripts]
incedental = "incedental.cli:main"

[dependency-groups]
dev = [
    "mypy>=2.4.1",
    "pytest>=9.2.0",
    "ruff>=0.17.4",
]
```

```bash
# Sync dev environment (creates .venv and uv.lock)
uv sync --group dev

# Run CLI during development
uv run incedental --config profiles/gsd-core.example.json parse

# Quality gates
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict src tests
uv run pytest
```

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| `argparse` (stdlib) | `click` or `typer` | Only if runtime dependencies were allowed and complex shell completion / rich help formatting were required. `argparse` handles 7 subcommands cleanly with zero deps. |
| Stdlib YAML-subset parser (`template.py`) | `PyYAML` / `ruamel.yaml` | If the project needed arbitrary YAML 1.2 config files. GitHub Issue Forms use a tiny, documented schema where a 180-line subset parser avoids adding an external dependency. |
| `gh` CLI via `subprocess` | `urllib.request` + GitHub REST/GraphQL API | Deferred to v2+ (`PROJECT.md` Out of Scope). Only worth building if `gh` is unavailable in a target environment or GraphQL batching is needed for very large repos. |
| `uv_build` | `hatchling` or `flit_core` | If building outside `uv` in legacy pip-only CI environments where `uv_build` isn't desired; otherwise `uv_build` is native to `uv 0.13` and faster. |
| Token Jaccard + `difflib.SequenceMatcher` + Union-Find | `rapidfuzz` / TF-IDF (`scikit-learn`) / embeddings | Only if logs grew to 100k+ entries or required cross-lingual semantic clustering without an LLM stage. For hundreds of incident entries, stdlib token+sequence similarity runs in milliseconds. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `PyYAML` / `requests` / `httpx` / `click` / `pydantic` as runtime deps | Violates the hard zero-external-runtime-dependency constraint; adds supply-chain and install friction for a portable agent-paired CLI | Python 3.15 stdlib (`json`, `dataclasses`, `argparse`, `subprocess` → `gh`) |
| `subprocess.run(..., shell=True)` or `os.system()` | Command injection risk from untrusted incident log titles/summaries/queries | `subprocess.run(["gh", ...], input=body, capture_output=True, text=True, timeout=30, check=False)` |
| `gh issue create --body "<text>"` | Fails on large bodies (`ARG_MAX`), breaks if body begins with `-`, and leaks content into process `ps` args | `gh issue create --body-file -` with `input=body` over stdin |
| `gh search issues --state all` | Invalid flag value in `gh` (`--state` only accepts `open` or `closed` on `gh search issues`) | Omit `--state` on `gh search issues` to search both open and closed |
| `Path.write_text()` directly on `log_path` | Non-atomic; a crash or interrupt mid-write corrupts the operator's 257 KB incident log | `tempfile.NamedTemporaryFile(dir=log_path.parent, delete=False, newline="")` + `os.fsync()` + `os.replace()` |
| `tomllib` / `configparser` for profiles | Spec requires JSON profiles (and `tomllib` is read-only) | `json` (read + write, matches `docs/SPEC.md`) |
| Global env mutation (`os.environ[...] = ...`) in pytest | Leaks state across tests; violates test isolation rules | `monkeypatch.setenv` or subprocess `env=` parameter + `tmp_path` |

## Stack Patterns by Variant

**If `fork_repo` is omitted or `null` in the profile:**
- Skip all `gh issue list --repo <fork_repo>` and fork-mirror creation steps cleanly; `check-fork-mirrors` exits 0 with an empty mapping and a clear note.

**If `issue_template` is absent or fails subset-YAML parsing:**
- Fall back to a built-in deterministic Markdown template (`### Summary`, `### Version`, `### Environment`, `### Steps to Reproduce`, `### Expected vs Actual`, `### Evidence`) and emit a warning on stderr.

**If running in CI or a fresh machine without `gh` authenticated:**
- Unit and integration tests mock the `SubprocessRunner` protocol (never call live `gh`). Runtime `github.py` checks `gh` exit code and stderr and fails closed with an actionable message (`gh auth status` hint) rather than returning empty results as "no duplicates found".

## Version Compatibility

| Package / Tool | Compatible With | Notes |
|----------------|-----------------|-------|
| `Python 3.15.2` | `ruff>=0.17.4`, `mypy>=2.4.1`, `pytest>=9.2.0` | All three dev tools officially support Python 3.15 syntax and runtime. |
| `uv 0.13.10` | `uv_build>=0.13,<0.14` | Pin `<0.14` upper bound on `uv_build` per Astral's versioning policy so minor `uv_build` changes do not break builds. |
| `gh 2.106.1` | GitHub.com REST/GraphQL/Search APIs | `--json` fields and `--body-file -` are stable across `gh` 2.x; `--search-type` is newer (2.x) and not required (default `lexical` is safest and works everywhere). |

## Sources

- Local host inspection (`python3 --version`, `uv --version`, `uv init --help`, `gh --version`, `gh search issues --help`, `gh issue list --help`, `gh issue create --help`, `gh issue comment --help`) — verified exact versions, flags, and JSON fields (**HIGH** confidence).
- `/home/denniyahh/Github/gsd-core/.github/ISSUE_TEMPLATE/bug_report.yml` — verified real-world GitHub Issue Form YAML constructs used by the first target repo (**HIGH** confidence).
- Web search for `ruff`, `mypy`, `pytest` Python 3.15 support and latest releases (`ruff 0.17.4`, `mypy 2.4.1`, `pytest 9.2.0`) — verified compatibility and versions (**MEDIUM** confidence).
- Web search for `uv_build` PEP 517 backend configuration (`uv_build>=0.13,<0.14`) and GitHub Issue Forms YAML schema — verified backend syntax and official form element types (**MEDIUM** confidence).

---
*Stack research for: Incedental (zero-dependency Python 3.15+ stdlib CLI + `gh` CLI + `uv` toolchain)*
*Researched: 2026-12-04*
