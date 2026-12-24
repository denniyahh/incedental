# Incedental

## What This Is

Incedental is a generic, portable incident-log triage, verification, upstream GitHub issue management, and optional personal-fork mirroring tool for any GitHub-hosted software project. It splits the workflow cleanly into a deterministic, zero-dependency Python 3 CLI (`incedental`) for parsing, clustering, PII scanning, fork-mirror deduplication, atomic log updates, and `gh` execution, paired with a portable 5-stage AI agent skill (`skills/incident-triage/SKILL.md`) that orchestrates codebase verification and upstream duplicate search behind a single operator batch-approval gate.

The SQLite intake workflow records observations offline. For an authorized immediate personal fix, `ensure-issue` verifies or obtains the required GitHub issue before remediation. Other observations remain local for later processing or an authority decision.

## Core Value

Turn noisy, append-only incident logs into verified, deduplicated, PII-free upstream GitHub issues and idempotent fork mirrors with zero accidental mutations or leaks.

## Requirements

### Validated

- ✓ Lossless Markdown incident-log parser (`parse`) with multiline fields, version normalization, stable anchors, and upstream references — Phase 2
- ✓ Atomic Status line updater (`apply-status`) with dry-run previews and compare-and-swap protection — Phase 2
- ✓ JSON profile loading with configurable log fields, repository targets, templates, and PII patterns — Phase 1
- ✓ Deterministic clustering that separates already linked incidents from untriaged open entries — Phase 3
- ✓ GitHub issue-form rendering with a standard fallback and fail-closed PII screening — Phase 4
- ✓ GitHub CLI mirror discovery, approval previews, and recoverable issue, comment, and fork execution — Phase 05
- ✓ Portable five-stage `incident-triage` skill with pinned verification, bounded duplicate search, screened payload review, and explicit write authorization — Phase 06
- ✓ Loadable `gsd-core` example profile and read-only validation against the real incident log and all ten baseline fork mirrors — Phase 06
- ✓ Explicit ownership, independent filing and remediation permissions, and expiring task grants for immediate issue handoff — Phase 09 (OWN-01–04)
- ✓ Current decision history, complete duplicate inventory, and one eligible investigation per material generation — Phase 09 (DUP-04)
- ✓ Screened exact issue content bound to durable authorization, single dispatch, and recovery before any retry write — Phase 09 (BAT-04)

### Active

See [v1.1 requirements](REQUIREMENTS.md) for the active milestone.

Incedental v1.0 is archived with all 19 milestone requirements verified.

### Out of Scope

- Direct GitHub REST/GraphQL API client in v1 — `gh` CLI handles auth and API calls with zero runtime dependencies; deferred to v2+ if needed
- Non-GitHub forges (GitLab, Jira, etc.) in v1 — v1 focuses on GitHub via `gh`; open to future milestones
- Publication outside an explicit target policy — v1.1 automates eligible submissions and escalates discretionary exceptions

## Context

- Full design, profile schema, CLI interface, and suggested build order are documented in `docs/SPEC.md`.
- The first real-world target is `open-gsd/gsd-core` at `upstream/next` with personal fork `denniyahh/gsd-core`. The Phase 06 revalidation parsed 232 incident entries, identified 168 open unlinked clusters, and verified all ten baseline fork mirrors. [Live validation ledger](milestones/v1.0-phases/06-portable-5-stage-agent-skill-first-target-validation/06-FIRST-TARGET-VALIDATION.md)
- Host environment has Python 3.15.2 and `uv` 0.13.10 installed on immutable Fedora Kinoite.

## Constraints

- **Runtime dependencies**: Zero external runtime dependencies — Python 3 stdlib only (`pathlib`, `dataclasses`, `json`, `re`, `subprocess`, `tempfile`, `os`, `hashlib`), delegating GitHub operations to the authenticated `gh` CLI.
- **Toolchain & Python version**: Latest stable Python (`>=3.15`, verified `3.15.2` locally) managed with `uv` (`pyproject.toml`, `uv run`, `uv tool`).
- **Code quality**: Type hints on all public functions/methods, `ruff check` + `ruff format`, `mypy --strict`, and `pytest` unit/integration tests including negative controls (must-trip and must-pass for PII checks, parser edge cases, and atomic writes).
- **Safety**: Preserve v1.0 dry-run and explicit-approval behavior for the legacy workflow. In v1.1, offline intake writes to SQLite and external actions require policy authorization, duplicate checks, recovery and fail-closed screening of the exact payload.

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
| Verify one immutable commit in a disposable checkout | Keep all workers on the same upstream revision while preserving the operator checkout | Verified in Phase 06 (D-52) |
| Separate screened payload review, sealed selection, and write authorization | Give the operator the exact outbound content and entries before committing to an action | Verified in Phase 06 (D-53 through D-55) |
| Use an adapted private profile for the first-target read-only run | Check actual payloads and mirror mappings without changing live issue or log state | Verified in Phase 06 (D-56 and D-57) |
| Select task authority from operator-owned records | Caller audit text and observation metadata carry no authority to file or remediate | Verified with disposable stores and installed CLI in Phase 09 (D-04–D-07) |
| Keep a possibly sent operation eligible only for reconciliation | Renewal restores permission for recovery reads against the recorded operation. Local sealed state remains visible when the grant is unavailable | Verified offline in Phase 09 (D-13–D-14 and DevFlow 18fe0d2097a86106) |

## Current Milestone: v1.1 Dependency Incident Management MVP

**Goal:** Help coding agents recognize and capture dependency failures locally, then reconcile and report verified issues with minimal operator intervention.

**Target features**

- SQLite issue and occurrence storage, fast duplicate lookup, and optional project briefings.
- Immediate issue tracking for authorized personal fixes and overnight processing for third-party dependencies.
- Upstream decision history, autonomous policy-authorized reporting, and calibrated Jev assistance for exceptions.
- Rehearsed migration from the legacy GSD incident ledger.

The [MVP PRD](../docs/MVP-PRD.md) defines scope and acceptance scenarios. Use the v1.0 product on `main` as the implementation baseline. Review how GSD and DevFlow phase branches inherit that baseline before implementation. Research is scoped to phase planning.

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
*Last updated: 2026-12-24 after Phase 09*
