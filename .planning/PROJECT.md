# Incedental

## What This Is

Incedental is a generic, portable incident-log triage, verification, upstream GitHub issue management, and optional personal-fork mirroring tool for any GitHub-hosted software project. It splits the workflow cleanly into a deterministic, zero-dependency Python 3 CLI (`incedental`) for parsing, clustering, PII scanning, fork-mirror deduplication, atomic log updates, and `gh` execution, paired with a portable 5-stage AI agent skill (`skills/incident-triage/SKILL.md`) that orchestrates codebase verification and upstream duplicate search behind a single operator batch-approval gate.

## Core Value

Turn noisy, append-only incident logs into verified, deduplicated, PII-free upstream GitHub issues and idempotent fork mirrors with zero accidental mutations or leaks.

## Requirements

### Validated

- ✓ Lossless Markdown incident-log parser (`parse`) with multiline fields, version normalization, stable anchors, and upstream references — Phase 2
- ✓ Atomic Status line updater (`apply-status`) with dry-run previews and compare-and-swap protection — Phase 2
- ✓ GitHub CLI mirror discovery, approval previews, and recoverable issue, comment, and fork execution — Phase 05

### Active

- [ ] JSON profile schema and loader (`config.py`) supporting arbitrary log field mappings, optional `fork_repo`, `issue_template`, `pii_patterns`, and `min_version_for_active`
- [ ] Deterministic intra-log deduplication and clustering (`cluster`) separating pre-linked entries from un-triaged `open` entries and grouping by normalized `(component, artifact)` and text similarity
- [ ] GitHub issue template parser and draft renderer (`render-template`) supporting `.github/ISSUE_TEMPLATE/*.yml` with a clean standard fallback
- [ ] Fail-closed deterministic PII and private-path guard (`pii-check`) combining configured `pii_patterns` with built-in home-directory and secret regexes
- [ ] Portable 5-stage AI agent skill (`skills/incident-triage/SKILL.md`) implementing parse/cluster, parallel codebase verification at `base_ref`, upstream duplicate search, draft/PII/fork-mirror batch approval table, and `--write` execution
- [ ] Example profile (`profiles/gsd-core.example.json`) and verified dry-run against `~/.config/agents/gsd-manual-fix-incidents.md` detecting existing `denniyahh/gsd-core` `#1`–`#10` mirrors

### Out of Scope

- Direct GitHub REST/GraphQL API client in v1 — `gh` CLI handles auth and API calls with zero runtime dependencies; deferred to v2+ if needed
- Non-GitHub forges (GitLab, Jira, etc.) in v1 — v1 focuses on GitHub via `gh`; open to future milestones
- Fully autonomous posting without operator approval in v1 — v1 enforces dry-run by default and explicit per-cluster batch approval; unattended/policy-gated modes deferred to v2+

## Context

- Full design, profile schema, CLI interface, and suggested build order are documented in `docs/SPEC.md`.
- First real-world target is `open-gsd/gsd-core` (base `upstream/next`, template `.github/ISSUE_TEMPLATE/bug_report.yml`) with personal fork `denniyahh/gsd-core` (issues `#1`–`#10` already seeded as of 2026-12-04) and source log `~/.config/agents/gsd-manual-fix-incidents.md` (257 KB, 202 entries, ~150+ `open`).
- Host environment has Python 3.15.2 and `uv` 0.13.10 installed on immutable Fedora Kinoite.

## Constraints

- **Runtime dependencies**: Zero external runtime dependencies — Python 3 stdlib only (`pathlib`, `dataclasses`, `json`, `re`, `subprocess`, `tempfile`, `os`, `hashlib`), delegating GitHub operations to the authenticated `gh` CLI.
- **Toolchain & Python version**: Latest stable Python (`>=3.15`, verified `3.15.2` locally) managed with `uv` (`pyproject.toml`, `uv run`, `uv tool`).
- **Code quality**: Type hints on all public functions/methods, `ruff check` + `ruff format`, `mypy --strict`, and `pytest` unit/integration tests including negative controls (must-trip and must-pass for PII checks, parser edge cases, and atomic writes).
- **Safety**: Dry-run by default; no GitHub mutation or log write without `--write` after explicit operator approval; fail-closed PII guard before presentation and before execution; byte-for-byte preservation of untouched log content.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Zero-dependency Python 3 stdlib CLI + `gh` CLI | Portable, minimal attack surface, no runtime dependency maintenance; `gh` already handles GitHub auth | — Pending |
| Target Python 3.15+ with `uv` toolchain | Operator requested latest stable Python (`3.15.2` installed) and `uv` (`0.13.10`) for project and dev-tool management | — Pending |
| JSON profiles instead of YAML | Stdlib-native parsing without adding a PyYAML runtime dependency | — Pending |
| Optional `fork_repo` with idempotent mirror check | Supports both personal-fork dogfooding workflows (`denniyahh/gsd-core`) and direct upstream repos without creating duplicate mirrors | — Pending |
| Non-GitHub forges, direct APIs, and unattended modes deferred (not permanently excluded) | Operator wants v1 focused on `docs/SPEC.md` scope while keeping architecture open to future expansion | — Pending |
| Unindented headings, thematic breaks, and block quotes end incident-log fields | These Markdown blocks start separately even without a blank line | Approved and verified in Phase 2 (D-19) |
| Staged Gitleaks scanning with local opt-in chaining | Preserve existing hooks and block staged secret findings | Verified in Phase 04.1 |
| Audit the complete uv lock with pip-audit | Treat complete findings as advisory and fail incomplete scans | Verified in Phase 04.1. Hosted runs pending. |
| Enable Dependabot alerts and group weekly GitHub Actions updates | Reduce update PR volume while preserving existing security settings | Alerts verified in Phase 04.1. Scheduled activity pending. |
| Save each approved GitHub operation before posting and verify its exact identity on retry | Preserve verified effects and stop when recovery is uncertain | Verified offline in Phase 05 (D-48) |
| Resolve complete all-state fork inventory to a unique declared mirror target | Ambiguous or unavailable inventory cannot authorize another mirror | Verified offline in Phase 05 (D-49) |
| Seal repositories, log target, status label, selected anchors, and outbound fields | A producer cannot reuse an approval after a material change | Verified offline in Phase 05 (D-50) |
| Preflight the full batch and checkpoint one cluster at a time | Earlier verified checkpoints remain usable after a later failure | Verified offline in Phase 05 (D-51) |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-11 after Phase 05*
