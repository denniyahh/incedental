# Project Research Summary

**Project:** Incedental
**Domain:** Reporter-side incident-log triage, verification, PII guarding, and GitHub issue/fork-mirror automation (hybrid zero-dependency Python CLI + portable AI agent skill)
**Researched:** 2026-12-04
**Confidence:** HIGH

## Executive Summary

Incedental occupies a distinct **reporter-side (outbound)** niche compared to existing maintainer-side GitHub triage bots: it converts noisy, append-only local incident logs into codebase-verified, deduplicated, PII-free upstream GitHub issues and idempotent personal-fork mirrors *before* any text touches a public repository. Experts build hybrid LLM + automation tools of this class with a strict two-tier boundary — deterministic local tooling owns parsing, clustering, security gating, and every filesystem or API mutation, while an AI agent handles only semantic judgment (verifying bugs against a fresh `base_ref` checkout, evaluating upstream duplicates, and drafting prose).

The recommended approach is a **zero-external-runtime-dependency Python `>=3.15` stdlib CLI** (`incedental`) managed with `uv` + `uv_build`, delegating all GitHub auth and API transport to the operator's authenticated `gh` CLI via `subprocess.run(..., shell=False)` with `--body-file -` stdin piping, paired with a portable 5-stage AI agent skill (`skills/incident-triage/SKILL.md`) communicating over versioned (`schema_version: 1`) JSON contracts. Development quality gates (`ruff`, `mypy --strict`, `pytest`) live strictly in PEP 735 `[dependency-groups] dev` so `[project.dependencies]` stays empty.

The primary risks are (1) **public PII/private-path leaks** via unredacted home paths, dash-encoded session slugs (`-var-home-<user>-...`), tokens, or unscanned issue titles/fork bodies; (2) **silent corruption of append-only incident logs** from naive markdown splitting (fenced templates, missing `Status:` lines), cross-device `EXDEV` atomic write failures on tmpfs `/tmp` (Fedora Kinoite), or symlink clobbering; and (3) **duplicate or broken GitHub mutations** from `gh` CLI defaults (`--limit 30` truncation, `--state all` invalid on `gh search issues`) and non-idempotent mid-batch failures. All three are mitigated structurally by dual-gate fail-closed PII scanning (Stage 4 + unconditionally inside Stage 5 `execute`), span-indexed CAS-guarded atomic line patching in `target.parent`, explicit `gh` pagination/stdin flags, and per-cluster checkpointing with dry-run by default.

## Key Findings

### Recommended Stack

Incedental requires zero external runtime libraries (`[project.dependencies] = []`), relying exclusively on Python `>=3.15` stdlib modules and the host's authenticated `gh` CLI. See [STACK.md](file:///var/home/denniyahh/Github/incedental/.planning/research/STACK.md) for full stdlib module mappings and verified `gh` command patterns.

**Core technologies:**
- **Python `>=3.15` (`3.15.2` verified locally):** Sole runtime; stdlib (`argparse`, `dataclasses`, `enum.StrEnum`, `json`, `pathlib`, `re`, `hashlib`, `difflib`, `tempfile`, `os`, `subprocess`) covers every CLI capability with minimal supply-chain surface.
- **`uv` (`0.13.10`) + `uv_build` (`>=0.13,<0.14`):** Fast pure-Python PEP 517 build backend, lockfile manager, and PEP 735 `[dependency-groups] dev` isolation for `ruff>=0.17.4`, `mypy>=2.4.1`, and `pytest>=9.2.0`.
- **GitHub CLI (`gh >=2.106`, `2.106.1` verified locally):** Handles OAuth/SSO/keyring auth and GitHub operations without adding HTTP/API runtime dependencies; invoked strictly with list argv (`shell=False`), `--body-file -`, explicit `--limit 1000` (or `gh api --paginate`), and omitted `--state` on `gh search issues` (since `gh search issues` rejects `--state all`).

### Expected Features

Features separate cleanly into safety/portability table stakes, reporter-side workflow differentiators, and deliberate anti-features that protect maintainer goodwill and the zero-dependency constraint. See [FEATURES.md](file:///var/home/denniyahh/Github/incedental/.planning/research/FEATURES.md) for the full prioritization matrix and competitor comparison.

**Must have (table stakes):**
- **JSON project profiles (`config.py`)** — portable paths, repo slugs, optional `fork_repo`, custom markdown bullet `fields`, `pii_patterns`, and `min_version_for_active`.
- **Lossless markdown log parser (`parse`)** — handles fenced code blocks, parenthetical statuses (`open (recurrence; ...)`, `bypassed (...)`), mixed/backtick-JSON versions, inline `upstream_repo#NNN` URLs, and stable `date + heading hash` anchors.
- **Deterministic intra-log clustering (`cluster`)** — zero-LLM-cost separation of pre-linked entries from un-triaged `open` entries, grouped by normalized `(component, artifact)` + lexical similarity with version-recency hints.
- **Upstream open + closed duplicate search** — queries both open and closed issues/PRs before proposing `CREATE_NEW`.
- **Fail-closed PII & private-path guard (`pii-check`)** — profile patterns + built-in path/secret regexes, verified with must-trip and must-pass negative controls; runs before approval and again inside `execute`.
- **Dry-run by default + `--write` gate + lossless atomic `Status:` updater (`apply-status`)** — surgical line replacement via `tempfile` + `os.fsync` + `os.replace`.
- **GitHub Issue Form template renderer (`render-template`)** — stdlib YAML-subset parser for `.github/ISSUE_TEMPLATE/*.yml` with standard Markdown fallback.

**Should have (competitive differentiators):**
- **Split deterministic CLI + portable 5-stage AI agent skill (`skills/incident-triage/SKILL.md`)** — eliminates LLM hallucination on mechanical steps while keeping token spend low.
- **Codebase-verified 5-verdict classification at `base_ref`** — mandatory `file:line` or fixing-commit citation from a fresh checkout before drafting.
- **Evidence-gated upstream actions (`CREATE_NEW` / `ADD_EVIDENCE` / `LINK_ONLY`)** — prevents noisy `+1` comments on existing upstream issues.
- **Optional idempotent personal-fork mirroring (`fork_repo`, `check-fork-mirrors`)** — cleanly skipped when `fork_repo` is omitted.
- **Single compact per-cluster batch approval gate** — one scannable table with selective approval feeding an immutable `approved-plan.json`.

**Defer (v1.x / v2+):**
- *v1.x:* Profile `init`/`validate` helper, partial-failure resume journal beyond per-cluster checkpointing, expanded secret regex presets, plan-level cluster merge/split overrides.
- *v2+:* Additional forge backends (GitLab `glab`, Jira, Linear), direct GitHub REST/GraphQL client, policy-gated semi-autonomous local status updates.
- *Anti-features (avoid):* Fully autonomous public posting in v1, auto-posting `+1` comments, LLM-driven log rewriting, silent PII auto-redaction, or external runtime dependencies (`PyYAML`, `requests`, embeddings).

### Architecture Approach

Incedental uses a **flat 8-module package layout** under `src/incedental/` (adding `models.py` and `__main__.py` beyond `SPEC.md`'s 7-file sketch to centralize frozen dataclasses/JSON codecs and support `python -m incedental`), enforcing defense-in-depth so the CLI guarantees safety invariants even if the AI skill drifts. See [ARCHITECTURE.md](file:///var/home/denniyahh/Github/incedental/.planning/research/ARCHITECTURE.md) for all 7 `schema_version: 1` JSON contracts and data flows.

**Major components:**
1. `models.py` & `config.py` — Shared `@dataclass(frozen=True, slots=True)` domain types, versioned JSON codecs, and validated profile loader with `~` expansion.
2. `parser.py` — Line-indexed state-machine markdown parser (tracking fenced code blocks, stable anchors, inline URLs) co-located with CAS-guarded atomic `Status:` line patching.
3. `cluster.py` — Pure functions partitioning `pre_linked` / `non_open` / `open` entries, normalizing `(component, artifact)`, sub-clustering via token Jaccard + `SequenceMatcher` + Union-Find, and tagging semver recency.
4. `template.py` — Indentation-aware stdlib YAML-subset parser for GitHub Issue Forms (skipping `type: markdown`, handling `|`/`>` block scalars, `render:` code fences, and checkboxes) with deterministic Markdown fallback.
5. `pii.py` — Layered fail-closed scanner reporting `(field, line, col, rule_id, redacted_snippet)` and exiting `2` on any hit or invalid regex.
6. `github.py` — Thin `subprocess` wrapper behind an injectable `GhRunner` protocol (`check_fork_mirrors`, `CREATE_NEW`/`ADD_EVIDENCE`, idempotent fork mirroring, dual-gate PII pre-flight, and per-cluster checkpointed `execute`).
7. `cli.py` & `__main__.py` — `argparse` dispatch for all 7 subcommands with JSON stdout, stderr diagnostics, and deterministic exit codes (`0` ok, `1` runtime error, `2` validation/PII gate failure).
8. `skills/incident-triage/SKILL.md` — Portable 5-stage workflow orchestrating CLI calls, parallel read-only `base_ref` verification, open+closed upstream search, batch approval, and `--write` execution.

### Critical Pitfalls

See [PITFALLS.md](file:///var/home/denniyahh/Github/incedental/.planning/research/PITFALLS.md) for the complete catalog, negative-control checklist, and recovery playbook.

1. **Naive markdown splitting & real-world log drift** — Splitting on `^## ` parses preamble fenced templates as real `open` entries and breaks on 4-part em-dash headings, missing `Status:` lines, or backtick-wrapped JSON versions. *Avoid via:* line-by-line fenced-code-block state machine, defensive heading/version parsing, and opaque preservation of untouched slices.
2. **Cross-device `EXDEV` atomic write failures & symlink/mode clobbering** — Creating temp files in `/tmp` fails with `EXDEV` on Fedora Kinoite (RAM-backed `tmpfs`) and `os.replace` clobbers dotfile symlinks or resets modes to `0600`. *Avoid via:* `target = log_path.resolve(strict=True)`, `NamedTemporaryFile(dir=target.parent, newline="")`, `os.chmod` mode copy, `os.fsync`, and `os.replace`.
3. **Regex-only YAML parsing breaking on GitHub Issue Form block scalars (`|`)** — Literal `description: |` blocks contain markdown lists and colons that flat regexes misparse as fields/options, and `type: markdown` banners leak as `### None` headings. *Avoid via:* indentation-aware state-machine subset parser that consumes `|`/`>` blocks verbatim, skips `type: markdown`, and falls back cleanly on unsupported YAML.
4. **PII guard bypass via encoded paths, variant OS roots, and unscanned surfaces** — Slash-only `/home/` regexes miss Claude-style dash-encoded slugs (`-var-home-<user>-...`), URL-encoded `%2Fhome%2F<user>`, `/var/home/`, Windows `C:\Users\`, and secret tokens; scanning only `body` leaks private names in `title` or public fork drafts. *Avoid via:* layered built-in + profile regexes scanning *every* outbound field (`title`, `body`, `comment`, fork mirror), verified by must-trip and must-pass negative controls.
5. **`gh` CLI silent truncation (`--limit 30`), substring mirror bugs, and mid-batch non-idempotency** — `gh issue list` truncates at 30 issues, `#1` substring-matches `#10`, `gh search issues --state all` errors out, swallowed 403 rate limits look like "0 duplicates", and updating the log only after a full batch loses progress on mid-batch failure. *Avoid via:* `--limit 1000` (or `gh api --paginate`), digit-boundary regex `(?<!\d)NNN(?!\d)`, omitting `--state` on search, hard-failing on rate limits, `--body-file -` stdin, and per-cluster checkpointing.

## Implications for Roadmap

Based on module dependencies, domain complexity, and pitfall risk, a **6-phase roadmap** is recommended:

### Phase 1: Project Scaffold, Shared Models & Profile Config
**Rationale:** Every downstream module depends on the typed dataclasses (`models.py`), validated profile schema (`config.py`), and strict Python 3.15+ / `uv` / `ruff` / `mypy --strict` / `pytest` quality gates.
**Delivers:** `pyproject.toml`, `uv.lock`, `src/incedental/{__init__,__main__,models,config}.py`, and unit tests for profile validation (`fields` mappings, `~` path expansion, optional `fork_repo: null`, fail-closed invalid `pii_patterns` regex rejection).
**Addresses:** Configurable JSON project profiles, zero-dependency CLI foundation.
**Avoids:** Hardcoding `gsd-core` field names; fail-open invalid regex configs.

### Phase 2: Lossless Markdown Parser & Atomic `Status:` Updater
**Rationale:** Highest domain complexity and foundational data source for both clustering and final log updates; de-risking real-world log edge cases early prevents rework across later phases.
**Delivers:** `src/incedental/parser.py` (`parse_log` + `apply_status_updates` with CAS guard and unified diff) and comprehensive fixtures mirroring `gsd-manual-fix-incidents.md` edge cases + byte-for-byte round-trip and symlink/permission/atomic-write tests.
**Addresses:** Lossless markdown log parser, lossless atomic log status updates, dry-run diff preview.
**Avoids:** Pitfall 1 (fenced `## ` templates, 4-part headings, missing `Status:`, backtick-JSON versions, inline URLs outside `Status:`) and Pitfall 2 (`EXDEV` on `/tmp`, symlink clobbering, CRLF/LF or mode drift).

### Phase 3: Deterministic Intra-Log Deduplication & Clustering
**Rationale:** Pure transformation over Phase 2's `IncidentEntry` list; zero external I/O makes it cleanly isolatable and testable before adding template/PII/GitHub layers.
**Delivers:** `src/incedental/cluster.py` (pre-linked vs non-open vs open partitioning, worktree/phase path & command normalization, `(component, artifact)` bucketing + Jaccard/`SequenceMatcher`/Union-Find sub-clustering, numeric semver `min_version_for_active` tagging).
**Addresses:** Deterministic intra-log deduplication & clustering, version-recency prioritization.
**Avoids:** Pitfall 7 (over-merging unrelated bugs on hot files like `STATE.md`, under-merging worktree/phase variants, lexicographical semver comparison `"1.9.0" > "1.22.0"`).

### Phase 4: Issue Template Renderer & Fail-Closed PII Guard
**Rationale:** Independent of `cluster.py` (depends only on Phase 1) and required before Phase 5's `execute` can enforce dual-gate PII protection and render compliant drafts.
**Delivers:** `src/incedental/template.py` (indentation-aware YAML-subset parser + standard Markdown fallback) and `src/incedental/pii.py` (layered fail-closed scanner with structured redacted findings), plus tests against real `bug_report.yml` structure and must-trip/must-pass PII negative controls.
**Addresses:** Upstream issue template conformance (`render-template`), fail-closed PII & private-path guard (`pii-check`).
**Avoids:** Pitfall 3 (block-scalar `|` misparsing, `type: markdown` leakage) and Pitfall 4 (dash/URL-encoded paths, `/var/home/`, Windows paths, secret tokens, unscanned titles).

### Phase 5: `gh` CLI Wrapper, Plan Executor & Unified CLI
**Rationale:** Integrates all domain modules (`config`, `parser`, `cluster`, `template`, `pii`) behind the 7 CLI subcommands and `GhRunner` protocol, enforcing safety invariants at the execution boundary.
**Delivers:** `src/incedental/github.py` (`GhRunner` protocol, `check_fork_mirrors`, `execute` with dry-run default, unconditional pre-flight PII scan across all outbound fields, `--body-file -`, idempotent fork mirroring, per-cluster checkpointing) and `src/incedental/cli.py`, plus mocked-`GhRunner` integration tests (zero live network calls).
**Addresses:** Upstream/fork `gh` operations (`check-fork-mirrors`, `execute`), dry-run by default with `--write` gate, full 7-subcommand JSON CLI contract.
**Avoids:** Pitfall 5 (`--limit 30` truncation, `#1` vs `#10` false mirror matches, `--body` argv hazards, swallowed rate limits) and Pitfall 6 (non-idempotent mid-batch partial failures).

### Phase 6: Portable 5-Stage Agent Skill, Example Profile & Real-Log Dry-Run
**Rationale:** Stabilizing CLI JSON contracts in Phases 1–5 first prevents churn in `SKILL.md`; final phase wires the 5-stage workflow and proves end-to-end safety on the real 202-entry `gsd-core` incident log.
**Delivers:** `skills/incident-triage/SKILL.md`, `profiles/gsd-core.example.json`, and a verified read-only dry-run against `~/.config/agents/gsd-manual-fix-incidents.md` confirming accurate clustering and detection of existing `denniyahh/gsd-core` `#1`–`#10` mirrors with zero mutations.
**Addresses:** Portable 5-stage agent skill, codebase-verified 5-verdict workflow, compact batch-approval table, real-world validation.
**Avoids:** Pitfall 8 (stale local checkout verification, uncited verdicts, noisy `ADD_EVIDENCE` comments, approval-gate plan drift).

### Phase Ordering Rationale

- **Dependency-driven spine:** `config`/`models` (P1) → `parser` (P2) → `cluster` (P3) → `github`/`cli` (P5) → `SKILL.md` (P6), with `template` + `pii` (P4) slotting cleanly before `execute` (P5) and independent of P2/P3.
- **Risk-first de-risking:** The two highest-risk pure-Python components — lossless markdown parsing/atomic patching (P2) and stdlib YAML/PII safety (P4) — are built and negative-control tested before any `gh` integration (P5) or agent orchestration (P6).
- **Contract stability:** Locking all 7 `schema_version: 1` CLI contracts in P5 ensures `SKILL.md` (P6) references exact, tested commands and JSON fields.

### Research Flags

Phases likely needing deeper research/design validation during planning:
- **Phase 2 (Parser & Atomic Updater):** Needs explicit design sign-off on the missing-`Status:` line policy (insert after heading vs refuse) and verification of all historical entry variants in `gsd-manual-fix-incidents.md`.
- **Phase 3 (Deterministic Clustering):** Needs empirical tuning of normalization rules and Jaccard/`SequenceMatcher` sub-clustering thresholds against hot shared artifacts (`.planning/STATE.md`, `.planning/ROADMAP.md`) so distinct bugs stay separate while recurrences merge.
- **Phase 4 (Template Renderer & PII Guard):** Needs careful edge-case spec for the stdlib YAML-subset state machine (`|`/`|-`/`>`/`>-` scalars, escaped quotes, `render:` attributes) and PII false-positive allowlisting (e.g., `noreply@github.com`, `example.com`, `/home/REDACTED/`).

Phases with standard patterns (skip `/gsd-plan-phase --research-phase`):
- **Phase 1 (Scaffold, Models & Config):** Standard `uv`/`uv_build`, `pyproject.toml`, frozen dataclasses, and JSON schema validation.
- **Phase 5 (`gh` Wrapper & CLI):** All `gh` v2.106.1 flags, JSON fields, and gotchas are already verified locally; standard `Protocol`-injected subprocess wrapper and `argparse` subparsers.
- **Phase 6 (Agent Skill & Dry-Run):** Standard markdown skill authoring against finalized CLI JSON contracts.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Python `3.15.2`, `uv 0.13.10`, and `gh 2.106.1` flags verified directly on host; exact PyPI patch numbers for `ruff`/`mypy`/`pytest` verified via web search (MEDIUM). |
| Features | HIGH | Directly grounded in `docs/SPEC.md` and `.planning/PROJECT.md`; competitor landscape verified via web search (MEDIUM). |
| Architecture | HIGH | Verified against the real 202-entry `gsd-manual-fix-incidents.md` log and `open-gsd/gsd-core/.github/ISSUE_TEMPLATE/bug_report.yml`. |
| Pitfalls | HIGH | Concrete failure modes directly observed in target log structure, target YAML form, Fedora Kinoite `tmpfs` `/tmp`, and `gh 2.106.1` CLI help. |

**Overall confidence:** HIGH

### Gaps to Address

- **Missing `Status:` line mutation policy (Phase 2):** Decide during Phase 2 planning whether `apply-status` inserts a new `- **Status:** ...` bullet immediately after the heading when an older entry lacks one, or fails with a clear diagnostic.
- **Hot-file sub-clustering thresholds (Phase 3):** Validate the exact Jaccard (e.g., `0.45`) and `SequenceMatcher` (e.g., `0.65`) thresholds empirically against the 202-entry log during Phase 3 to confirm `.planning/STATE.md` entries neither collapse into a mega-cluster nor fragment into singletons.
- **Missing `fork_labels` handling on `fork_repo` (Phase 5):** Decide during Phase 5 planning whether `execute` pre-checks `gh label list --repo <fork_repo>` and omits/warns on missing labels, or creates them first, so a missing label never aborts a batch.
- **Dev-tool exact resolution on Python 3.15.2 (Phase 1):** Confirm `uv sync --group dev` resolves `ruff>=0.17.4`, `mypy>=2.4.1`, and `pytest>=9.2.0` cleanly on Python 3.15.2 during Phase 1 scaffold.

## Sources

### Primary (HIGH confidence)
- [docs/SPEC.md](file:///var/home/denniyahh/Github/incedental/docs/SPEC.md) — Core requirements, profile schema, CLI subcommands, 5-stage skill workflow, and planned layout.
- [.planning/PROJECT.md](file:///var/home/denniyahh/Github/incedental/.planning/PROJECT.md) — Project constraints (Python `>=3.15`, `uv`, zero runtime deps, `mypy --strict`, fail-closed safety).
- Direct host & artifact inspection — `python3 3.15.2`, `uv 0.13.10`, `gh 2.106.1` (`search issues`, `issue list`, `issue create`, `issue comment`), `~/.config/agents/gsd-manual-fix-incidents.md` (202 entries, 257 KB), and `open-gsd/gsd-core/.github/ISSUE_TEMPLATE/bug_report.yml`.

### Secondary (MEDIUM confidence)
- Web verification of `uv_build` PEP 517 backend versioning (`>=0.13,<0.14`), GitHub Issue Forms YAML schema (`issue-ops/parser`, `check-jsonschema`), and `ruff`/`mypy`/`pytest` Python 3.15 support.
- Ecosystem comparison of maintainer-side triage bots (`withastro/triagebot-action`, `potential-duplicates-bot`, `ai-triage`, `SourceAnt`, `DocsGPT relay.py`) and outbound security/PII patterns.

---
*Research completed: 2026-12-04*
*Ready for roadmap: yes*
