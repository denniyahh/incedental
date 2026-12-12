# Roadmap: Incedental

## Overview

Incedental builds a zero-dependency Python 3.15+ CLI (`incedental`) and portable 5-stage AI agent skill (`skills/incident-triage/SKILL.md`) in six horizontal, dependency-ordered layers: starting from shared typed models and validated JSON profiles, moving through lossless markdown parsing and atomic `Status:` updates, deterministic intra-log clustering, GitHub Issue Form rendering and fail-closed PII guards, `gh`-backed plan execution with per-cluster checkpointing, and finally the portable agent skill validated end-to-end in read-only dry-run mode against the real `gsd-core` incident log.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Project Scaffold, Shared Models & Profile Config** - Zero-dependency Python 3.15+ `uv` package, typed domain models, and fail-fast JSON profile loader (completed 2026-12-04)
- [x] **Phase 2: Lossless Markdown Parser & Atomic Status Updater** - Fenced-block-safe markdown log parser and CAS-guarded atomic `Status:` line updater with dry-run diff preview (completed 2026-12-09)
- [x] **Phase 3: Deterministic Intra-Log Deduplication & Clustering** - Zero-LLM-cost partitioning of pre-linked vs open entries, artifact/similarity clustering, and semver recency tagging (completed 2026-12-09)
- [x] **Phase 4: Issue Template Renderer & Fail-Closed PII Guard** - Stdlib YAML-subset GitHub Issue Form renderer, layered fail-closed PII scanner, and negative-control test suite (completed 2026-12-10)
- [x] **Phase 04.1: Supply-chain scanning: gitleaks pre-commit, pip-audit on push/PR and weekly, grouped weekly Dependabot for github-actions, each scanner proven with a planted control** (completed 2026-12-10)
- [x] **Phase 5: GitHub CLI Wrapper, Plan Executor & Unified CLI** - Idempotent fork-mirror detection, dry-run/write plan execution with dual-gate PII checks, and per-cluster checkpointing (completed 2026-12-11)
- [x] **Phase 6: Portable 5-Stage Agent Skill & First Target Validation** - Portable `SKILL.md` workflow, PII-free `gsd-core` example profile, and read-only dry-run validation against the real incident log (completed 2026-12-11)

## Phase Details

### Phase 1: Project Scaffold, Shared Models & Profile Config
**Goal**: Establish the zero-dependency Python 3.15+ `uv` package, shared domain models, and validated JSON profile loader so every downstream module builds on strict types and fail-fast configuration.
**Depends on**: Nothing (first phase)
**Requirements**: CONF-01, CONF-02, CONF-03
**Success Criteria** (what must be TRUE):
  1. User can install and run `incedental` in a `uv`-managed Python `>=3.15` environment with zero external runtime dependencies (`dependencies = []`), and `ruff check`, `ruff format --check`, `mypy --strict`, and `pytest` all pass cleanly.
  2. User can load a JSON project profile via `--config <path>` with `name`, `log_path`, `upstream_repo`, `local_checkout`, `base_ref`, `fields`, and optional `fork_repo`, `issue_template`, `fork_labels`, `pii_patterns`, and `min_version_for_active`, with `~` paths automatically expanded.
  3. Passing malformed JSON, missing required profile fields, or an invalid regex in `pii_patterns` causes the CLI to fail fast with a clear diagnostic message on stderr and a non-zero exit code.
**Plans**: 9/9 plans complete

Plans:
- [x] 01-08-PLAN.md
- [x] 01-07-PLAN.md
- [x] 01-06-PLAN.md

**Wave 1**
- [x] 01-01-PLAN.md — Pin the uv/Python 3.15 toolchain, operator vets locked packages, install, gates green on the package skeleton (models.py)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 01-02-PLAN.md — Tracer: valid profile reaches the parse stub end to end; CLI contract (seven stubs, exit codes 0/1/2, D-14 stderr lines)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 01-03-PLAN.md — TDD: profile schema shape (required/unknown/duplicate keys, JSON types, collect-all)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 01-04-PLAN.md — TDD: profile value formats (field roles, owner/name, X.Y.Z version, pii_patterns regexes)

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 01-05-PLAN.md — TDD: profile paths (~ expansion, absolute rule, normalisation, issue_template containment) and phase gate

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 01-09-PLAN.md

**Cross-cutting constraints:** <!-- gsd:generated -->
- ruff check, ruff format --check, mypy --strict and the full pytest suite exit 0 (CONF-03)

### Phase 2: Lossless Markdown Parser & Atomic Status Updater
**Goal**: Users can losslessly parse real-world append-only markdown incident logs into versioned JSON and atomically update targeted `Status:` lines without corrupting untouched prose, symlinks, or file metadata.
**Depends on**: Phase 1
**Requirements**: PARSE-01, PARSE-02, PARSE-03, PARSE-04
**Success Criteria** (what must be TRUE):
  1. User can run `incedental parse` to emit `schema_version: 1` JSON containing deterministic stable anchors (`date + heading hash`), `status_kind`, `inline_urls`, normalized `version`, and exact line-span indices for every entry.
  2. Parser accurately handles fenced code blocks containing `## ` headings, multi-line fields, parenthetical `Status:` notes (`open (recurrence; ...)`, `bypassed (...)`), missing `Status:` lines, and mixed version formats (`@org/pkg 1.23.0`, backtick-wrapped JSON, `unknown`).
  3. User can run `incedental apply-status --updates <json>` in dry-run mode (default) to inspect a unified diff of planned `Status:` line edits while leaving `log_path` untouched on disk.
  4. Passing `--write` atomically updates only targeted `Status:` lines via same-directory `tempfile` + `os.fsync` + `os.replace`, preserving symlinks, permissions, line endings, and byte-for-byte untouched prose while rejecting stale status lines via compare-and-swap.
**Plans**: 9/9 plans complete

Plans:
**Wave 1**
- [x] 02-01-PLAN.md — Tracer: `parse` end to end with the full entry shape; LF-only line model and byte-exact losslessness

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 02-02-PLAN.md — CommonMark fences, undated-heading and unclosed-fence errors, duplicate-anchor suffixes

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 02-03-PLAN.md — Labelled fields with continuation lines, extra_fields, multi-line Status, duplicate-label error

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 02-04-PLAN.md — Version package/norm, inline URLs, upstream refs; real-log count check for the operator

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 02-05-PLAN.md — `apply-status --updates` dry run: CAS plan, exact unified diff, read-only proof

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 02-06-PLAN.md — Collect-all validation of hostile `--updates` files

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 02-07-PLAN.md — Remaining conflict codes, ordered and all-or-nothing

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 02-08-PLAN.md — `--write`: atomic same-directory temp + fsync + replace, symlink/mode/line-ending preservation

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 02-09-PLAN.md — Write-time guards: stale_file re-read, hard_links refusal, directory-sync reporting

### Phase 3: Deterministic Intra-Log Deduplication & Clustering
**Goal**: Users can deterministically separate already-linked entries from un-triaged `open` incidents and cluster recurrences by artifact and text similarity at zero LLM cost.
**Depends on**: Phase 2
**Requirements**: CLUST-01, CLUST-02, CLUST-03
**Success Criteria** (what must be TRUE):
  1. User can run `incedental cluster` to partition entries citing an `upstream_repo#NNN` URL separately from genuinely un-triaged `open` entries without invoking any LLM or network call.
  2. Un-triaged `open` entries are deterministically grouped into stable cluster IDs by normalized `(component, artifact)` and stdlib lexical similarity (Union-Find) without collapsing unrelated bugs on hot shared files.
  3. Clusters whose newest entry predates `min_version_for_active` (using numeric semver comparison) are explicitly tagged for prioritized `fixed-on-base` verification.
**Plans**: 3/3 plans complete
**Wave 1**
- [x] 03-01-PLAN.md

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 03-02-PLAN.md

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 03-03-PLAN.md

### Phase 4: Issue Template Renderer & Fail-Closed PII Guard
**Goal**: Users can render upstream-compliant issue drafts from GitHub Issue Form YAML templates and block any outbound PII or private-path leak with negative-control-verified fail-closed scanning.
**Depends on**: Phase 1
**Requirements**: SAFE-01, SAFE-02, SAFE-03
**Success Criteria** (what must be TRUE):
  1. User can run `incedental render-template` to parse `.github/ISSUE_TEMPLATE/*.yml` (`input`, `textarea` with `render:` code fences, `dropdown`, `checkboxes`, skipping `markdown` banners) via stdlib Python, falling back cleanly to standard Markdown when no template exists or YAML features are unsupported.
  2. User can run `incedental pii-check <file>` to scan titles, upstream bodies, comments, and fork bodies against profile `pii_patterns` plus built-in path/secret regexes (Unix/macOS/Windows home paths, dash-encoded session paths, URL-encoded paths), failing closed with a non-zero exit code on any hit or scanner error.
  3. Automated test suite includes must-trip and must-pass negative-control tests for PII scanning, parser edge cases, and atomic writes, proving each safety guard catches real failure modes without false passes.
**Plans**: 4/4 plans complete
- [x] 04-01-PLAN.md
- [x] 04-02-PLAN.md
- [x] 04-03-PLAN.md
- [x] 04-04-PLAN.md

### Phase 04.1: Supply-chain scanning: gitleaks pre-commit, pip-audit on push/PR and weekly, grouped weekly Dependabot for github-actions, each scanner proven with a planted control (INSERTED)

**Goal:** Add staged secret scanning, a complete advisory audit of locked Python dependencies, and grouped GitHub Actions dependency updates.
**Requirements**: TBD

Phase decisions D-01 through D-05 define acceptance.
**Depends on:** Phase 4
**Success Criteria**
  1. The repository hook rejects a staged synthetic secret without logging it and accepts a clean control. Standard and custom hook setup preserve existing hooks.
  2. The push, pull request and weekly audit covers the complete runtime, development and transitive lock set. A confirmed advisory is reported and an incomplete audit fails. Isolated controls verify both outcomes.
  3. Dependabot is configured to group weekly GitHub Actions updates. Fresh GitHub API evidence confirms alerts enabled and push protection, secret scanning and automatic security-fix settings preserved.
**Plans:** 3/3 plans complete

Plans:
**Wave 1**
- [x] 04.1-01-PLAN.md — Staged Gitleaks hook and activation controls
- [x] 04.1-02-PLAN.md — Locked pip-audit workflow and failure controls

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 04.1-03-PLAN.md — Grouped GitHub Actions updates and alert settings

### Phase 5: GitHub CLI Wrapper, Plan Executor & Unified CLI
**Goal**: Users can idempotently detect existing personal-fork mirrors, preview full triage execution plans in dry-run mode, and safely execute approved upstream and fork-mirror actions with per-cluster log checkpointing.
**Depends on**: Phase 2, Phase 3, Phase 4
**Requirements**: GHUB-01, GHUB-02, GHUB-03
**Success Criteria** (what must be TRUE):
  1. User can run `incedental check-fork-mirrors --upstream-numbers <csv>` to query `fork_repo` via `gh` across all states with pagination/high-limit and digit-bounded `#NNN` matching to detect existing mirrors idempotently, or cleanly skip when `fork_repo` is omitted.
  2. User can run `incedental execute --plan <approved-plan.json>` in dry-run mode (default) to run pre-flight `pii-check` across all outbound fields and preview planned `CREATE_NEW`, `ADD_EVIDENCE`, `LINK_ONLY`, fork-mirror, and `apply-status` actions with zero GitHub or file mutations.
  3. Passing `--write` to `execute` unconditionally re-runs pre-flight `pii-check`, passes bodies safely via `--body-file -` (`shell=False`), creates/comments upstream issues and idempotent fork mirrors with configured `fork_labels`, and checkpoints `apply-status --write` per cluster so partial failures do not duplicate issues on retry.
**Plans**: 3/3 plans complete
**Wave 1**
- [x] 05-01-PLAN.md — Approved-plan preflight and recoverable LINK_ONLY checkpoints

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 05-02-PLAN.md — Recoverable upstream creates and evidence comments

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 05-03-PLAN.md — Paginated fork mirror detection, execution, and producer contract

### Phase 6: Portable 5-Stage Agent Skill & First Target Validation
**Goal**: Users can run the complete portable 5-stage incident-triage workflow through an AI agent skill and verify end-to-end read-only safety against the real `gsd-core` incident log and fork mirrors.
**Depends on**: Phase 5
**Requirements**: SKILL-01, SKILL-02, SKILL-03
**Success Criteria** (what must be TRUE):
  1. `skills/incident-triage/SKILL.md` defines the portable 5-stage workflow (Stage 1 `cluster` → Stage 2 parallel read-only `base_ref` verification with mandatory `file:line`/commit evidence and 5 exact verdicts → Stage 3 open+closed `gh search issues` duplicate check → Stage 4 template draft, `pii-check`, `check-fork-mirrors`, and single compact per-cluster batch approval table → Stage 5 `execute --write` only after explicit approval).
  2. `profiles/gsd-core.example.json` provides a PII-free, ready-to-adapt example profile for `open-gsd/gsd-core` + `denniyahh/gsd-core`.
  3. A full read-only dry-run against `~/.config/agents/gsd-manual-fix-incidents.md` losslessly parses and clusters the real log, passes `pii-check` with zero leaks, and detects existing `denniyahh/gsd-core` `#1`–`#10` mirrors without creating duplicates or mutating the log.
**Plans**: 3/3 plans complete
**Wave 1**
- [x] 06-01-PLAN.md

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 06-02-PLAN.md

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 06-03-PLAN.md

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 04.1 → 5 → 6

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Project Scaffold, Shared Models & Profile Config | 9/9 | Complete    | 2026-12-09 |
| 2. Lossless Markdown Parser & Atomic Status Updater | 9/9 | Complete    | 2026-12-09 |
| 3. Deterministic Intra-Log Deduplication & Clustering | 3/3 | Complete    | 2026-12-09 |
| 4. Issue Template Renderer & Fail-Closed PII Guard | 4/4 | Complete    | 2026-12-10 |
| 04.1. Supply-chain scanning | 3/3 | Complete | 2026-12-10 |
| 5. GitHub CLI Wrapper, Plan Executor & Unified CLI | 3/3 | Complete    | 2026-12-11 |
| 6. Portable 5-Stage Agent Skill & First Target Validation | 3/3 | Complete    | 2026-12-11 |
