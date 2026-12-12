# Architecture Research

**Domain:** Hybrid Deterministic Python CLI + Portable AI Agent Skill for Incident-Log Triage & Upstream Issue Management
**Researched:** 2026-12-04
**Confidence:** HIGH

## Standard Architecture

### System Overview

Incedental enforces a strict **two-tier hybrid boundary** between probabilistic AI reasoning (codebase verification, duplicate judgment, prose drafting) and deterministic local execution (parsing, clustering, PII gating, idempotent GitHub mutations, atomic log updates). All cross-tier communication occurs through versioned JSON contracts over `stdin`/`stdout` or plan files.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│             AI Agent Skill Layer (skills/incident-triage/SKILL.md)      │
│  Probabilistic / Semantic Reasoning — Zero Direct File or GH Mutations  │
├─────────────────────────────────────────────────────────────────────────┤
│  Stage 1:       Stage 2:           Stage 3:          Stage 4:           │
│  Parse &        Parallel Read-Only Upstream Dup      Draft + PII +      │
│  Cluster        Verification       Search (gh)       Approval Table     │
│  (calls CLI)    (at base_ref)      (open + closed)   (calls CLI)        │
└──────┬───────────────┬──────────────────┬─────────────────┬─────────────┘
       │               │                  │                 │
       │               │                  │                 ▼
       │               │                  │   ╔═══════════════════════════╗
       │               │                  │   ║  OPERATOR APPROVAL GATE   ║
       │               │                  │   ║  (approve all / selective)║
       │               │                  │   ╚═════════════╤═════════════╝
       │               │                  │                 │ Stage 5:
       │               │                  │                 │ Approved Plan JSON
       ▼               ▼                  ▼                 ▼ (--write)
┌─────────────────────────────────────────────────────────────────────────┐
│              Deterministic Python 3.15+ Stdlib CLI (incedental)         │
│         Zero External Runtime Dependencies — Dry-Run by Default         │
├─────────────────────────────────────────────────────────────────────────┤
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │                    cli.py (argparse + JSON I/O)                   │  │
│  └───┬──────────┬──────────┬──────────┬──────────┬──────────────┬────┘  │
│      │          │          │          │          │              │       │
│      ▼          ▼          ▼          ▼          ▼              ▼       │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────────┐  │
│  │config  │ │parser  │ │cluster │ │template│ │  pii   │ │   github   │  │
│  │  .py   │ │  .py   │ │  .py   │ │  .py   │ │  .py   │ │    .py     │  │
│  └───┬────┘ └───┬────┘ └───┬────┘ └───┬────┘ └───┬────┘ └─────┬──────┘  │
│      └──────────┴──────────┴──────────┴──────────┴────────────┘         │
│                                  │                                      │
│                    ┌─────────────▼─────────────┐                        │
│                    │  models.py (dataclasses & │                        │
│                    │  versioned JSON codecs)   │                        │
│                    └───────────────────────────┘                        │
└──────────────────────────┬───────────────────────────────┬──────────────┘
                           │                               │
              ┌────────────▼────────────┐     ┌────────────▼────────────┐
              │    Local Filesystem     │     │   gh CLI (subprocess)   │
              │  • Profile JSON         │     │  • upstream_repo (R/W)  │
              │  • Incident Log (.md)   │     │  • fork_repo (R/W, opt) │
              │  • local_checkout (R/O) │     │  • Authenticated via gh │
              └─────────────────────────┘     └─────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Mutates State? | Typical Implementation |
|---|---|---|---|
| `config.py` | Load, expand `~` paths, validate profile JSON (`name`, `log_path`, `upstream_repo`, optional `fork_repo`, `local_checkout`, `base_ref`, `issue_template`, `fork_labels`, `pii_patterns`, `min_version_for_active`, `fields`). | No | Frozen dataclasses + strict schema validator (`json`, `pathlib`). |
| `models.py` | Single source of truth for all cross-module data types and versioned JSON serialization/deserialization (`IncidentEntry`, `Cluster`, `TemplateSpec`, `PiiFinding`, `MirrorStatus`, `StatusUpdate`, `ExecutionPlan`, `ExecutionReceipt`). | No | `@dataclass(frozen=True, slots=True)` with explicit `to_dict()` / `from_dict()` helpers. |
| `parser.py` | Losslessly parse append-only markdown incident logs into `IncidentEntry` records (tracking fenced code blocks, multi-line fields, parenthetical statuses, mixed version formats, stable anchors, inline `upstream_repo#NNN` refs) AND atomically patch targeted `Status:` lines via `tempfile` + `os.replace`. | Only `apply_status_updates(..., write=True)` | Line-indexed state machine (no AST re-serialization); `hashlib.sha256` anchors; CAS check on `expected_status_raw`. |
| `cluster.py` | Partition parsed entries into `pre_linked`, `non_open`, and un-triaged `open` entries; deterministically group `open` entries by normalized `(component, artifact)` and token-Jaccard / n-gram similarity; tag version recency against `min_version_for_active`. | No | Pure functions over `list[IncidentEntry]`; stdlib `re`, `difflib` / token sets, semver tuple comparator. |
| `template.py` | Parse GitHub Issue Forms YAML (`.github/ISSUE_TEMPLATE/*.yml`) using a zero-dependency subset parser and render a section scaffold; fall back cleanly to a standard bug-report template when absent or unrecognized. | No | Indentation-aware YAML-subset parser scoped to GitHub Issue Form keys (`name`, `labels`, `body[]`). |
| `pii.py` | Fail-closed scanner combining profile `pii_patterns` (literal/regex) with built-in home-path (`/(home\|Users)/[^/\s]+`), private-key, token, and email/IP heuristics. Returns structured findings with line/col and redacted snippets. | No | Compiled regex registry; returns non-empty findings list → non-zero CLI exit code. |
| `github.py` | Thin `subprocess.run(["gh", ...])` wrapper behind an injectable `GhRunner` protocol. Handles fork-mirror listing (`check_fork_mirrors`), upstream issue create/comment (`CREATE_NEW`, `ADD_EVIDENCE`), idempotent fork mirror create/update, and orchestrates `execute`. | Only `execute(..., write=True)` | `subprocess.run(..., shell=False, input=body, capture_output=True, text=True)` with `--body-file -`. |
| `cli.py` | Entrypoint (`incedental --config <profile.json> <subcommand>`), argument parsing, structured JSON stdout, human-readable stderr diagnostics, deterministic exit codes (`0` ok, `1` runtime/CLI error, `2` validation/PII gate failure). | Delegates to `parser`/`github` only with `--write` | `argparse` subparsers + thin dispatch to module APIs. |
| `skills/incident-triage/SKILL.md` | Portable 5-stage AI agent workflow orchestrating CLI calls, parallel read-only codebase verification at `base_ref`, upstream duplicate search, operator batch-approval table, and Stage 5 `--write` invocation. | Delegates exclusively to `incedental ... --write` | Markdown skill instructions + exact CLI invocation recipes. |

## Recommended Project Structure

```text
incedental/
├── docs/
│   └── SPEC.md                        # Design & requirements specification
├── src/
│   └── incedental/
│       ├── __init__.py                # Package version & public API exports
│       ├── __main__.py                # Enables `python -m incedental`
│       ├── models.py                  # Shared frozen dataclasses & JSON schema codecs
│       ├── config.py                  # Profile schema, path expansion, validation
│       ├── parser.py                  # Lossless markdown parser + atomic Status: updater
│       ├── cluster.py                 # Pre-linked split + deterministic clustering
│       ├── template.py                # GitHub Issue Form YAML subset parser + fallback
│       ├── pii.py                     # Fail-closed PII & private-path scanner
│       ├── github.py                  # `gh` subprocess wrapper, mirror check, executor
│       └── cli.py                     # Argparse entrypoint & subcommand dispatch
├── tests/
│   ├── fixtures/                      # Synthetic logs, YAML templates, mock gh JSON
│   ├── test_config.py                 # Profile validation + error paths
│   ├── test_parser.py                 # Edge cases, fenced blocks, round-trip byte preservation
│   ├── test_cluster.py                # Pre-linked separation, grouping, version hints
│   ├── test_template.py               # GitHub Issue Form parsing + fallback
│   ├── test_pii.py                    # Must-trip AND must-pass negative controls
│   ├── test_github.py                 # Fake GhRunner tests: idempotency, dry-run, partial failure
│   └── test_cli.py                    # End-to-end subcommand JSON contracts & exit codes
├── skills/
│   └── incident-triage/
│       └── SKILL.md                   # Portable 5-stage agent skill
├── profiles/
│   └── gsd-core.example.json          # Example profile for open-gsd/gsd-core
└── pyproject.toml                     # Python >=3.15, uv, ruff, mypy --strict, pytest
```

### Structure Rationale

- **Adding `models.py` (beyond `SPEC.md`'s 7-file sketch):** `parser`, `cluster`, `pii`, `github`, and `cli` all exchange structured records (`IncidentEntry`, `Cluster`, `ExecutionPlan`). Centralizing frozen dataclasses and JSON codecs in `models.py` eliminates circular imports, enforces `mypy --strict` across module boundaries, and keeps every CLI JSON schema inspectable in one file.
- **Adding `__main__.py`:** `SPEC.md` specifies invocation as both `incedental ...` and `python -m incedental ...`. A 4-line `__main__.py` calling `sys.exit(main())` satisfies this cleanly.
- **Co-locating parser and atomic updater in `parser.py`:** The atomic updater depends directly on the parser's exact line indexing and `Status:` line grammar. Keeping them in one module prevents grammar drift between reading and writing.
- **Flat `src/incedental/` layout:** With 8 cohesive modules and zero runtime dependencies, nested subpackages would add indirection without clarity.

## JSON Data Contracts (CLI ↔ 5-Stage Skill)

Every CLI subcommand emits a single JSON object to `stdout` containing `"schema_version": 1` (and logs diagnostics/progress only to `stderr`) so the agent skill can parse outputs deterministically without scraping prose.

### 1. `parse` Output (`incedental --config <p> parse`)

```json
{
  "schema_version": 1,
  "log_path": "/home/user/.config/agents/gsd-manual-fix-incidents.md",
  "entry_count": 202,
  "entries": [
    {
      "anchor": "2026-11-30:8f3c2a1b",
      "date": "2026-11-30",
      "heading": "2026-11-30 — DevFlow — .planning/STATE.md (state.update drops last_activity_desc)",
      "heading_line": 2012,
      "status_line_index": 2013,
      "status_raw": "upstreamed (https://github.com/open-gsd/gsd-core/issues/6922)",
      "status_kind": "upstreamed",
      "version_raw": "{\"packageName\":\"@opengsd/gsd-core\",\"version\":\"1.24.0\"}",
      "version_norm": "1.24.0",
      "fields": {
        "component": "/gsd-extract-learnings 54.1, step update_state: `gsd-tools.cjs query state.update \"Last Activity\" 2026-11-30`",
        "artifact": ".planning/STATE.md in devflow (main checkout, workspace/denniyahh)",
        "summary": "the verb removed the frontmatter key `last_activity_desc`...",
        "evidence": "`git diff .planning/STATE.md` before the fix...",
        "recurrence": "seen before (2026-11-30 entry...)"
      },
      "inline_urls": ["https://github.com/open-gsd/gsd-core/issues/6922"],
      "upstream_refs": [6922]
    }
  ]
}
```

- **Anchor stability:** `f"{date}:{sha256(normalized_heading)[:8]}"` (with `-2`, `-3` collision suffix if identical headings occur on the same date). Survives line-number shifts caused by appending new entries.
- **`status_kind` enum:** `"open" | "triaged" | "upstreamed" | "bypassed" | "wont-fix" | "fixed" | "other"`. Parsed from the leading token before any parenthetical note.
- **`upstream_refs`:** Extracted from both full URLs (`https://github.com/<upstream_repo>/issues/<N>` including `#issuecomment-...` fragments) and shorthand `<upstream_repo>#<N>` anywhere in `Status:` or body fields.

### 2. `cluster` Output (`incedental --config <p> cluster`)

```json
{
  "schema_version": 1,
  "total_entries": 202,
  "counts": {
    "pre_linked": 48,
    "non_open": 12,
    "open_unlinked": 142,
    "clusters": 31
  },
  "pre_linked": [
    {
      "anchor": "2026-12-03:a1b2c3d4",
      "status_kind": "bypassed",
      "upstream_refs": [6922]
    }
  ],
  "clusters": [
    {
      "cluster_id": "C-001",
      "component_key": "state.begin-phase",
      "artifact_key": ".planning/STATE.md",
      "entry_anchors": ["2026-09-15:11aa22bb", "2026-09-23:33cc44dd"],
      "entry_count": 2,
      "date_range": ["2026-09-15", "2026-09-23"],
      "newest_version": "1.14.0",
      "below_min_version": true,
      "priority_hint": "check-fixed-on-base-first",
      "representative_summary": "focusPattern matches only up to the first newline...",
      "evidence_snippets": ["git diff showed current_plan: 14 -> 1"]
    }
  ]
}
```

### 3. `render-template` Output (`incedental --config <p> render-template`)

```json
{
  "schema_version": 1,
  "template_source": ".github/ISSUE_TEMPLATE/bug_report.yml",
  "fallback_used": false,
  "default_labels": ["bug", "needs-triage"],
  "sections": [
    {
      "id": "version",
      "type": "input",
      "label": "GSD Version",
      "required": true,
      "options": [],
      "placeholder": "e.g., 1.18.0"
    },
    {
      "id": "description",
      "type": "textarea",
      "label": "What happened?",
      "required": true,
      "options": [],
      "placeholder": "When I ran `/gsd-plan`, the system..."
    }
  ],
  "markdown_scaffold": "### GSD Version\n\n<!-- required -->\n\n### What happened?\n\n<!-- required -->\n"
}
```

### 4. `pii-check` Output (`incedental --config <p> pii-check <file>`)

```json
{
  "schema_version": 1,
  "target": "/path/to/draft-or-plan.json",
  "passed": false,
  "finding_count": 1,
  "findings": [
    {
      "rule_id": "builtin:home-path",
      "pattern_source": "builtin",
      "line": 14,
      "col": 22,
      "redacted_snippet": "...in /home/<REDACTED>/Github/..."
    }
  ]
}
```

- **Exit code:** `0` when `passed == true`, `2` when `passed == false` (fail-closed). Never echoes the raw secret/PII value back to stdout in `redacted_snippet`.

### 5. `check-fork-mirrors` Output (`incedental --config <p> check-fork-mirrors --upstream-numbers 4854,6922,7001`)

```json
{
  "schema_version": 1,
  "fork_repo": "denniyahh/gsd-core",
  "skipped": false,
  "mirrors": {
    "4854": {
      "fork_number": 1,
      "url": "https://github.com/denniyahh/gsd-core/issues/1",
      "state": "OPEN",
      "title": "[Upstream #4854] init plan-phase slug as phase_name"
    }
  },
  "missing": [6922, 7001]
}
```

- When `fork_repo` is `null`/omitted in the profile, returns `"fork_repo": null, "skipped": true, "mirrors": {}, "missing": []` with exit code `0`.

### 6. `apply-status` Input & Output (`incedental --config <p> apply-status --updates <json> [--write]`)

Input file:
```json
{
  "schema_version": 1,
  "updates": [
    {
      "anchor": "2026-12-02:9a8b7c6d",
      "expected_status_raw": "open",
      "new_status": "upstreamed (https://github.com/open-gsd/gsd-core/issues/7102)"
    }
  ]
}
```

Output:
```json
{
  "schema_version": 1,
  "dry_run": true,
  "applied_count": 1,
  "conflicts": [],
  "unified_diff": "--- a/gsd-manual-fix-incidents.md\n+++ b/gsd-manual-fix-incidents.md\n..."
}
```

- **Compare-And-Swap (CAS) guard:** If the current `Status:` line for `anchor` no longer matches `expected_status_raw` (e.g., another session edited the log concurrently), `apply-status` aborts the write and reports the entry under `conflicts[]` with non-zero exit code.

### 7. `execute` Approved Plan Input & Execution Receipt (`incedental --config <p> execute --plan <approved.json> [--write]`)

Input (produced by Stage 4, trimmed to operator-approved clusters in Stage 5):
```json
{
  "schema_version": 1,
  "profile": "gsd-core",
  "clusters": [
    {
      "cluster_id": "C-007",
      "verdict": "new-upstream-bug",
      "evidence_citation": "src/commands/state.js:142 (upstream/next)",
      "upstream_action": "CREATE_NEW",
      "upstream_number": null,
      "draft_title": "state.update drops last_activity_desc frontmatter key",
      "draft_body": "### GSD Version\n1.24.0\n...",
      "fork_action": "CREATE_MIRROR",
      "fork_label_group": "bug",
      "entry_anchors": [
        {"anchor": "2026-12-02:9a8b7c6d", "expected_status_raw": "open"}
      ],
      "target_status_template": "upstreamed ({upstream_url})"
    }
  ]
}
```

- Allowed `verdict` values: `"fixed-on-base" | "not-upstream-defect" | "dup-of-existing-upstream" | "new-upstream-bug" | "new-upstream-enhancement" | "needs-human-repro"`.
- Allowed `upstream_action` values: `"CREATE_NEW" | "ADD_EVIDENCE" | "LINK_ONLY" | "NONE"`.
- Allowed `fork_action` values: `"CREATE_MIRROR" | "UPDATE_MIRROR" | "SKIP"`.
- Output receipt includes `dry_run`, `pii_passed`, per-cluster `results[]` (`upstream_url`, `fork_url`, `status_applied`, `error`), and `summary` counts.

## Architectural Patterns

### Pattern 1: Span-Indexed Lossless Line Patching (No Markdown Re-Serialization)

**What:** Parse the markdown log into structured `IncidentEntry` dataclasses while recording the exact 0-based `status_line_index` and line ending (`\n` vs `\r\n`) of each entry's `Status:` bullet. When updating statuses, splice only the targeted lines in the original `splitlines(keepends=True)` array, write to `tempfile.NamedTemporaryFile(dir=log_path.parent, delete=False)`, call `flush()` + `os.fsync()`, and atomically swap via `os.replace()`.
**When to use:** Always for append-only human/agent-edited markdown logs where untouched prose, double blank lines, and historical formatting must remain byte-for-byte identical.
**Trade-offs:** Slightly more bookkeeping (storing line indices and CAS expectations) in exchange for guaranteed zero-diff preservation on untouched entries and crash-safe atomic writes.

```python
def apply_status_updates(
    log_path: Path,
    updates: list[StatusUpdate],
    *,
    write: bool = False,
) -> ApplyResult:
    raw_bytes = log_path.read_bytes()
    lines = raw_bytes.decode("utf-8").splitlines(keepends=True)
    # 1. Re-parse current file to resolve anchor -> status_line_index
    # 2. Verify expected_status_raw matches current line (CAS guard)
    # 3. Replace only the value portion after `- **<status_label>:** `, preserving original EOL
    # 4. If write=True: write to tempfile in log_path.parent, fsync, os.replace
```

### Pattern 2: Defense-in-Depth Dual-Gate Safety (CLI Enforces What the Skill Advises)

**What:** Treat the AI skill (`SKILL.md`) as an **untrusted orchestrator** for safety invariants. Even though Stage 4 runs `pii-check` and presents an approval table, Stage 5's `execute` subcommand **unconditionally re-runs `pii.scan_plan(plan)`** across every `draft_title` and `draft_body` before invoking any `gh` subprocess, and refuses all mutations unless `--write` is explicitly passed.
**When to use:** Any hybrid LLM + CLI system where an agent constructs payloads that touch public external APIs (public GitHub issues/comments).
**Trade-offs:** Negligible latency (<5 ms for regex scanning) in exchange for eliminating prompt-injection or agent-drift PII leaks.

### Pattern 3: Scoped Stdlib Parser for GitHub Issue Forms YAML

**What:** Implement a narrow, indentation-aware parser in `template.py` supporting the documented GitHub Issue Form YAML subset (`---`, top-level scalars/inline string lists, `body:` sequence of mappings with `type`, `id`, `attributes`, `validations`, and `|` / `>` block scalars), with an explicit fallback to a clean 4-section markdown template (`Environment / Version`, `What happened`, `Expected behavior`, `Steps to reproduce / Evidence`) if the file is missing, is a legacy `.md` template, or fails subset parsing.
**When to use:** When zero runtime dependencies (no `PyYAML`) is a hard constraint and the YAML input conforms to a narrow, well-defined schema.
**Trade-offs:** Does not support arbitrary YAML anchors/aliases/tags — acceptable because GitHub Issue Forms itself rejects most advanced YAML features; fallback prevents blocking triage on unusual repos.

### Pattern 4: Injectable `GhRunner` Protocol with Stdin Body Passing

**What:** Wrap all `gh` CLI calls in `github.py` behind a `Protocol` (`def run(self, args: Sequence[str], *, stdin: str | None = None) -> GhResult`). Pass all issue/comment bodies via `--body-file -` and `subprocess.run(..., input=body, shell=False)` rather than `--body <str>`.
**When to use:** Every external CLI integration that sends arbitrary multi-line markdown text and requires deterministic unit tests.
**Trade-offs:** Avoids OS argument-length limits, shell injection, and leading-hyphen flag parsing bugs; makes 100% of `github.py` unit-testable offline with fake responses.

### Pattern 5: Deterministic Pre-LLM Compression

**What:** Run `parse` and `cluster` purely in Python before any LLM agent reads the log. For `gsd-manual-fix-incidents.md` (257 KB / 202 entries), this eliminates ~50 already-linked entries and compresses ~150 open entries into ~25–40 compact clusters before Stage 2 spawns verification subagents.
**When to use:** Whenever input logs exceed ~20 entries or contain recurrences.
**Trade-offs:** Clustering heuristics (normalized `(component, artifact)` + token similarity) may occasionally over-split or under-split edge cases; Stage 2 verification agents can still note "split cluster" or "merge with C-00X" before Stage 4 drafting.

## Data Flow

### End-to-End Pipeline Flow

```text
[Raw Append-Only Markdown Log] (e.g. gsd-manual-fix-incidents.md, 257 KB)
        │
        ▼ (Stage 1 — Deterministic, 0 LLM tokens)
  incedental cluster  (internally runs parser.parse_log → cluster.cluster_entries)
        │
        ├──▶ pre_linked[] / non_open[]  (excluded from active triage)
        └──▶ clusters[] JSON (normalized component/artifact, newest_version, below_min_version)
                │
                ▼ (Stage 2 — Parallel Read-Only AI Verification Agents)
          git fetch & inspect local_checkout at base_ref (file:line or fixing commit/PR)
                │
                ▼ (Per-cluster verdict: fixed-on-base | not-upstream-defect |
                   dup-of-existing-upstream | new-upstream-bug |
                   new-upstream-enhancement | needs-human-repro)
                │
                ▼ (Stage 3 — Upstream Duplicate Search via gh)
          gh search issues --repo <upstream_repo> (both open AND closed)
                │
                ▼ (Per-cluster upstream_action: CREATE_NEW | ADD_EVIDENCE #N | LINK_ONLY #N | NONE)
                │
                ▼ (Stage 4 — Draft, PII Gate & Fork Mirror Check)
          ├── incedental render-template   → section scaffold from .github/ISSUE_TEMPLATE/*.yml
          ├── incedental pii-check <plan>  → fail-closed scan (exit != 0 blocks presentation)
          └── incedental check-fork-mirrors --upstream-numbers <csv>
                                           → idempotent lookup against fork_repo (--state all)
                │
                ▼
     ╔══════════════════════════════════════════════════════════╗
     ║  Compact Batch Approval Table → Operator Explicit Reply  ║
     ║  (cluster_id | entries | verdict | upstream | fork)      ║
     ╚══════════════════════════╤═══════════════════════════════╝
                                │ (Approved Plan JSON, filtered to approved clusters)
                                ▼ (Stage 5 — Atomic & Idempotent Execution)
          incedental execute --plan <approved.json> --write
                │
                ├── 1. Re-run pii.scan_plan() (hard abort on ANY hit before any network call)
                ├── 2. Upstream GitHub mutation (CREATE_NEW → gh issue create --body-file -;
                │                                ADD_EVIDENCE → gh issue comment --body-file -;
                │                                LINK_ONLY / NONE → no upstream write)
                ├── 3. Optional Fork Mirror (if fork_repo configured):
                │      re-check mirrors → reuse/comment if exists, else gh issue create
                └── 4. Atomic Log Update:
                       parser.apply_status_updates(write=True) → tempfile + fsync + os.replace
                                │
                                ▼
                     [Execution Receipt JSON]
```

### Partial-Failure & Idempotency State Flow

Because Stage 5 performs multi-step external mutations (upstream GitHub → fork GitHub → local log), a failure mid-batch (e.g., network drop after cluster 3 of 5) must never corrupt state or create duplicates on retry:

1. **Per-cluster checkpointing:** `execute` records each completed cluster's `upstream_url` and `fork_url` immediately and flushes `apply_status_updates` for completed clusters (or writes a durable receipt JSON) so already-upsteamed entries transition from `open` to `upstreamed (<url>)` rather than remaining `open`.
2. **Idempotent fork mirroring:** Before creating a fork mirror for upstream `#NNN`, `github.py` checks existing fork issues (`--state all`, matching `upstream_repo#NNN` or full upstream URL in title/body). Re-running `execute` after a partial failure detects the existing fork mirror and links it instead of creating a duplicate.
3. **CAS-protected log writes:** `apply_status_updates` verifies `expected_status_raw` on every target anchor before writing; if a cluster was already updated in a prior partial run, it is cleanly skipped or flagged rather than blindly overwritten.

## Scaling Considerations

| Scale (Log Entries / Fork Issues) | Architecture Adjustments |
|---|---|
| **0–500 entries** (Current: 202 entries, 10 fork issues) | Single-pass in-memory parsing (<20 ms), O(N²) token-similarity clustering within `(component, artifact)` buckets (<10 ms), single `gh issue list --state all --limit 1000` call. |
| **500–5,000 entries** | Still <100 ms in pure Python stdlib; cap Stage 2 parallel verification fan-out (e.g., batches of 10–15 clusters) to respect LLM context/concurrency limits; add `--limit` / `--only-since` filters on `cluster` if needed. |
| **>1,000 fork issues** | `gh issue list --limit 1000` saturates; switch `check_fork_mirrors` to `gh api --paginate repos/{owner}/{repo}/issues?state=all&per_page=100` (still zero Python dependencies). |

### Scaling Priorities

1. **First bottleneck — `gh issue list` default limit (30):** `gh issue list` silently defaults to 30 issues. Without an explicit `--limit 1000` (or `gh api --paginate`), fork-mirror idempotency will silently break as soon as a personal fork passes 30 issues.
2. **Second bottleneck — GitHub Search API rate limits (30 req/min authenticated):** Stage 3 duplicate search should run 1–2 well-crafted `gh search issues` queries per cluster rather than per raw entry, which is why Stage 1 deterministic clustering is architecturally mandatory.

## Anti-Patterns

### Anti-Pattern 1: Re-Serializing the Markdown Log from Parsed Objects

**What people do:** Parse markdown entries into dataclasses, mutate `entry.status`, and regenerate the whole file with a template string.
**Why it's wrong:** Destroys header prose, example code blocks, double blank lines (observed at line 2032 of `gsd-manual-fix-incidents.md`), custom indentation, and trailing newlines — violating lossless byte-for-byte preservation and creating noisy diffs.
**Do this instead:** Retain `status_line_index` during parsing and patch only the targeted `Status:` lines in the original raw line array via `tempfile` + `os.replace`.

### Anti-Pattern 2: Naive `^## ` Heading Splitting Without Fenced-Code-Block Tracking

**What people do:** Split the log file on `re.MULTILINE` `^## ` headings.
**Why it's wrong:** Real incident logs (including `gsd-manual-fix-incidents.md` lines 11–21) embed an entry template inside a fenced ```` ```markdown ```` block at the top of the file. Naive splitting parses the template itself as a bogus `YYYY-MM-DD` entry.
**Do this instead:** Track fenced code block state (` ``` ` / `~~~`) line-by-line in the parser state machine and ignore any `## ` headings while inside a fence.

### Anti-Pattern 3: Relying on `SKILL.md` Instructions Alone for Safety Gates

**What people do:** Tell the AI agent "always run `pii-check` before calling `execute` and never post without approval" and omit the check inside `execute`.
**Why it's wrong:** Prompt instructions are advisory and vulnerable to context compaction or prompt injection from untrusted log text.
**Do this instead:** Enforce dry-run by default (`--write` required) and unconditionally re-run `pii.scan_plan()` inside `execute` before spawning any `gh` subprocess.

### Anti-Pattern 4: Passing Markdown Bodies via `--body <arg>` or `shell=True`

**What people do:** Build a shell command string or pass multi-line markdown drafts via `--body` CLI argument.
**Why it's wrong:** Breaks on backticks, quotes, `$()` expansion, leading hyphens (`--`), or OS `ARG_MAX` limits, and introduces command-injection risk from log content.
**Do this instead:** Always call `subprocess.run(["gh", "issue", "create", "--repo", repo, "--title", title, "--body-file", "-"], input=body, text=True, shell=False)`.

### Anti-Pattern 5: Treating `Status:` as a Single Word Without Parenthetical Notes

**What people do:** Match `Status: open` with exact equality (`status == "open"`).
**Why it's wrong:** Real logs contain `open (recurrence; same as ...)`, `bypassed (upstream https://...)`, `wont-fix (not a GSD defect: ...)`, and `upstreamed (https://...#issuecomment-...)`. Exact matching silently drops entries from clustering or misclassifies pre-linked items.
**Do this instead:** Extract `status_kind` from the leading token (`re.match(r"^([a-zA-Z0-9_-]+)", status_raw)`) AND scan both `status_raw` and body fields for `upstream_repo` URLs / `#NNN` references.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---|---|---|
| GitHub (`upstream_repo`, `fork_repo`) | `gh` CLI subprocess (`subprocess.run(..., shell=False)`) | Uses existing `gh auth` credentials; pass `--json` for structured reads, `--body-file -` for writes, `--limit 1000` (or `gh api --paginate`) for mirror scans. |
| Local Git Checkout (`local_checkout`) | Read-only `git` commands in Stage 2 (`git fetch`, `git show <base_ref>:<path>`, `git log <base_ref>`) + local file read of `issue_template` in `template.py` | Never mutate the user's working tree or check out branches in `local_checkout`; inspect `base_ref` read-only (`git show` / `git grep <pattern> <base_ref>`). |
| Local Filesystem (`log_path`, `profile.json`) | `pathlib.Path` with `expanduser()`; atomic writes via `tempfile.NamedTemporaryFile(dir=parent)` + `os.fsync` + `os.replace` | `dir=log_path.parent` is mandatory so `os.replace` stays on the same filesystem (avoids `EXDEV` cross-device link errors on Fedora Kinoite where `/tmp` is tmpfs). |

### Internal Boundaries

| Boundary | Communication | Notes |
|---|---|---|
| `cli.py` ↔ Domain Modules | Direct Python function calls returning typed `models.py` dataclasses | `cli.py` handles `argparse`, JSON serialization, and exit codes; domain modules never call `sys.exit()` or `print()`. |
| `parser.py` ↔ `cluster.py` | `list[IncidentEntry]` (frozen dataclasses) | `cluster.py` never reads files from disk; pure transformation makes clustering trivially testable. |
| `pii.py` ↔ `github.py` (`execute`) | `pii.scan_texts()` called unconditionally inside `execute` | Hard security boundary: `github.py` refuses to invoke `gh` if `pii` returns any finding. |
| `github.py` ↔ `parser.py` | `execute` calls `parser.apply_status_updates()` after GitHub mutations | Single atomic write path; no duplicate markdown-editing logic in `github.py`. |
| `SKILL.md` ↔ `incedental` CLI | Subprocess invocation + versioned JSON (`schema_version: 1`) | Portable across any agent harness (Claude Code, Antigravity, Codex, etc.) that can run shell commands. |

## Suggested Build Order & Roadmap Implications

### Module Dependency Graph

```text
Phase 1: Scaffold + Models + Config
   pyproject.toml ──▶ models.py ──▶ config.py
                                        │
        ┌───────────────────────────────┼───────────────────────────────┐
        ▼                               ▼                               ▼
Phase 2: Parser & Atomic Updater   Phase 4a: Template Parser       Phase 4b: PII Guard
   parser.py (parse + apply)          template.py                     pii.py
        │                               │                               │
        ▼                               │                               │
Phase 3: Deterministic Clustering       │                               │
   cluster.py                           │                               │
        │                               │                               │
        └───────────────────────────────┴───────────────────────────────┘
                                        │
                                        ▼
                       Phase 5: GitHub Wrapper & Full CLI
                          github.py (GhRunner, mirrors, execute) + cli.py
                                        │
                                        ▼
                       Phase 6: Portable Skill & Real-Log Dry-Run
                          skills/incident-triage/SKILL.md + profiles/gsd-core.example.json
```

### Recommended Phase Ordering

1. **Phase 1 — Project Scaffold, Shared Models & Profile Config (`pyproject.toml`, `models.py`, `config.py`):** Establish Python `>=3.15` + `uv` + `ruff` + `mypy --strict` + `pytest` foundation and validated profile loading first so every subsequent module builds on typed dataclasses and strict CI gates.
2. **Phase 2 — Lossless Markdown Parser & Atomic `Status:` Updater (`parser.py`):** Highest domain complexity (fenced code blocks, parenthetical statuses, JSON/plain/unknown versions, multi-line fields, CAS-guarded `tempfile` + `os.replace` writes). Building and testing this early against anonymized real-world fixtures from `gsd-manual-fix-incidents.md` de-risks the entire pipeline.
3. **Phase 3 — Deterministic Intra-Log Deduplication & Clustering (`cluster.py`):** Depends only on `models.py` and `parser.py` output. Pure functions separating pre-linked entries from un-triaged `open` entries and grouping by `(component, artifact)` + text similarity + `min_version_for_active` hints.
4. **Phase 4 — Issue Template Renderer & Fail-Closed PII Guard (`template.py`, `pii.py`):** Independent of `cluster.py` (can even be developed in parallel after Phase 1). Must include negative-control tests (must-trip and must-pass) for PII and real `bug_report.yml` parsing + fallback tests.
5. **Phase 5 — `gh` CLI Wrapper, Executor & Unified CLI (`github.py`, `cli.py`):** Integrates `config`, `parser`, `cluster`, `template`, and `pii` behind all 7 subcommands (`parse`, `cluster`, `render-template`, `pii-check`, `check-fork-mirrors`, `apply-status`, `execute`). Enforces dry-run default, dual-gate PII re-check, `--body-file -`, and idempotent fork mirrors.
6. **Phase 6 — Portable 5-Stage Agent Skill, Example Profile & Real-World Dry-Run (`skills/incident-triage/SKILL.md`, `profiles/gsd-core.example.json`):** Wires the 5-stage workflow to the finalized CLI JSON contracts and validates end-to-end with a read-only dry-run against `~/.config/agents/gsd-manual-fix-incidents.md` confirming detection of existing `denniyahh/gsd-core` `#1`–`#10` mirrors.

## Sources

- [docs/SPEC.md](file:///var/home/denniyahh/Github/incedental/docs/SPEC.md) — Core requirements, profile schema, CLI subcommands, 5-stage skill workflow, and planned repo layout.
- [.planning/PROJECT.md](file:///var/home/denniyahh/Github/incedental/.planning/PROJECT.md) — Constraints (Python `>=3.15`, `uv`, zero runtime dependencies, `mypy --strict`, fail-closed safety).
- Direct structural inspection of `/home/denniyahh/.config/agents/gsd-manual-fix-incidents.md` (lines 1–120, 2000–2071) — Verified fenced template code block, multi-line fields, JSON version strings, parenthetical statuses, `#issuecomment-` URLs, and double blank lines.
- Direct structural inspection of `/home/denniyahh/Github/gsd-core/.github/ISSUE_TEMPLATE/bug_report.yml` (lines 1–120) — Verified GitHub Issue Form YAML subset (`---`, `body[]`, `markdown`/`checkboxes`/`input`/`dropdown`/`textarea`, `validations.required`, block scalars).

---
*Architecture research for: Incedental (Hybrid Deterministic CLI + AI Agent Skill)*
*Researched: 2026-12-04*
