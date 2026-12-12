# Requirements: Incedental

**Defined:** 2026-12-04
**Core Value:** Turn noisy, append-only incident logs into verified, deduplicated, PII-free upstream GitHub issues and idempotent fork mirrors with zero accidental mutations or leaks.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Profile & Configuration

- [x] **CONF-01**: User can load and validate a JSON project profile via `--config <path>` with `name`, `log_path`, `upstream_repo`, `local_checkout`, `base_ref`, `fields`, and optional `fork_repo`, `issue_template`, `fork_labels`, `pii_patterns`, and `min_version_for_active`
- [x] **CONF-02**: CLI expands `~` in profile paths and fails fast with a clear stderr error on missing required fields, malformed JSON, or invalid `pii_patterns` regexes
- [x] **CONF-03**: Project targets Python `>=3.15` with zero runtime dependencies (`dependencies = []`), managed via `uv`, passing `ruff check`, `ruff format --check`, `mypy --strict`, and `pytest`

### Lossless Parsing & Atomic Log Updates

- [x] **PARSE-01**: User can run `incedental parse` to emit `schema_version: 1` JSON entries with deterministic stable anchors (`date + heading hash`), `status_kind`, `inline_urls`, normalized `version`, and line-span indices
- [x] **PARSE-02**: Parser handles fenced code blocks (never splitting on `## ` inside fences), multi-line fields, parenthetical `Status:` notes (`open (recurrence; ...)`, `bypassed (...)`), missing `Status:` lines, and mixed version formats (`@org/pkg 1.23.0`, backtick-wrapped JSON, `unknown`)
- [x] **PARSE-03**: User can run `incedental apply-status --updates <json>` in dry-run mode (default) to preview a unified diff of targeted `Status:` line updates without mutating `log_path`
- [x] **PARSE-04**: User can pass `--write` to `apply-status` to atomically update only targeted `Status:` lines via same-directory `tempfile` + `os.fsync` + `os.replace` (preserving symlinks, permissions, line endings, and byte-for-byte untouched prose) with a compare-and-swap guard against stale status lines

### Deterministic Clustering

- [x] **CLUST-01**: User can run `incedental cluster` to separate entries already citing an `upstream_repo#NNN` URL from genuinely un-triaged `open` entries at zero LLM cost
- [x] **CLUST-02**: Clusterer deterministically groups un-triaged `open` entries by normalized `(component, artifact)` and stdlib lexical similarity (Union-Find) into stable cluster IDs
- [x] **CLUST-03**: Clusterer tags clusters whose newest entry predates `min_version_for_active` (using numeric semver comparison) for prioritized `fixed-on-base` verification

### Template Rendering & PII Guard

- [x] **SAFE-01**: User can run `incedental render-template` to parse `.github/ISSUE_TEMPLATE/*.yml` via an indentation-aware stdlib YAML-subset parser (`input`, `textarea` with `render:` fences, `dropdown`, `checkboxes`, skipping `markdown` banners) with a clean Markdown fallback when absent or unsupported
- [x] **SAFE-02**: User can run `incedental pii-check <file>` to scan drafts and plans (including titles, upstream bodies, and fork bodies) against profile `pii_patterns` plus built-in path/secret regexes (Unix/macOS/Windows home paths, dash-encoded session paths, URL-encoded paths), failing closed on any hit or scanner error
- [x] **SAFE-03**: PII guard, parser edge cases, and atomic writer include must-trip and must-pass negative-control tests proving each guard catches failures

### GitHub Wrapper & Plan Execution

- [x] **GHUB-01**: User can run `incedental check-fork-mirrors --upstream-numbers <csv>` to query `fork_repo` via `gh` (paginated/high-limit across `--state all`, digit-bounded `#NNN` matching) and report existing mirrors idempotently; cleanly skipped when `fork_repo` is omitted
- [x] **GHUB-02**: User can run `incedental execute --plan <approved-plan.json>` in dry-run mode (default) to run pre-flight `pii-check` and preview all planned upstream (`CREATE_NEW`, `ADD_EVIDENCE`, `LINK_ONLY`), fork-mirror, and `apply-status` actions without mutating GitHub or `log_path`
- [x] **GHUB-03**: User can pass `--write` to `execute` to enforce unconditional pre-flight `pii-check`, pass bodies safely via `--body-file -` (`shell=False`), execute upstream creates/comments, create/reuse fork mirrors with configured `fork_labels`, and checkpoint `apply-status --write` per cluster so partial failures do not duplicate issues on retry

### Portable Agent Skill & First Target Validation

- [x] **SKILL-01**: `skills/incident-triage/SKILL.md` implements the portable 5-stage workflow (Stage 1 `cluster` → Stage 2 parallel read-only `base_ref` verification with mandatory `file:line`/commit evidence and 5 exact verdicts → Stage 3 open+closed `gh search issues` duplicate check → Stage 4 template draft, `pii-check`, `check-fork-mirrors`, and single compact per-cluster batch approval table → Stage 5 `execute --write` after explicit approval)
- [x] **SKILL-02**: `profiles/gsd-core.example.json` provides a PII-free example profile for `open-gsd/gsd-core` + `denniyahh/gsd-core`
- [x] **SKILL-03**: Full read-only dry-run validation against `~/.config/agents/gsd-manual-fix-incidents.md` parses and clusters the real log losslessly, passes `pii-check` with zero leaks, and detects existing `denniyahh/gsd-core` `#1`–`#10` mirrors without duplicating them

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Profile Ergonomics

- **PROF-01**: User can scaffold and validate profiles via `incedental init` and `incedental validate`

### Execution & Safety Extensions

- **EXEC-01**: User can declare cluster merge/split overrides directly in `approved-plan.json`
- **SAFE-04**: Built-in secret regex presets covering AWS, GitHub, and JWT token patterns

### Ecosystem & Autonomy Expansion

- **FORGE-01**: Additional forge backends (GitLab, Jira) and optional direct REST/GraphQL client
- **AUTO-01**: Policy-gated semi-autonomous mode for local `LINK_ONLY` and `fixed-on-base` status updates

## Out of Scope

Explicitly excluded from v1 (deferred or anti-patterns).

| Feature | Reason |
|---------|--------|
| Unattended public issue/comment posting | High risk of false positives or PII leaks to public repos; v1 enforces batch approval + `--write` |
| Auto-posting "+1" duplicate comments | Maintainer notification spam; use `LINK_ONLY` unless materially new evidence warrants `ADD_EVIDENCE` |
| Silent PII auto-redaction | Can corrupt code snippets or miss contextual leaks; fail-closed blocking is safer |
| LLM-driven log parsing or direct file/GitHub mutation | Wastes tokens and risks log corruption; all deterministic transforms and side effects stay in the CLI |
| ML/vector-DB clustering or external runtime dependencies | Violates zero-dependency stdlib Python constraint; deterministic clustering + Stage 2/3 LLM verification covers both |
| Two-way upstream issue body synchronization | Race conditions with maintainer edits; one-way append-only actions + local status tracking is clean and idempotent |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| CONF-01 | Phase 1 | Complete |
| CONF-02 | Phase 1 | Complete |
| CONF-03 | Phase 1 | Complete |
| PARSE-01 | Phase 2 | Complete |
| PARSE-02 | Phase 2 | Complete |
| PARSE-03 | Phase 2 | Complete |
| PARSE-04 | Phase 2 | Complete |
| CLUST-01 | Phase 3 | Complete |
| CLUST-02 | Phase 3 | Complete |
| CLUST-03 | Phase 3 | Complete |
| SAFE-01 | Phase 4 | Complete |
| SAFE-02 | Phase 4 | Complete |
| SAFE-03 | Phase 4 | Complete |
| GHUB-01 | Phase 5 | Complete |
| GHUB-02 | Phase 5 | Complete |
| GHUB-03 | Phase 5 | Complete |
| SKILL-01 | Phase 6 | Complete |
| SKILL-02 | Phase 6 | Complete |
| SKILL-03 | Phase 6 | Complete |

**Coverage:**
- v1 requirements: 19 total
- Mapped to phases: 19
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-04*
*Last updated: 2026-12-04 after roadmap creation*
