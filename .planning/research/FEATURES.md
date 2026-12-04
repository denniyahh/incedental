# Feature Research

**Domain:** Automated incident-log triage, deduplication, PII guarding, upstream GitHub issue management, and optional personal-fork mirroring
**Researched:** 2026-12-04
**Confidence:** HIGH (project requirements & domain design grounded in `docs/SPEC.md` and `.planning/PROJECT.md`; ecosystem/competitor comparison MEDIUM from web verification)

> **Domain positioning note:** Most existing GitHub issue-triage tools operate on the **maintainer side** (reacting to already-filed public issues via GitHub Actions or Apps). Incedental operates on the **reporter / power-user / dogfooder side** — turning noisy, local append-only incident logs into verified, deduplicated, PII-free upstream GitHub issues and idempotent fork mirrors *before* anything touches a public repository.

---

## Feature Landscape

### Table Stakes (Users Expect These)

Features users assume exist in any incident-log-to-GitHub triage tool. Missing any of these makes the tool unsafe or unusable for real-world incident logs.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Configurable project profiles (JSON)** | Tool must work across arbitrary GitHub repos and log conventions without hardcoding paths, field labels, or repo names | LOW | Stdlib-native JSON (`config.py`) mapping `log_path`, `upstream_repo`, optional `fork_repo`, `local_checkout`, `base_ref`, `issue_template`, `pii_patterns`, `min_version_for_active`, and custom markdown bullet `fields` |
| **Lossless markdown incident-log parser** | Append-only logs accumulate messy real-world formatting (multi-line fields, parenthetical `Status:` notes, mixed version formats, inline URLs); a brittle parser silently drops entries | MEDIUM | Must parse `Status:` variants (`open (recurrence; ...)`, `bypassed (upstream ...)`), mixed version formats (`@org/pkg 1.23.0`, JSON `{"packageName":...}`, `unknown`), inline `upstream_repo#NNN` URLs, and emit deterministic stable anchors (`date + heading hash`) |
| **Deterministic intra-log deduplication & clustering** | Filing 150 raw entries with recurrences wastes LLM tokens and creates duplicate upstream issues; separating already-linked entries from un-triaged `open` entries is baseline | MEDIUM | Zero-LLM-cost grouping (`cluster`) by normalized `(component, artifact)` and text similarity, plus separation of pre-linked entries and version-recency tagging against `min_version_for_active` |
| **Upstream open + closed duplicate search** | Filing a bug already open or recently closed upstream annoys maintainers and gets closed as duplicate | LOW | Query `upstream_repo` via `gh search issues` across **both** open and closed states (issues and PRs) before proposing `CREATE_NEW` |
| **Fail-closed PII & private-path guard** | Local incident logs inevitably contain `/home/<user>`, private repo paths, internal tokens, or project names; leaking them to a public repo is a trust-breaking failure | MEDIUM | Deterministic scanner (`pii-check`) combining profile `pii_patterns` with built-in home-directory (`/(home|Users)/[^/\s]+`) and secret regexes; runs **twice** (before operator presentation and before `execute`), exiting non-zero on any hit |
| **Dry-run by default with explicit `--write` gate** | Users will not trust an automated GitHub poster or log rewriter unless every mutation can be previewed safely first | LOW | Both `apply-status` and `execute` default to dry-run (diff/plan preview only); mutations occur strictly with `--write` |
| **Lossless atomic log status updates** | Updating `Status:` lines in a 250+ KB append-only log must never corrupt surrounding prose or leave a half-written file on crash | LOW | Surgical line replacement for targeted `Status:` lines only, written via `tempfile` + `os.replace` so untouched bytes remain identical |
| **Upstream issue template conformance (`render-template`)** | Modern OSS repos use `.github/ISSUE_TEMPLATE/*.yml` (GitHub Issue Forms) and automated `issue-ops` validators that auto-close or flag non-conforming issues | MEDIUM | Parse YAML issue form sections/required fields without external YAML dependencies (or clean stdlib subset parser) with a structured Markdown fallback when no template is configured |
| **Zero-dependency CLI delegating auth to `gh`** | Developers already authenticate `gh`; requiring separate PAT management or heavy Python runtime dependencies adds friction and security surface | LOW | Python 3.15+ stdlib only (`pathlib`, `dataclasses`, `json`, `re`, `subprocess`, `tempfile`, `os`, `hashlib`), delegating all GitHub operations to authenticated `gh` CLI |

### Differentiators (Competitive Advantage)

Features that set Incedental apart from generic GitHub triage bots and ad-hoc LLM scripts, directly serving its Core Value.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Split deterministic CLI + portable 5-stage AI agent skill** | Keeps token spend low and eliminates LLM hallucination on parsing, clustering, PII checks, and file/API mutations while leveraging LLM judgment strictly where needed (codebase verification and semantic duplicate matching) | HIGH | CLI (`incedental`) handles all deterministic transforms and side effects; `skills/incident-triage/SKILL.md` orchestrates Stage 1–5 across any compatible agent harness |
| **Codebase-verified 5-verdict classification at `base_ref`** | Unlike blind log-to-issue forwarders, every cluster is checked against a fresh checkout at `base_ref` with mandatory `file:line` or fixing-commit evidence before anything is drafted | HIGH | Enforces exact verdicts: `fixed-on-base`, `not-upstream-defect`, `dup-of-existing-upstream`, `new-upstream-bug`/`new-upstream-enhancement`, `needs-human-repro`; prevents filing already-fixed or local-only issues |
| **Evidence-gated upstream actions (`CREATE_NEW` / `ADD_EVIDENCE` / `LINK_ONLY`)** | Respects upstream maintainer attention by never posting noisy "+1" comments; comments on existing issues only when materially new evidence exists (newer version, additional path, minimal repro) | MEDIUM | Explicit decision distinction between `ADD_EVIDENCE (#NNN)` and silent `LINK_ONLY (#NNN)` |
| **Optional idempotent personal-fork mirroring (`fork_repo`)** | Supports dogfooding workflows where an operator tracks upstream bugs in a personal fork (e.g., `denniyahh/gsd-core`) with custom triage labels (`dogfooding`, `ready-to-fix`, `needs-repro`) without ever creating duplicate mirrors | MEDIUM | Queries `gh issue list --repo <fork_repo> --state all` (`check-fork-mirrors`) to match existing `upstream_repo#NNN` references; cleanly skipped when `fork_repo` is omitted |
| **Single compact per-cluster batch approval gate** | Eliminates both "approve 150 items one by one" fatigue and "unattended bot posted garbage" risk via one scannable table (`cluster_id \| entries \| verdict \| upstream_action \| fork_action`) | LOW | Supports `approve all` or selective approval (`approve 1,3,5; skip 2`) feeding an immutable `approved-plan.json` into `execute --write` |
| **Version-recency prioritization (`min_version_for_active`)** | Quickly surfaces stale clusters from older versions for `fixed-on-base` checks first, cutting verification effort on large historical backlogs | LOW | Optional semver threshold in profile; tags clusters whose newest entry predates `min_version_for_active` |
| **Negative-control verification built into safety primitives** | Guarantees PII guards, parser edge cases, and atomic writers actually catch failures rather than silently passing | LOW | Must-trip and must-pass test fixtures for PII patterns, malformed/tricky log entries, and crash-safe atomic writes |

### Anti-Features (Commonly Requested, Often Problematic)

Features that seem appealing on the surface but undermine reliability, maintainer goodwill, or the zero-dependency architecture.

| Anti-Feature | Why Requested | Why Problematic | Alternative |
|--------------|---------------|-----------------|-------------|
| **Fully autonomous / unattended posting to public upstream repos (in v1)** | "Set it and forget it" convenience | High risk of filing false positives, prompt-injection-tainted text, or subtle PII leaks to public repos; destroys maintainer trust and cannot be undone once emailed/indexed | Dry-run by default + single compact batch-approval table before `execute --write` |
| **Auto-posting "+1" / "me too" comments on duplicate upstream issues** | Seems helpful to show impact or link occurrences | Creates notification spam for upstream maintainers; widely considered poor OSS etiquette | Use `LINK_ONLY (#NNN)` to update the local incident log silently; allow `ADD_EVIDENCE (#NNN)` only when materially new technical evidence exists |
| **LLM-driven log parsing or direct LLM file/GitHub mutation** | "Just let the agent read the markdown and run `gh`" | Wastes massive tokens on 250 KB logs, risks silent truncation or reformatting of untouched entries, and bypasses deterministic PII checks | Deterministic Python CLI for parsing, clustering, PII scanning, atomic `Status:` rewrites, and `gh` execution |
| **Automatic PII redaction / silent rewriting instead of fail-closed blocking** | "Just mask `/home/user` and keep going" | Silent regex replacement can corrupt code snippets, miss contextual leaks (e.g., partial project names), and lull operators into skipping review | Fail closed (`pii-check` exits non-zero with exact hits) so the draft is cleaned deliberately before approval and re-verified before `execute` |
| **Embedding-based vector DB / ML clustering in the CLI** | "Semantic clustering catches more duplicates than lexical similarity" | Violates zero-runtime-dependency constraint, adds model/API setup overhead, and makes clustering non-deterministic | Deterministic `(component, artifact)` + lexical similarity in `cluster` (Stage 1), followed by LLM semantic verification/merging during Stages 2–3 |
| **YAML config profiles (requiring PyYAML) or direct GitHub REST/GraphQL client** | YAML looks nicer for hand-editing; direct HTTP clients avoid shelling out | Adds external runtime dependencies (`PyYAML`, `requests`/`httpx`) and duplicates GitHub auth/token handling already solved by `gh` | Stdlib JSON profiles (`config.py`) and `subprocess` wrapper over authenticated `gh` CLI |
| **Two-way sync / mutating upstream issues after filing** | "Keep local log and upstream issue body permanently in sync" | Creates race conditions with maintainer edits, overwrites human context, and dramatically expands state-tracking complexity | One-way append-only actions (`CREATE_NEW`, `ADD_EVIDENCE`, `LINK_ONLY`) plus idempotent fork-mirror linking and local `Status:` updates |
| **Multi-forge abstraction (GitLab, Jira, Linear) in v1** | "Make it universal from day one" | Premature abstraction over incompatible issue-form schemas, CLI wrappers, and fork semantics delays shipping a working v1 | Keep `github.py` cleanly modularized behind the CLI/plan contract so additional forge backends can be added in v2+ if validated |

---

## Feature Dependencies

```
[JSON Profile Loader (config.py)]
    ├──required by──> [Lossless Log Parser (parse)]
    │                     ├──required by──> [Deterministic Clustering (cluster)]
    │                     │                     ├──required by──> [5-Stage Agent Skill: Stage 2 Verification]
    │                     │                     └──enhanced by──> [Version-Recency Tagging (min_version_for_active)]
    │                     └──required by──> [Atomic Status Updater (apply-status)]
    ├──required by──> [Issue Template Renderer (render-template)]
    ├──required by──> [Fail-Closed PII Guard (pii-check)]
    └──required by──> [gh CLI Wrapper (github.py)]
                          ├──provides──> [Upstream Open+Closed Duplicate Search]
                          ├──provides──> [Idempotent Fork Mirror Check (check-fork-mirrors)]
                          └──provides──> [Plan Executor (execute --plan [--write])]

[Plan Executor (execute --plan [--write])]
    ├──requires──> [Fail-Closed PII Guard (pii-check)]
    ├──requires──> [Idempotent Fork Mirror Check (check-fork-mirrors)] (when fork_repo set)
    └──requires──> [Atomic Status Updater (apply-status)]

[5-Stage Agent Skill (SKILL.md)]
    ├──requires──> [Deterministic Clustering (cluster)]         (Stage 1)
    ├──requires──> [Upstream Open+Closed Duplicate Search]      (Stage 3)
    ├──requires──> [Issue Template Renderer (render-template)]  (Stage 4)
    ├──requires──> [Fail-Closed PII Guard (pii-check)]          (Stage 4)
    ├──requires──> [Idempotent Fork Mirror Check]               (Stage 4)
    └──requires──> [Plan Executor (execute --plan [--write])]   (Stage 5)

[Fully Autonomous Posting] ──conflicts──> [Batch Approval Gate + Dry-Run Default]
[Silent Auto-Redaction]    ──conflicts──> [Fail-Closed PII Guard]
```

### Dependency Notes

- **Profile Loader (`config.py`) is the root dependency:** Every subcommand (`parse`, `cluster`, `render-template`, `pii-check`, `check-fork-mirrors`, `apply-status`, `execute`) reads paths, field mappings, repo slugs, and patterns from the validated profile dataclass.
- **Parser (`parse`) before Clustering (`cluster`) and Atomic Updater (`apply-status`):** Clustering depends on structured entries (`status_kind`, `inline_urls`, normalized `version`, `component`, `artifact`), and atomic updates depend on stable anchors (`date + heading hash`) and exact line spans from the parser.
- **PII Guard (`pii-check`), Fork Mirror Check (`check-fork-mirrors`), and Atomic Updater (`apply-status`) before Executor (`execute`):** `execute` is a composite orchestrator that must enforce fail-closed PII validation *before* any `gh` write, respect idempotent fork-mirror state, and update the local log only for successfully executed actions.
- **CLI subcommands complete before Agent Skill (`SKILL.md`):** The 5-stage skill invokes every CLI subcommand in sequence; stabilizing the JSON input/output contracts of the CLI first avoids churn in the skill instructions.
- **Version-recency tagging enhances Clustering:** `min_version_for_active` is optional, so clustering works without it and gains prioritization hints when configured.

---

## MVP Definition

### Launch With (v1)

Minimum viable product — directly aligned with `docs/SPEC.md` and required to validate Incedental end-to-end against `open-gsd/gsd-core` and `~/.config/agents/gsd-manual-fix-incidents.md`.

- [ ] **JSON profile loader & schema validator (`config.py`)** — required for portability across projects
- [ ] **Lossless markdown log parser (`parse`)** — handles real-world edge cases (parenthetical statuses, mixed versions, multi-line fields, inline upstream URLs, stable anchors)
- [ ] **Deterministic intra-log deduplicator & clusterer (`cluster`)** — separates pre-linked entries from un-triaged `open` entries and clusters by `(component, artifact)` + lexical similarity with optional `min_version_for_active` tagging
- [ ] **GitHub issue form template parser & renderer (`render-template`)** — supports `.github/ISSUE_TEMPLATE/*.yml` with standard Markdown fallback
- [ ] **Fail-closed PII & private-path guard (`pii-check`)** — profile `pii_patterns` + built-in home-path and secret regexes, verified with must-trip and must-pass negative controls
- [ ] **Lossless atomic `Status:` updater (`apply-status`)** — `tempfile` + `os.replace`, dry-run diff by default, `--write` required to mutate
- [ ] **`gh` CLI wrapper (`check-fork-mirrors`, `execute`)** — idempotent fork-mirror detection (matching existing `denniyahh/gsd-core` `#1`–`#10`), `CREATE_NEW` / `ADD_EVIDENCE` / `LINK_ONLY` execution, dry-run by default, `--write` gated
- [ ] **Portable 5-stage agent skill (`skills/incident-triage/SKILL.md`)** — orchestrates clustering, parallel `base_ref` verification, open+closed upstream search, batch approval table, and `--write` execution
- [ ] **Example profile (`profiles/gsd-core.example.json`) & dry-run validation** — proves the full workflow on the 202-entry `gsd-manual-fix-incidents.md` log

### Add After Validation (v1.x)

Features to add once v1 is proven on `gsd-core` and a second project.

- [ ] **Profile schema `init` / `validate` subcommand** — trigger: onboarding a 2nd/3rd repository where hand-authoring JSON field mappings causes typos
- [ ] **Partial-failure resume / checkpointing in `execute`** — trigger: a large batch (10+ issues) hits GitHub rate limits mid-run and needs idempotent resume without re-creating earlier issues
- [ ] **Custom secret-pattern presets (e.g., AWS/GitHub/JWT token regex library)** — trigger: real-world logs containing structured tokens beyond home paths and user-configured `pii_patterns`
- [ ] **Cluster-merge / split overrides in `approved-plan.json`** — trigger: Stage 2 verification reveals two deterministic clusters share one root cause (or one cluster splits into two distinct bugs)

### Future Consideration (v2+)

Features to defer until v1.x is mature and demand is validated.

- [ ] **Additional forge backends (GitLab `glab`, Jira, Linear)** — defer because v1 focuses on GitHub via `gh` and forge schemas diverge significantly
- [ ] **Direct GitHub REST/GraphQL client** — defer while `gh` CLI provides zero-dependency auth and sufficient throughput
- [ ] **Policy-gated semi-autonomous mode (e.g., auto-applying `LINK_ONLY` or `fixed-on-base` local status updates)** — defer until operator trust in verdict accuracy is proven over multiple real triage runs

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| JSON profile loader & validation (`config.py`) | HIGH | LOW | P1 |
| Lossless markdown parser (`parse`) | HIGH | MEDIUM | P1 |
| Deterministic clustering (`cluster`) | HIGH | MEDIUM | P1 |
| Fail-closed PII & private-path guard (`pii-check`) | HIGH | MEDIUM | P1 |
| Atomic `Status:` updater (`apply-status`) | HIGH | LOW | P1 |
| Issue template parser & renderer (`render-template`) | HIGH | MEDIUM | P1 |
| `gh` wrapper: fork-mirror idempotency (`check-fork-mirrors`) | HIGH | LOW | P1 |
| `gh` wrapper: plan executor (`execute` dry-run + `--write`) | HIGH | MEDIUM | P1 |
| Portable 5-stage agent skill (`SKILL.md`) | HIGH | MEDIUM | P1 |
| Version-recency prioritization (`min_version_for_active`) | MEDIUM | LOW | P1 |
| Example profile (`gsd-core.example.json`) & dry-run check | HIGH | LOW | P1 |
| Partial-failure resume / checkpointing in `execute` | MEDIUM | MEDIUM | P2 |
| Profile `validate` / `init` helper | LOW | LOW | P2 |
| Expanded built-in secret regex presets | MEDIUM | LOW | P2 |
| Non-GitHub forge adapters (GitLab/Jira) | LOW | HIGH | P3 |
| Direct GitHub API client | LOW | HIGH | P3 |

**Priority key:**
- P1: Must have for launch (v1)
- P2: Should have, add after v1 validation (v1.x)
- P3: Nice to have, future consideration (v2+)

---

## Competitor Feature Analysis

Because most existing tools are **maintainer-side** (triaging inbound public issues), the comparison below highlights how Incedental's **reporter-side** workflow adopts proven safety patterns while filling a distinct gap.

| Feature | Maintainer Bots (`withastro/triagebot-action`, `potential-duplicates-bot`) | AI Maintainer Triage (`ai-triage`, `SourceAnt`, `DocsGPT relay.py`) | Incedental (Our Approach) |
|---------|---------------------------------------------------------------------------|---------------------------------------------------------------------|---------------------------|
| **Workflow direction** | Inbound: reacts to issues already opened on GitHub | Inbound: reacts to newly opened issues/PRs via Actions/Webhooks | **Outbound (reporter-side):** triages local append-only incident logs *before* filing upstream |
| **Duplicate detection** | Lexical distance (e.g., Damerau–Levenshtein) on GitHub issues | Semantic/RAG search against open issues & docs | **Two-stage:** zero-cost deterministic intra-log clustering + open/closed upstream `gh search issues` |
| **Codebase verification** | None (or label-triggered `Repro-Bot` sandbox) | RAG over README/docs; rarely verifies fixing commits at `base_ref` | **Mandatory `file:line` or fixing-commit evidence** against fresh local checkout at `base_ref` |
| **PII & secret protection** | None (damage already done once issue is public) | Inbound scrubbing (Presidio / Gitleaks / TruffleHog) + read-only scopes | **Fail-closed outbound guard** (`pii-check`) before operator review and before `gh` execution |
| **Template conformance** | Validates *after* submission (`issue-ops/parser`, `check-jsonschema`) | Freeform AI replies | **Pre-submission rendering** against target repo's `.github/ISSUE_TEMPLATE/*.yml` so triage bots confirm on pass 1 |
| **Human-in-the-loop gate** | Label-driven state machine or silent auto-labeling | Staged rollout or manual trigger label | **Single compact per-cluster batch approval table** + dry-run default (`--write` required) |
| **Personal-fork mirroring** | Not supported | Not supported | **First-class optional `fork_repo`** with idempotent `check-fork-mirrors` deduplication |
| **Runtime footprint** | GitHub App / Action runtime + Node/Python deps | Hosted SaaS or LLM API + Action runner | **Zero external runtime deps** (Python 3.15+ stdlib + `gh` CLI) + portable agent `SKILL.md` |

---

## Sources

- **Project specification (HIGH confidence):**
  - `docs/SPEC.md` — Incedental Design & Requirements Specification
  - `.planning/PROJECT.md` — Project context, constraints, and key decisions
- **Ecosystem & competitor landscape (MEDIUM confidence — web-verified):**
  - `withastro/triagebot-action` — label-driven GitHub issue lifecycle state machine
  - `Bartozzz/potential-duplicates-bot` — lexical (Damerau–Levenshtein) duplicate issue detection
  - `LautaroOrellano/ai-triage`, `SourceAnt Triage`, `DocsGPT` `relay.py` + agent pattern — AI-assisted GitHub triage, strict label validation, and deterministic-relay + agent separation
  - `issue-ops/parser`, `issue-ops/validator`, and `check-jsonschema` (`vendor.github-issue-forms`) — GitHub Issue Form YAML schema and required-field validation
  - AI triage security patterns (Microsoft Presidio, Gitleaks/TruffleHog, Two-View Principle, read-only least-privilege analysis separated from deterministic execution)

---
*Feature research for: Incedental — automated incident-log triage, deduplication, PII guarding, upstream GitHub issue management, and optional fork mirroring*
*Researched: 2026-12-04*
