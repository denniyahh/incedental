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
   - Read every page of open and closed fork issues before creating. Reuse a unique match, report competing matches, and stop if the listing fails or is incomplete.
   - If `fork_repo` is omitted from the profile, skip mirroring cleanly (supports projects owned directly without a fork).

### Non-Functional & Safety Requirements
- **Zero external runtime dependencies**: Python 3 stdlib only (`pathlib`, `dataclasses`, `json`, `re`, `subprocess`, `tempfile`, `os`, `hashlib`), delegating GitHub API operations to the authenticated `gh` CLI.
- **Code quality**: Type hints on all public functions/methods, `ruff check` + `ruff format`, `mypy --strict`, and `pytest` unit/integration tests (with negative controls for PII checks, parser edge cases, and atomic writes).
- **Dry-run by default**: No GitHub mutation (`gh issue create`/`comment`) or log write occurs without `--write` after explicit operator approval.
- **Per-cluster batch approval gate**: Operator reviews a compact table (`cluster_id | entries | verdict | upstream_action | fork_action`) and can approve all or selectively (`approve 1,3,5; skip 2`).
- **Deterministic PII & leak guard**. Scan upstream drafts, evidence comments and fork mirror payloads before presentation and again before execution. Use configured `pii_patterns` and built-in private-path and secret rules. Any finding blocks execution.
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
| `pii-check <file>` | Scan the payload-only draft against `pii_patterns` and built-in private-path and secret rules. Findings produce exit `2`. | No |
| `check-fork-mirrors --upstream-numbers <csv>` | Report unique matches, confirmed absences and competing fork mirrors from every issue page and state. | No |
| `apply-status --updates <json> [--write]` | Atomically update targeted `Status:` lines in `log_path` (dry-run diff by default). | Only with `--write` |
| `execute --plan <approved-plan.json> [--write]` | Validate the local approval and scan its outbound payloads. Preview by default. Apply approved effects and checkpoint each successful cluster with `--write`. | Only with `--write` |

`check-fork-mirrors` takes one or more comma-separated ASCII decimal issue numbers in the range `1` through `9223372036854775807`. It trims whitespace and keeps the first appearance of each numeric ID. A standalone `Upstream: <canonical issue URL>` line in Markdown prose is authoritative even when the issue mentions other targets. Malformed or conflicting declarations in prose make the inventory indeterminate and prevent a new mirror from being created. Without a declaration, the matcher accepts a canonical upstream issue URL or a bounded `owner/repo#NNN` reference in the title or body prose, with case-insensitive repository identity. A legacy title starting with `[Upstream #NNN]` counts in the absence of a qualified issue reference. The matcher skips fenced code and excludes pull request records.

The JSON report carries `schema_version: 1`, `fork_repo`, `skipped`, `mirrors`, `missing` and `ambiguous`. `mirrors` maps upstream IDs to `fork_number`, `url` and `state` (`OPEN` or `CLOSED`). `missing` lists upstream IDs with a verified absence. `ambiguous` maps upstream IDs to candidate URLs in ascending fork issue number. Each collection follows the first-request order. Without a configured fork, the report has `skipped: true`, `fork_repo: null` and empty collections. An incomplete or failed lookup has empty mappings, `missing: null`, a fixed `reason`, and exit `1`. Ambiguity or invalid CSV returns exit `2`. A successful report returns exit `0`. Missing required CLI arguments return exit `1`.

---

## 5. Five-Stage Agent Skill Workflow (`incident-triage`)

Shipped in `skills/incident-triage/SKILL.md` (installable/symlinkable into `~/.gemini/config/skills/` or `~/.agents/skills/`). The installed skill includes the version 1 approval contract.

1. **Stage 1 — Parse and cluster.** Run `parse` and `cluster` with the selected profile. Reuse the emitted cluster IDs and join their anchors to the parsed raw statuses.
2. **Stage 2 — Verify the pinned revision.** Confirm `base_ref` against the configured upstream and inspect the verified commit from a disposable checkout. Keep the operator checkout unchanged. Every verdict must cite `file:line` or a fixing commit/PR.
3. **Stage 3 — Search for upstream duplicates.** Run bounded, structured open and closed searches against `upstream_repo` with `gh search issues`. Pass one screened keyword as the sole query argument each time. Hold incomplete or saturated results. Select `CREATE_NEW`, `ADD_EVIDENCE (#NNN)` for materially new evidence, or `LINK_ONLY (#NNN)` based on the verified result.
4. **Stage 4 — Draft, screen, and select the batch.** Render `issue_template` with a private profile copy pointing at the pinned checkout, and inspect the structured fallback status. Allocate operation IDs before review and include each marker in its payload. Prepare a JSON draft with the outbound destinations, known issue numbers, titles, bodies, evidence, labels and fork templates. Keep the private log path and local approval metadata in the approval envelope. Run `incedental --config <profile> pii-check <payload-only.json>` before presenting the exact reviewed payloads and approval table. Check mirrors for known upstream numbers and surface incomplete or competing results. Present each cluster's entries, verdict, proposed actions and any unresolved upstream URL to the operator for one explicit batch selection.
5. **Stage 5 — Preview, authorize, and checkpoint.** Materialize the local approval with only the selected clusters, in approved order, using the same reviewed payloads, targets, anchors and exact status expectations. With no selection, stop before sealing. Seal as described below. Preview with `incedental --config <profile> execute --plan <approved-plan.json>` and require a successful dry-run receipt. Use the same approval with `--write` after separate explicit authorization. Obtain renewed approval if a bound field changes. Preserve the original approval and recovery state for retries.

### Version 1 approval producer contract

The UTF-8 JSON root has `schema_version` (integer `1`), `approval_id`, `approval_digest`, `profile`, `upstream_repo`, `fork_repo`, `log_path`, `status_label` and `clusters`. Use a fresh opaque 32-character lowercase hexadecimal approval ID for each newly authorized document. `profile` is the configured profile name, and repository strings match that profile exactly. Use `null` for an unconfigured `fork_repo`. `log_path` is the canonical absolute path of the existing regular log file, equivalent to `Path(profile_log_path).resolve(strict=True)` after profile path expansion. The approval document is local and may contain this private path. `execute` preflights outbound strings and resolved substitutions and rejects both the expanded profile path and its canonical target in an outgoing payload.

Copy the exact decoded `profile.fields.status` string into the required `status_label` field before sealing, including when the configured label is `Status`. The executor compares it with the loaded profile before preview or write. For an older envelope without the field or a changed label, review the selected status lines again, obtain new operator approval, and reseal the document with a fresh approval ID.

Each cluster has a unique nonempty `cluster_id`, an `upstream_action`, an `upstream_number`, a `fork_action`, a nonempty ordered `entry_anchors` array and `target_status_template` set to `upstreamed ({upstream_url})`. Each `entry_anchors` object contains `anchor` and `expected_status_raw`. Copy both from `parse`, including spelling, whitespace and any status notes. Anchors cannot overlap across clusters. Unrelated appended entries are allowed while the approved anchors and expected statuses still match.

| Upstream action | `upstream_number` | Additional required fields and rules |
|---|---|---|
| `CREATE_NEW` | `null` | `draft_title`, `draft_body`, `upstream_operation_id`. `draft_labels` is an optional ordered array of exact label strings. |
| `ADD_EVIDENCE` | Positive issue ID | `evidence_body`, with nonempty text before its marker, and `upstream_operation_id`. A fresh post requires an open verified issue. |
| `LINK_ONLY` | Positive issue ID | No additional fields. An open or closed verified issue is accepted. |

Known issue IDs must be JSON integers from `1` through `9223372036854775807`. For each potential post, allocate a distinct 32-character lowercase hexadecimal operation ID. Put `<!-- incedental-op:ID -->` on one standalone line in its body, substituting the exact ID. Each body has exactly one operation marker. Keep the marker and all literal content in the reviewed payload and seal them with the rest of the approval. Reject duplicate or unknown JSON keys and nonfinite numbers when producing the local document.

The executor checks the encoded `gh` arguments for the whole batch before posting. It accounts for the serialized labels, environment and process argument limits. Body content is sent on standard input.

`fork_action: SKIP` omits fork-specific fields. `fork_action: ENSURE_MIRROR` requires a configured `fork_repo`, `fork_label_group`, `fork_labels`, `fork_title`, `fork_body_template` and `fork_operation_id`. Use an existing profile label group. Form the exact ordered `fork_labels` by concatenating the configured `default` labels and then the selected group, including the group once when it is `default`, and deduplicate by first appearance. The fork labels must exist before a possible create. The executor does not add labels to the repository or edit a reused mirror.

In `fork_body_template`, include the exact standalone line `Upstream: {upstream_url}` once and an `Incident dates: ` line listing distinct parsed ISO dates in `entry_anchors` order, separated by comma and space. Include the standalone fork marker. The only substitution is a canonical GitHub issue URL verified for the approved upstream repository. All other approved text is literal. The historical `CREATE_MIRROR` example maps to `ENSURE_MIRROR` when a complete lookup finds zero matches. The historical `UPDATE_MIRROR` example maps to `ENSURE_MIRROR` when a unique match can be reused. Both cases use `ENSURE_MIRROR` in approvals.

After applying the operator's selection, compute `approval_digest` over every root field except `approval_digest` itself. Sort object keys and preserve array order. Use lowercase SHA-256 hex of the canonical UTF-8 JSON bytes. In Python, the recipe is:

```python
import hashlib
import json

unsigned = {key: value for key, value in approval.items() if key != "approval_digest"}
canonical = json.dumps(
    unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
).encode("utf-8")
approval["approval_digest"] = hashlib.sha256(canonical).hexdigest()
```

The digest detects changes to the local document. The operator's explicit approval authorizes its use with `--write`. The [synthetic producer fixture](../tests/fixtures/approved-plan.json) uses `@log_path@`, `@entry_N@` and `@approval_digest@` as test values. Replace the path and anchors with the canonical log path and parsed anchors, then compute the digest. The [offline producer test](../tests/test_execute_fork.py) exercises the fixture through both CLI entry points.

### Execution receipt and retry

`execute` returns exit `0` on a successful preview or write. An unreadable approval or CLI usage failure returns exit `1`. A rejected approval, preflight failure or execution failure returns exit `2`. When execution can report per-cluster results, stdout is a single JSON object with `schema_version`, `dry_run`, `pii_passed`, `results`, `summary` and an optional `error` with `stage`, `reason` and optional `field`. A failure before the approval loads can report only on stderr. Diagnostics omit raw remote output and outbound payloads.

Results follow approved cluster order. Each row has `cluster_id`, `action`, `fork_action`, `safe_url`, `planned_status`, `stage` and `outcome`. `safe_url` is a verified upstream issue URL or `null`. `planned_status` contains the literal `{upstream_url}` while a new upstream issue is unassigned. When applicable, a row also has `upstream_state` (`open` or `closed`), `operation_id`, `effect_url` for a verified upstream create or comment, and a fixed failure `reason`.

`fork_disposition` is `skip`, `create`, `reuse` or `pending_upstream_identity` when the decision is available. `pending_upstream_identity` is used only for a new upstream issue whose identity has yet to be assigned. `fork_url` appears when a mirror is known. If the same upstream issue is covered by an earlier planned fork create, the later preview reports `reuse` with `fork_source_cluster_id` until the mirror URL is known. `fork_operation_id` identifies the approved mirror operation. Ambiguous rows include `fork_candidates`, with canonical URLs sorted by fork issue number, and block the batch before any post when detected in preflight.

Successful preview rows have outcome `planned` and produce no lock, journal, remote post or log write. Actual outcomes counted in `summary` are `completed`, `partially_applied`, `failed` and `unattempted`. The executor stops on the first failure. When a later remote effect is unresolved, a retry still verifies the local status of earlier reconciled checkpoints before reporting completion. If local verification fails after a confirmed upstream or fork post, the row reports `partially_applied` with the confirmed URL and the failure reason. Checkpointing uses the expected raw status for each selected anchor and changes only those status lines. Preflight checks the projected log size after each checkpoint in approval order. It reserves space for the largest supported issue number when a URL is unassigned. A replacement can be at most the 64 MiB log read limit. The per-log lock serializes local executions. When the journal or log advances during a failed preliminary local or GitHub read check, the writer revalidates under that lock. Other actors can change GitHub state between API calls.

The private recovery journal beside the log binds the approval digest to ordered checkpoints, pending post intents and verified remote results. Retry with the identical approval. The executor revalidates recorded results and checks for the exact marker before proceeding with any unconfirmed effect. A pending fork create also requires the expected upstream URL line on the marked mirror. A write retry saves each recovered identity under the lock as soon as it verifies it. Preview can verify identities and leaves the journal untouched. If the result stays unresolved, inspect the intended repository or issue using the operation ID in the receipt. Keep the original approval and journal while resolving absent, competing or unreadable proof. An unresolved intent never authorizes a repeat post.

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
