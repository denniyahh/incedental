# Incedental — Design & Requirements Specification

> **Repository:** `denniyahh/incedental`  
> **Purpose:** Generic, portable incident-log triage, verification, upstream GitHub issue management, and optional personal-fork mirroring for any GitHub-hosted software project.

---

## 1. Problem Statement

Append-only incident logs (such as `~/.config/agents/gsd-manual-fix-incidents.md`, currently 257 KB / 202 entries / ~150+ `open`) accumulate recurrences, stale entries already fixed upstream, project-local/operational notes, and genuine upstream defects. Triaging them manually is error-prone and expensive; triaging them purely with an LLM wastes tokens and risks posting low-quality, duplicate, or PII-leaking issues to public upstream repositories.

**Incedental** splits the workflow cleanly into:
1. A **deterministic, zero-dependency Python CLI** (parsing, clustering, PII scanning, fork-mirror deduplication, atomic log updates, and `gh` execution).
2. A **portable AI agent skill** (`incident-triage`) that orchestrates codebase accuracy verification and upstream duplicate search against any configured GitHub project, gated behind a single operator approval step.

---

## 2. Core Goals & Requirements

### Functional Requirements
1. **Review, intra-log deduplication, and accuracy assessment**
   - Parse any append-only markdown incident log losslessly (handling multi-line fields, parenthetical `Status:` notes like `open (recurrence; same as ...)` or `bypassed (upstream ...)`, and mixed version formats such as `@org/pkg 1.23.0`, JSON `{"packageName":...,"version":...}`, or `unknown`).
   - Deterministically separate entries that already cite an `upstream_repo#NNN` URL from genuinely un-triaged `open` entries.
   - Cluster remaining `open` entries by normalized `(component, artifact)` and text similarity so verification runs per cluster rather than per raw entry.
   - Verify each cluster against a fresh local checkout at `base_ref` (`src/`, workflows, docs, git history) with mandatory `file:line` or fixing-commit evidence.
   - Classify every cluster into one of five exact verdicts:
     - `fixed-on-base` (cite fixing commit/PR on `base_ref`)
     - `not-upstream-defect` (operational interruption, operator-directed edit, or project-local issue)
     - `dup-of-existing-upstream` (open or closed upstream issue `#NNN` exists)
     - `new-upstream-bug` / `new-upstream-enhancement` (verified still present/missing on `base_ref`, no upstream match)
     - `needs-human-repro` (cannot be confirmed from code inspection alone)

2. **Upstream duplicate check & issue/comment management**
   - Search both **open and closed** issues/PRs in `upstream_repo` via `gh search issues`.
   - Choose the right upstream action per verified cluster:
     - `CREATE_NEW`: render a complete draft conforming to `upstream_repo`'s configured `.github/ISSUE_TEMPLATE/*.yml` (or a clean standard fallback if absent) so upstream triage bots confirm it on the first pass.
     - `ADD_EVIDENCE (#NNN)`: post a concise comment on an existing open upstream issue **only** when the log adds materially new evidence (e.g., reproduces on a newer version, affects an additional verb/path, or adds a minimal repro). Never post noisy "+1" comments.
     - `LINK_ONLY (#NNN)`: link the incident log entries to the existing upstream issue without commenting.

3. **Optional personal fork mirroring (`fork_repo`)**
   - When `fork_repo` is configured (e.g. `denniyahh/gsd-core`), create a corresponding tracking issue in `fork_repo` linked to the upstream issue URL and incident log entry dates, tagged with configured labels (`dogfooding`, `bug`/`enhancement`, `ready-to-fix`/`needs-repro`).
   - Query `gh issue list --repo <fork_repo> --state all` before creating to guarantee **idempotency** (reuse/update an existing fork mirror matching `upstream_repo#NNN` rather than creating duplicates).
   - If `fork_repo` is omitted from the profile, skip mirroring cleanly (supports projects owned directly without a fork).

### Non-Functional & Safety Requirements
- **Zero external runtime dependencies**: Python 3 stdlib only (`pathlib`, `dataclasses`, `json`, `re`, `subprocess`, `tempfile`, `os`, `hashlib`), delegating GitHub API operations to the authenticated `gh` CLI.
- **Code quality**: Type hints on all public functions/methods, `ruff check` + `ruff format`, `mypy --strict`, and `pytest` unit/integration tests (with negative controls for PII checks, parser edge cases, and atomic writes).
- **Dry-run by default**: No GitHub mutation (`gh issue create`/`comment`) or log write occurs without `--write` after explicit operator approval.
- **Per-cluster batch approval gate**: Operator reviews a compact table (`cluster_id | entries | verdict | upstream_action | fork_action`) and can approve all or selectively (`approve 1,3,5; skip 2`).
- **Deterministic PII & leak guard**: Every upstream draft/comment is scanned before presentation and before execution against configured `pii_patterns` plus built-in home-directory regexes (`/(home|Users)/[^/\s]+`), failing closed on any hit.
- **Lossless atomic log updates**: Only targeted `Status:` lines are rewritten (via `tempfile` + `os.replace`); all surrounding prose, formatting, and history remain byte-for-byte untouched.

---

## 3. Configuration Profile Schema

Profiles live in JSON (stdlib-native, no YAML dependency), e.g. `~/.config/agents/incident-triage/<project>.json`, passed via `--config <path>`:

```json
{
  "name": "gsd-core",
  "log_path": "~/.config/agents/gsd-manual-fix-incidents.md",
  "upstream_repo": "open-gsd/gsd-core",
  "fork_repo": "denniyahh/gsd-core",
  "local_checkout": "~/Github/gsd-core",
  "base_ref": "upstream/next",
  "issue_template": ".github/ISSUE_TEMPLATE/bug_report.yml",
  "fork_labels": {
    "default": ["dogfooding"],
    "bug": ["bug", "ready-to-fix"],
    "enhancement": ["enhancement", "ready-to-fix"],
    "needs_repro": ["bug", "needs-repro"]
  },
  "pii_patterns": [
    "/home/denniyahh",
    "devflow/"
  ],
  "min_version_for_active": "1.22.0",
  "fields": {
    "status": "Status",
    "version": "GSD version",
    "component": "Produced by",
    "artifact": "Artifact",
    "summary": "What was wrong",
    "evidence": "Evidence",
    "recurrence": "Recurrence"
  }
}
```

### Field Notes
- `fork_repo`: optional (`null` or omitted disables fork mirroring).
- `issue_template`: optional relative path inside `local_checkout`; if present, required headings/fields are extracted for upstream draft generation.
- `fields`: maps any incident log's markdown bullet labels to canonical roles so the parser works across arbitrary log conventions.
- `min_version_for_active`: optional semver hint; clusters whose newest entry is older than this are prioritized for `fixed-on-base` checks.

---

## 4. CLI Interface (`incedental`)

Invoked as `incedental --config <profile.json> <subcommand>` (or `python -m incedental ...`):

| Subcommand | Purpose | Mutates? |
|---|---|---|
| `parse` | Parse `log_path` into structured JSON entries with stable anchors (`date + heading hash`), `status_kind`, `inline_urls`, and normalized `version`. | No |
| `cluster` | Separate already-linked entries and group remaining `open` entries into deduplicated candidate clusters (zero LLM cost). | No |
| `render-template` | Extract required sections from `issue_template` (or fallback) to scaffold an upstream issue draft. | No |
| `pii-check <file>` | Scan a draft/plan against `pii_patterns` + generic home-path/secret regexes; exit non-zero on hits. | No |
| `check-fork-mirrors --upstream-numbers <csv>` | Query `fork_repo` via `gh` to report which upstream issues already have fork mirrors. | No |
| `apply-status --updates <json> [--write]` | Atomically update targeted `Status:` lines in `log_path` (dry-run diff by default). | Only with `--write` |
| `execute --plan <approved-plan.json> [--write]` | Run `pii-check`, execute approved upstream creates/comments, create/link fork mirrors (idempotently), and call `apply-status --write`. | Only with `--write` |

---

## 5. Five-Stage Agent Skill Workflow (`incident-triage`)

Shipped in `skills/incident-triage/SKILL.md` (installable/symlinkable into `~/.gemini/config/skills/` or `~/.agents/skills/`):

1. **Stage 1 — Parse & Cluster**: Run `incedental --config <profile> cluster`.
2. **Stage 2 — Codebase Accuracy Verification**: Fetch `base_ref` in `local_checkout` and fan out parallel read-only verification agents across clusters. Every verdict must cite `file:line` or a fixing commit/PR.
3. **Stage 3 — Upstream Duplicate Search**: Search `upstream_repo` (open + closed) via `gh search issues`; assign `CREATE_NEW`, `ADD_EVIDENCE (#NNN)` (only if materially new), or `LINK_ONLY (#NNN)`.
4. **Stage 4 — Draft, PII Check & Batch Approval Gate**: Render upstream drafts against `issue_template`, run `pii-check` and `check-fork-mirrors`, and present a single compact approval table to the operator.
5. **Stage 5 — Execute & Sync**: After explicit operator approval (`approve all` or selective cluster IDs), run `incedental --config <profile> execute --plan <approved.json> --write`.

---

## 6. First Target Profile (`gsd-core`) & Initial Validation

- **Profile**: `profiles/gsd-core.example.json` (real local config in `~/.config/agents/incident-triage/gsd-core.json`).
- **Upstream**: `open-gsd/gsd-core` (base `upstream/next`, template `.github/ISSUE_TEMPLATE/bug_report.yml`).
- **Fork**: `denniyahh/gsd-core` (issues `#1`–`#10` already seeded as of 2026-12-04; `check-fork-mirrors` must detect and avoid duplicating them).
- **Source log**: `~/.config/agents/gsd-manual-fix-incidents.md` (202 entries, ~150+ `open`).

---

## 7. Planned Repo Layout & Milestones

```text
incedental/
├── docs/
│   └── SPEC.md                  # This specification
├── src/incedental/
│   ├── __init__.py
│   ├── cli.py                   # CLI entrypoint & subcommands
│   ├── config.py                # Profile dataclass & loader
│   ├── parser.py                # Lossless markdown incident-log parser & atomic updater
│   ├── cluster.py               # Deterministic intra-log deduplication & clustering
│   ├── pii.py                   # PII & private-path scanner
│   ├── template.py              # GitHub issue template parser & draft renderer
│   └── github.py                # `gh` CLI wrapper (duplicate search, fork mirrors, execute)
├── tests/
│   └── ...                      # pytest suite + negative controls
├── skills/
│   └── incident-triage/
│       └── SKILL.md             # Portable 5-stage agent skill
├── profiles/
│   └── gsd-core.example.json    # Example profile for open-gsd/gsd-core
└── pyproject.toml               # Python packaging, ruff, mypy --strict, pytest config
```

### Suggested Build Order
1. **Scaffold & Config**: `pyproject.toml`, `config.py`, and profile schema validation tests.
2. **Parser & Atomic Updater**: `parser.py` tested against real-world edge cases from `gsd-manual-fix-incidents.md` (parenthetical statuses, JSON/plain/unknown versions, multi-line fields, round-trip byte preservation).
3. **Deterministic Clustering**: `cluster.py` (pre-linked separation + `(component, artifact)` clustering + version recency tagging).
4. **Template Renderer & PII Guard**: `template.py` + `pii.py` with must-trip and must-pass negative controls.
5. **GitHub Wrapper & Executor**: `github.py` + `cli.py` (`check-fork-mirrors`, `apply-status`, `execute` dry-run and `--write`).
6. **Agent Skill & First Dry-Run**: `skills/incident-triage/SKILL.md`, `gsd-core.json` profile, and initial dry-run triage against `gsd-manual-fix-incidents.md`.
