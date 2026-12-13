# Phase 06: Portable 5-Stage Agent Skill & First Target Validation - Research

**Researched:** 2026-12-11
**Domain:** Portable agent-skill orchestration, immutable-revision inspection, GitHub read-only triage, and safety validation
**Confidence:** HIGH for in-repo contracts; MEDIUM for live GitHub availability

<user_constraints>
## User Constraints (from CONTEXT.md)

The following text is copied verbatim from `06-CONTEXT.md`. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:14-44]

### Locked Decisions

- **D-52:** Resolve the configured `base_ref` to a fresh, immutable commit once per run. Each read-only verification worker uses that same revision and cites a revision-relative file and line or a fixing commit/PR with evidence that the fix is present at the pinned base. The operator's checkout, branch and working files are preserved. Failed freshness checks or weak evidence leave the affected work unresolved.
- **D-53:** Preserve the five verdict categories in `docs/SPEC.md`, using `new-upstream-bug` and `new-upstream-enhancement` as the two exact values for the actionable-new category. Stage 2 records the code finding and Stage 3 resolves upstream identity before a verdict can justify a write. Unverified or conflicting matches are review items and stay out of the executable selection. A closed exact match can support `LINK_ONLY`. A comment requires an open exact match and materially new evidence.
- **D-54:** Build repository-scoped open and closed search queries from short, sanitized technical identifiers. Keep raw incident passages and private paths local. Treat failed searches or uncertain coverage as unresolved. Use the existing all-state mirror inventory for known upstream IDs and surface ambiguities for review.
- **D-55:** Present one ordered table with cluster IDs, entry counts, evidence, verdict, upstream and fork actions, and a visible reason for unavailable actions. Screen exact outbound payloads, with recovery markers already present, before showing them for approval. After explicit selection and write authorization, use the Phase 05 select-and-seal contract, including the exact `status_label` and expected raw status of each chosen anchor. Preview the sealed artifact before write. Reapproval is required if any bound material changes. Preserve the sealed artifact and recovery state across retries.
- **D-56:** Ship the repository slugs and canonical field mappings in a loadable example. Use neutral relative paths and example-safe settings for machine-specific fields and document how to adapt a private local copy. Keep private paths, credentials, and operator-specific patterns out of the tracked profile and evidence.
- **D-57:** Use a private local profile for the first-target run. Capture sanitized counts, the pinned revision, scan results, and the observed public fork mappings for issues #1–#10. Verify byte-for-byte log preservation and record which GitHub read operations ran. The run ends with preview or a recorded hold before write. Missing live prerequisites or unobservable mappings are reported as blocked. Use deterministic offline controls for approval, PII, duplicate ambiguity, and the write boundary.

### the agent's Discretion

Choose the host-neutral wording for worker dispatch, the local artifact layout and the test organization. Reuse the existing CLI interfaces and the Phase 05 receipt contract.

### Deferred Ideas (OUT OF SCOPE)

None recorded.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SKILL-01 | `skills/incident-triage/SKILL.md` implements the portable five-stage workflow with pinned-revision evidence, open and closed duplicate checks, one approval table, and explicit Stage 5 write authorization. | The architecture, exact vocabulary, command recipes, safety boundaries, and Nyquist tests below bind the skill to the existing CLI. [VERIFIED: .planning/REQUIREMENTS.md:43] |
| SKILL-02 | `profiles/gsd-core.example.json` is a PII-free example for `open-gsd/gsd-core` and `denniyahh/gsd-core`. | The profile key/field inventory and example-profile constraints below come from the loaded profile source. [VERIFIED: .planning/REQUIREMENTS.md:44; src/incedental/config.py:18-32,54-76] |
| SKILL-03 | A full read-only dry-run against the private incident log proves lossless parsing, PII safety, and existing fork-mirror detection for fork issues #1–#10. | The guarded live procedure, sanitized evidence schema, offline controls, and environment blockers below make the proof reproducible without exposing the log or authorizing a GitHub write. [VERIFIED: .planning/REQUIREMENTS.md:45; .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:35-42] |
</phase_requirements>

## Summary

Phase 06 should add no second parser, GitHub client, approval model, or executor. The portable skill is an orchestration document whose deterministic operations call the seven existing CLI subcommands, while agent judgment is limited to revision-pinned code inspection and duplicate classification. The existing CLI already owns validated profiles, lossless parsing and clustering, template rendering, PII scanning, all-state mirror inventory, digest-bound approval loading, dry-run preview, recovery, and explicit `--write`. [VERIFIED: src/incedental/cli.py:33-41,65-77,149-230; src/incedental/execution_plan.py:172-345; src/incedental/executor.py:806-895]

Implement in four planner waves: (1) skill structure and contract tests, (2) loadable PII-free example profile, (3) deterministic offline controls for revision pinning, PII, approval drift, ambiguity, and preview-versus-write, and (4) the live read-only first-target run with sanitized evidence. The live run must use one remote-confirmed commit OID for every worker, run separate explicit open and closed searches, stop at preview or a recorded hold, and compare the private log bytes before and after. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:18-42] [CITED: https://git-scm.com/docs/git-rev-parse] [CITED: https://cli.github.com/manual/gh_search_issues]

The local public target is ready for pinned-revision inspection: on 2026-12-11, `git ls-remote` and local `git rev-parse` both resolved `upstream/next` to `f6974ec49694ec5e7c185176ae199ea89918af19`. The checked-out local branch is behind that remote-tracking ref, which is harmless if all evidence reads the pinned OID and never the mutable checkout. [VERIFIED: local `git ls-remote --heads` and `git rev-parse`, 2026-12-11]

The live GitHub portion is not yet ready: the required private profile does not exist, and the orchestrator reported `gh auth status` exit 1 without a verified cause. Plan the live task as a conditional gate with an offline fallback, not as evidence that fork mirrors are absent. [VERIFIED: local `stat` existence check, 2026-12-11] [ASSUMED: orchestrator-provided `gh auth status` result; cause not independently verified]

**Primary recommendation:** Write a lean, host-neutral skill that passes only sanitized identifiers plus one pinned OID to read-only workers, delegates all mechanical and mutating behavior to the existing CLI, and treats every failed lookup, weak match, or changed bound field as a hold.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Five-stage sequencing and operator approval table | Agent / Orchestration | CLI / Local Backend | The skill sequences work and presents decisions; it does not implement safety primitives. [VERIFIED: docs/SPEC.md:119-127] |
| Parse, cluster, template, PII, mirror report, approval preview/write | CLI / Local Backend | Local Filesystem | These are existing public CLI responsibilities, with mutation gated by `--write`. [VERIFIED: src/incedental/cli.py:33-41,65-77,233-255] |
| Immutable code evidence | Git Object Database | Agent / Orchestration | Workers inspect `OID:path` and history at one resolved commit, avoiding checkout drift. [CITED: https://git-scm.com/docs/git-rev-parse] [CITED: https://git-scm.com/docs/user-manual] |
| Upstream duplicate and fork-mirror reads | GitHub / External Service | CLI / Agent | Stage 3 uses scoped search; mirror inventory uses the shared all-state CLI resolver. [VERIFIED: docs/SPEC.md:123-127; src/incedental/cli.py:149-191] |
| Log preservation and checkpoints | Local Filesystem | CLI / Local Backend | The first-target run only reads; authorized Stage 5 writes remain inside the atomic existing executor. [VERIFIED: docs/SPEC.md:45-51; src/incedental/executor.py:865-895] |
| Sanitized validation evidence | Planning Artifact | Agent / Orchestration | The tracked report records counts, hashes/results, OID, and command classes, never raw incident passages or private paths. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:35-42] |

## Project Constraints (from user-provided AGENTS.md)

- Use the cheapest check that answers each question, verify current state, scope claims to evidence, mark unchecked claims unverified, and use paired failing controls for regression/guard claims. [VERIFIED: user-provided AGENTS.md instructions]
- Make routine reversible decisions in scope, surface consequential assumptions and unresolved operator choices, and do not treat silence as approval. [VERIFIED: user-provided AGENTS.md instructions]
- Preserve unrelated work and make the smallest conforming change; identify expected behavior and verification before material edits. [VERIFIED: user-provided AGENTS.md instructions]
- Follow project branch/commit/push procedures only when closeout is in scope; publishing, PRs, merges, releases, and irreversible changes require authorization. This research turn makes no commit. [VERIFIED: user-provided AGENTS.md instructions]
- Use project and CI-parity checks, require the full suite before any push, and treat missing required results as unverified. [VERIFIED: user-provided AGENTS.md instructions]
- Keep secrets out of source, logs, and tool inputs; prefer structured output; bound commands; clean scratch artifacts; resolve destructive targets explicitly. [VERIFIED: user-provided AGENTS.md instructions]
- Check project-wide constraints before writing; use a current Graphify graph for relationships and `find-docs` for library/API details. No Graphify graph currently exists, so focused source reads are the prescribed fallback. [VERIFIED: user-provided AGENTS.md instructions; `gsd-tools graphify status`, 2026-12-11]
- Put checkable policy in tests/hooks/lint, portable project policy in project instructions, and harness-specific policy only in harness configuration. [VERIFIED: user-provided AGENTS.md instructions]
- Use Conventional Commits with the required subject/trailer rules only if committing; inspect staged diff and gate on checks. [VERIFIED: user-provided AGENTS.md instructions]
- For GSD work, use official workflow paths, verify artifact paths/symbols/results, record evidence-backed checkpoints, and bring forward only unresolved operator decisions. [VERIFIED: user-provided AGENTS.md instructions]
- Do not read or transmit raw incident-log content during research or through external tools; the Phase 06 live procedure keeps it local and emits sanitized aggregates only. [VERIFIED: orchestrator task boundary]

## Standard Stack

### Core

| Tool | Version | Purpose | Why Standard |
|------|---------|---------|--------------|
| Python | 3.15.3 observed; project requires `>=3.15` | Existing `incedental` module and tests | The project has zero runtime dependencies and already exposes both module and console entry points. [VERIFIED: pyproject.toml:1-17; local `.venv/bin/python --version`, 2026-12-11] |
| Incedental CLI | repository source at phase head | All deterministic transforms, validation, preview, and authorized effects | Reuse the public interfaces; do not duplicate their contracts in helper runtime code. [VERIFIED: src/incedental/cli.py:33-41,65-77,149-255] |
| Git | 2.56.1 observed | Resolve and inspect the immutable target revision without checkout changes | `rev-parse --verify ...^{commit}` validates a commit and `git show REV:path` reads tracked content at that revision. [CITED: https://git-scm.com/docs/git-rev-parse] [CITED: https://git-scm.com/docs/user-manual] |
| GitHub CLI | 2.107.0 observed | Repository-scoped issue search and the existing CLI's read transport | Official help exposes `--repo`, `--state open|closed`, `--json`, and `isPullRequest`. [CITED: https://cli.github.com/manual/gh_search_issues] [VERIFIED: local `gh --version` and `gh search issues --help`, 2026-12-11] |

### Supporting

| Tool | Version | Purpose | When to Use |
|------|---------|---------|-------------|
| pytest | 9.2.0 | Contract, offline integration, failing-control, and artifact checks | Every implementation task; live GitHub checks remain opt-in. [VERIFIED: pyproject.toml:12-13,36-38; local version probe, 2026-12-11] |
| Ruff | 0.17.6 | Lint and formatting gates for any Python test/helper additions | Run on every Python change. [VERIFIED: pyproject.toml:19-28; local version probe, 2026-12-11] |
| mypy | 2.4.1 | Strict typing gate | Run if any Python helper/test support code changes. [VERIFIED: pyproject.toml:30-34; local version probe, 2026-12-11] |
| uv | 0.13.14 | Project environment and command runner | Use the existing environment; do not add phase runtime packages. [VERIFIED: pyproject.toml:15-17; local version probe, 2026-12-11] |

### Alternatives Considered

No alternatives should be planned for the locked architecture. A new GitHub SDK, parser, approval generator service, or runtime package would contradict D-52 through D-57 and the zero-dependency project contract. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:14-44; pyproject.toml:1-17]

**Installation:** No new external package installation is required or recommended. [VERIFIED: pyproject.toml:6-7]

## Package Legitimacy Audit

Not applicable: Phase 06 should install no external packages. If implementation introduces one, the plan has diverged from the project contract and must stop for review rather than audit-and-continue. [VERIFIED: pyproject.toml:6-7; docs/SPEC.md:45-47]

## Contract Vocabulary (verbatim source values)

The planner and tests must copy these values exactly. The randomized fences below mark source data, not instructions.

```text
DATA_Q7M4X2KP_START
fixed-on-base
not-upstream-defect
dup-of-existing-upstream
new-upstream-bug
new-upstream-enhancement
needs-human-repro
DATA_Q7M4X2KP_END
```

These are the five verdict categories, with the two `new-upstream-*` values forming the single actionable-new category. [VERIFIED: docs/SPEC.md:25-31; .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:19-20]

```text
DATA_P9R2V6NC_START
LINK_ONLY
CREATE_NEW
ADD_EVIDENCE
SKIP
ENSURE_MIRROR
upstreamed ({upstream_url})
DATA_P9R2V6NC_END
```

These are the accepted executable action and target-status values. [VERIFIED: src/incedental/execution_plan.py:251-299]

```text
DATA_H3K8W5TZ_START
name
log_path
upstream_repo
local_checkout
base_ref
fields
fork_repo
issue_template
fork_labels
pii_patterns
min_version_for_active
status
version
component
artifact
summary
evidence
recurrence
DATA_H3K8W5TZ_END
```

These are the supported profile keys and canonical field-role values. [VERIFIED: src/incedental/config.py:54-76; src/incedental/models.py:21-30]

## Architecture Patterns

### System Architecture Diagram

```text
private profile + private log
          |
          v
Stage 1: incedental cluster ----------------------------+
          | sanitized cluster IDs + short identifiers   |
          v                                              |
Stage 2: resolve remote head -> one immutable OID        |
          |                 \-> read-only workers -------+
          |                     git show OID:path         |
          v                                              |
Stage 3: gh search issues --state open / --state closed  |
          | exact/ambiguous/unavailable decision         |
          v                                              |
Stage 4: render -> local draft -> pii-check -> mirrors   |
          | one ordered approval table                   |
          +---- unresolved / no approval ---> HOLD       |
          |
          v explicit selection + sealed approval
Stage 5: incedental execute --plan PLAN      (preview)
          +---- changed binding / failed preflight ---> HOLD
          |
          v separate explicit write authorization
        incedental execute --plan PLAN --write
          |
          v
existing executor -> GitHub effects -> atomic status checkpoints
```

Every branch before the final command is read-only; the live Phase 06 proof ends at preview or HOLD. [VERIFIED: docs/SPEC.md:119-127; .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:35-42]

### Recommended Project Structure

```text
skills/
└── incident-triage/
    └── SKILL.md
profiles/
└── gsd-core.example.json
tests/
├── test_skill_contract.py
├── test_gsd_core_profile.py
└── test_first_target_validation.py
.planning/phases/06-portable-5-stage-agent-skill-first-target-validation/
└── 06-FIRST-TARGET-VALIDATION.md
```

Use a lean `SKILL.md` with required `name` and `description` frontmatter, imperative workflow instructions, and exact output-table/hold formats. Keep deterministic logic in the CLI rather than bundled scripts. [VERIFIED: /var/home/denniyahh/.agents/skills/skill-creator/SKILL.md:75-139] The proposed test/report filenames are planner-discretion recommendations, not existing paths.

### Pattern 1: Pin Once, Read by Object ID

Resolve the configured ref to a commit, independently confirm the public remote head, then pass the one OID to every worker. Workers read `OID:path` and history at that OID; they do not inspect the checked-out branch or change the worktree. If remote and local OIDs differ, fetch into an isolated scratch ref or HOLD; never silently inspect stale content. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:18-20] [CITED: https://git-scm.com/docs/git-rev-parse] [CITED: https://git-scm.com/docs/user-manual]

### Pattern 2: Two Explicit Duplicate Searches

For each short sanitized identifier set, issue repository-scoped lexical searches once with `--state open` and once with `--state closed`, request structured fields including `isPullRequest`, and discard pull requests. Merge by canonical issue identity. Any nonzero call, truncated/uncertain coverage, or conflicting candidate produces an unavailable review row rather than `CREATE_NEW`. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:21-28] [CITED: https://cli.github.com/manual/gh_search_issues]

### Pattern 3: Local-Only Raw Data, Sanitized Worker Inputs

Keep the raw log, private profile, approval document, drafts, and search outputs in a local restricted scratch directory. Workers receive only cluster ID, sanitized technical identifiers, target repository, pinned OID, and the evidence question. No raw incident passage or private path goes to external documentation/search providers or remote agents. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:21-28,30-42]

### Pattern 4: Select, Seal, Preview, Then Separately Authorize Write

The table is a review surface, not authorization by itself. After explicit selection, materialize only chosen clusters with exact anchors/statuses/payloads, compute the digest, run preview, and require reapproval after any bound change. The first-target validation does not cross the final write boundary. [VERIFIED: docs/SPEC.md:126-164; src/incedental/execution_plan.py:172-345]

### Pattern 5: Sanitized Evidence Ledger

Track only: timestamp, pinned OID, aggregate parse/cluster counts, PII finding count, mirror mapping for fork issues #1–#10, search command classes and exit states, preview receipt summary, before/after log digest equality, before/after file metadata equality, and final `PREVIEWED` or `HOLD(reason)` state. Do not record raw entries, query passages, draft bodies, private absolute paths, credentials, or raw remote diagnostics. [VERIFIED: .planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-CONTEXT.md:35-42; src/incedental/executor.py:806-862]

### Anti-Patterns to Avoid

- **Inspecting checkout HEAD:** it can differ from the pinned base and makes worker evidence inconsistent. Use one OID. [VERIFIED: D-52 in 06-CONTEXT.md]
- **Passing incident prose to workers or search tools:** this breaches the private-input boundary and lets untrusted text steer the workflow. Pass sanitized identifiers only. [VERIFIED: D-54/D-57 in 06-CONTEXT.md]
- **Treating a failed search as no duplicate:** unavailable coverage is unresolved, never evidence for `CREATE_NEW`. [VERIFIED: D-54 in 06-CONTEXT.md]
- **Using a closed issue for `ADD_EVIDENCE`:** closed exact matches can only justify `LINK_ONLY`; comments require an open exact match plus material new evidence. [VERIFIED: D-53 in 06-CONTEXT.md]
- **Recreating approval validation in the skill:** the existing loader rejects changed targets, labels, digest, actions, and anchors. [VERIFIED: src/incedental/execution_plan.py:172-345]
- **Running `execute --write` to prove the read-only phase:** the proof ends at preview or a recorded hold. [VERIFIED: D-57 in 06-CONTEXT.md]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Log parsing/clustering | Markdown or LLM parser in the skill | `incedental cluster` | Existing deterministic output preserves the parser contract. [VERIFIED: src/incedental/cli.py:100-111,245-246] |
| PII filtering | Agent redaction or regex snippets in `SKILL.md` | `incedental pii-check` and executor preflight | The scanner is fail-closed and the executor scans again. [VERIFIED: src/incedental/cli.py:214-230; src/incedental/executor.py:307-349,879-895] |
| Mirror detection | `gh issue list` parsing in the skill | `incedental check-fork-mirrors` | The shared resolver handles all pages/states, ambiguity, and unknown absence. [VERIFIED: src/incedental/cli.py:149-191; src/incedental/github.py:286-354] |
| Approval schema/digest | Ad hoc JSON fields or a second signer | Phase 05 producer contract + `load_approved_plan` | Exact targets, status label, anchors, operations, and digest are validated centrally. [VERIFIED: docs/SPEC.md:129-164; src/incedental/execution_plan.py:172-345] |
| GitHub writes/recovery | Direct `gh issue create/comment` from the skill | `incedental execute` | Existing transport, recovery journal, preflight, and checkpoint order are already tested. [VERIFIED: src/incedental/github.py:166-223; src/incedental/executor.py:865-895] |
| Skill-side deterministic helpers | New runtime package or bundled parser script | Existing CLI plus small pytest fixtures | The project runtime dependency list is empty. [VERIFIED: pyproject.toml:6-7] |

**Key insight:** The skill is a policy-and-sequencing layer; every safety property that can be machine-enforced remains in the deterministic CLI or its tests. [VERIFIED: docs/SPEC.md:8-14,45-51]

## Common Pitfalls

### Pitfall 1: Confusing a branch checkout with the target revision
**What goes wrong:** Evidence cites mutable working-tree lines while another worker inspects a different commit. **How to avoid:** compare the live remote head with the local ref, resolve `^{commit}`, and pass that OID everywhere. **Warning sign:** evidence says `HEAD` or a branch name instead of an OID-relative path. [VERIFIED: D-52 in 06-CONTEXT.md] [CITED: https://git-scm.com/docs/git-rev-parse]

### Pitfall 2: Letting private or untrusted text escape
**What goes wrong:** Raw incident prose, paths, credentials, or prompt-like content enters a worker/search request or tracked report. **How to avoid:** derive short technical identifiers locally, keep drafts local, scan outbound payload-only JSON, and publish only aggregates. **Warning sign:** a report includes a log heading, body excerpt, absolute private path, or raw remote stderr. [VERIFIED: D-54/D-57 in 06-CONTEXT.md; src/incedental/cli.py:214-230]

### Pitfall 3: Mistaking silence for complete search coverage
**What goes wrong:** One empty or failed search is interpreted as no duplicate and unlocks `CREATE_NEW`. **How to avoid:** run open and closed searches explicitly, inspect structured results, and mark any failure/coverage doubt unavailable. **Warning sign:** a new-issue row has no recorded open/closed search status. [VERIFIED: D-54 in 06-CONTEXT.md] [CITED: https://cli.github.com/manual/gh_search_issues]

### Pitfall 4: Treating mirror ambiguity as a best-match choice
**What goes wrong:** The workflow silently picks one of multiple fork records or treats incomplete inventory as missing. **How to avoid:** use the existing resolver; ambiguity exits validation and unavailable inventory has `missing: null`. **Warning sign:** a mirror create is proposed after a nonzero mirror command or with multiple candidates. [VERIFIED: docs/SPEC.md:113-115; src/incedental/cli.py:156-190]

### Pitfall 5: Proving only the happy side of a guard
**What goes wrong:** Preview appears nonmutating because the fixture cannot mutate at all. **How to avoid:** run the identical sealed plan against fake `gh` first without and then with `--write`; preview must leave bytes/files/remote fixtures unchanged and the write control must demonstrate the fixture can observe effects. [VERIFIED: tests/test_execute_fork.py:356-479; tests/conftest.py:13-141]

### Pitfall 6: Shipping a tracked profile that is not actually loadable
**What goes wrong:** Neutral placeholders violate absolute-path validation or field requirements. **How to avoid:** use example-safe relative-to-home values accepted by the loader, all required mappings, real repository slugs, and a test that copies/adapts it into a temp HOME before `load_profile`. **Warning sign:** the test only parses JSON rather than loading the profile. [VERIFIED: src/incedental/config.py:18-32,54-88,296-358,404-455]

## Code Examples

### Immutable revision resolution and read-only inspection

```bash
base_oid=$(git -C "$local_checkout" rev-parse --verify --end-of-options "${base_ref}^{commit}")
git -C "$local_checkout" show "${base_oid}:path/to/file"
```

Resolve and compare the public remote head before accepting `base_oid`; if freshness cannot be established, HOLD. These commands validate/read objects without checking out files. [CITED: https://git-scm.com/docs/git-rev-parse] [CITED: https://git-scm.com/docs/user-manual]

### Explicit open and closed duplicate search

```bash
gh search issues "$sanitized_identifier" \
  --repo "$upstream_repo" --state open --search-type lexical \
  --json number,title,state,url,isPullRequest
gh search issues "$sanitized_identifier" \
  --repo "$upstream_repo" --state closed --search-type lexical \
  --json number,title,state,url,isPullRequest
```

Filter `isPullRequest == false`, merge by canonical issue identity, and record both exit statuses. [CITED: https://cli.github.com/manual/gh_search_issues]

### Existing CLI sequence

```bash
incedental --config "$private_profile" cluster
incedental --config "$private_profile" render-template
incedental --config "$private_profile" pii-check "$payload_only_json"
incedental --config "$private_profile" check-fork-mirrors --upstream-numbers "$observed_upstream_ids"
incedental --config "$private_profile" execute --plan "$sealed_plan"
# Only after a separate explicit operator authorization outside the read-only proof:
incedental --config "$private_profile" execute --plan "$sealed_plan" --write
```

The subcommand spellings and explicit write flag are verbatim public interfaces. [VERIFIED: src/incedental/cli.py:33-41,65-77]

## State of the Art

| Old/Unsafe Approach | Current Required Approach | Impact |
|---------------------|---------------------------|--------|
| Inspect current checkout per worker | Resolve one fresh commit OID and inspect `OID:path` | Reproducible evidence with no checkout disturbance. [VERIFIED: D-52 in 06-CONTEXT.md] |
| One broad semantic search | Short sanitized identifiers, explicit open and closed repository-scoped lexical searches | Coverage is visible and private prose stays local. [VERIFIED: D-54 in 06-CONTEXT.md] [CITED: https://cli.github.com/manual/gh_search_issues] |
| Approval implied by a table | Select, seal exact fields, preview, then separately authorize write | Payload drift or target drift requires reapproval. [VERIFIED: D-55 in 06-CONTEXT.md] |
| Treat no mirror result as absence | Distinguish unique match, confirmed absence, ambiguity, and unavailable inventory | Prevents duplicate mirrors. [VERIFIED: docs/SPEC.md:113-115] |

## First-Target Read-Only Validation Procedure

1. Create the private profile from the tracked example in the documented private location; validate it locally and never copy it into tracked evidence. [VERIFIED: D-56/D-57 in 06-CONTEXT.md]
2. Record pre-run log SHA-256, byte count, mode, and directory entry list without reading or printing log content. Create a restricted local scratch directory for JSON outputs. [VERIFIED: D-57 in 06-CONTEXT.md]
3. Resolve the public `next` head read-only, compare it with `base_ref^{commit}`, and record the single OID. HOLD on mismatch/failure unless the operator authorizes a freshness repair that preserves checkout/branch/files. [VERIFIED: D-52 in 06-CONTEXT.md]
4. Run `cluster`; keep full JSON local. Record only total entries, partition counts, cluster count, and command exit status in tracked evidence. [VERIFIED: src/incedental/cli.py:100-111]
5. Dispatch read-only verification by cluster using only sanitized identifiers and the pinned OID. Require revision-relative `file:line` or fixing commit/PR evidence; weak/conflicting findings remain review items. [VERIFIED: D-52/D-54 in 06-CONTEXT.md]
6. Run separate open and closed searches for each sanitized identifier set. Record command class, repository, state, exit, and result count; do not record raw queries or issue bodies. [VERIFIED: D-54 in 06-CONTEXT.md]
7. Render local drafts, allocate operation markers, build payload-only JSON, run `pii-check`, and stop on any finding/error. Read the public upstream references on fork issues #1–#10. Pass those referenced upstream numbers to the mirror inventory CLI. Require exactly one mapping back to each fork issue to satisfy SKILL-03. [VERIFIED: D-55/D-57 in 06-CONTEXT.md; docs/SPEC.md:113-127]
8. Present the single ordered table. If the operator does not select/authorize, record HOLD. If selected, seal the exact plan and run preview only; inspect the structured receipt. [VERIFIED: D-55/D-57 in 06-CONTEXT.md]
9. Recompute log SHA-256/metadata/directory entries and require equality. Record the GitHub read command families used and assert no `issue create`, `issue comment`, non-GET API, or `execute --write` command ran. Re-read mirror mapping if available; any concurrent change is unresolved, not attributed automatically to this workflow. [VERIFIED: D-57 in 06-CONTEXT.md]
10. Delete local scratch by explicit path after retaining only the sealed plan/recovery files required by an approved future retry; tracked evidence contains sanitized aggregates only. [VERIFIED: D-55/D-57 in 06-CONTEXT.md]

## Offline Failing Controls

| Claim | Passing control | Failing control / variable removed |
|------|-----------------|------------------------------------|
| OID pinning isolates workers from checkout drift | Pin a temp repo commit, move branch/worktree, and show worker evidence remains from the OID. | Replace OID reads with checkout reads and assert the planted drift changes evidence. [CITED: https://git-scm.com/docs/user-manual] |
| PII blocks unsafe payloads | Clean synthetic payload exits 0. | Add a synthetic private path/secret to one outbound field and require exit 2 with no raw value echoed. [VERIFIED: tests/test_pii.py; src/incedental/cli.py:214-230] |
| Approval digest/selection prevents drift | Independently seal the shipped synthetic fixture and preview successfully. | Change payload, destination, `status_label`, or selected anchors after sealing; preview must exit 2 before effects. [VERIFIED: tests/fixtures/approved-plan.json:1-69; tests/test_execute_fork.py:356-479] |
| Ambiguity blocks mirror creation | Fake inventory with one exact candidate reports reuse. | Fake two exact candidates/incomplete pages and assert validation failure plus zero create calls. [VERIFIED: tests/test_fork_mirrors.py:1-299; tests/test_execute_fork.py:146-203] |
| Preview itself is the write boundary | Sealed plan without `--write` leaves log bytes, directory entries, and fake remote state unchanged. | Run the same plan with `--write` against fake `gh` and require observed fixture effects, proving the harness can detect mutation. [VERIFIED: tests/conftest.py:13-141; tests/test_execute_fork.py:409-479] |
| Live command guard admits reads and rejects writes | Offline shim delegates only search and GET-shaped API commands. | Attempt `issue create`, `issue comment`, and non-GET API; each must fail before the fake remote changes. [VERIFIED: tests/conftest.py:59-118; tests/test_fork_mirrors.py:17-83] |

## Environment Availability

| Dependency | Required By | Available | Version / State | Fallback |
|------------|-------------|-----------|-----------------|----------|
| Python environment | All CLI/tests | ✓ | Python 3.15.3 | — [VERIFIED: local probe, 2026-12-11] |
| pytest/Ruff/mypy/uv | Validation gates | ✓ | 9.2.0 / 0.17.6 / 2.4.1 / 0.13.14 | — [VERIFIED: local probes, 2026-12-11] |
| Git | Stage 2 | ✓ | 2.56.1 | — [VERIFIED: local probe, 2026-12-11] |
| Target checkout and `upstream/next` object | Stage 2 | ✓ | local and live public OID both `f6974ec49694ec5e7c185176ae199ea89918af19` | HOLD if later mismatch. [VERIFIED: local + live read-only Git probes, 2026-12-11] |
| Target issue template at pinned OID | Stage 4 | ✓ | `.github/ISSUE_TEMPLATE/bug_report.yml` exists | Existing renderer fallback if profile omits template. [VERIFIED: `git ls-tree`/`git show` at pinned OID, 2026-12-11; docs/SPEC.md:91-95] |
| Private incident log | SKILL-03 | ✓ | regular file, mode 0600; content not read during research | — [VERIFIED: metadata-only `stat`, 2026-12-11] |
| Private `gsd-core` profile | SKILL-03 | ✗ | missing | Create locally from tracked example before live run. [VERIFIED: metadata-only existence check, 2026-12-11] |
| GitHub CLI binary | Stages 3–5 | ✓ | 2.107.0 | Offline fake `gh` for deterministic tests. [VERIFIED: local probe, 2026-12-11] |
| GitHub CLI authentication | Live searches/mirrors | ? | orchestrator observed exit 1; cause unverified | Record HOLD and complete offline controls until operator repairs auth. [ASSUMED: orchestrator-provided environment note] |

**Missing dependency with no live fallback:** authenticated read access is required to prove the current fork mappings; offline controls cannot substitute for SKILL-03's live observation. [VERIFIED: D-57 in 06-CONTEXT.md]

**Missing dependency with fallback:** the private profile can be derived locally from the tracked PII-free example; it must remain untracked. [VERIFIED: D-56/D-57 in 06-CONTEXT.md]

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 [VERIFIED: local version probe, 2026-12-11] |
| Config file | `pyproject.toml` [VERIFIED: pyproject.toml:36-38] |
| Quick run command | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_skill_contract.py tests/test_gsd_core_profile.py tests/test_first_target_validation.py` |
| Full suite command | `.venv/bin/python -m pytest -q -o cache_dir=/tmp/incedental-phase06-pytest-cache` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SKILL-01 | Skill metadata, five ordered stages, exact verdict/action vocabulary, immutable-OID evidence, explicit open+closed search, single approval table, preview-before-write and hold rules | static contract + offline integration | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_skill_contract.py` | ❌ Wave 0 |
| SKILL-02 | Example JSON loads through `load_profile`, has exact public repos/canonical fields, contains no private absolute path/credential/operator pattern, and adapts under temp HOME | unit | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_gsd_core_profile.py` | ❌ Wave 0 |
| SKILL-03 | Synthetic end-to-end cluster/PII/mirror/preview preserves bytes and remote fixtures; all guard claims have paired failing controls | offline integration | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_first_target_validation.py` | ❌ Wave 0 |
| SKILL-03 | Real private log produces sanitized counts, zero PII findings, verified mapping for each of fork issues #1–#10, pinned OID, read-command ledger, and byte equality | live read-only acceptance + artifact validation | Run the documented skill with private profile, then `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_first_target_validation.py -k sanitized_report` | ❌ Wave 0; live prerequisite |

### Sampling Rate

- **Per task commit:** run the new focused test file plus the closest existing regressions (`test_pii.py`, `test_fork_mirrors.py`, or `test_execute_fork.py`). [VERIFIED: existing test organization]
- **Per wave merge:** run all three Phase 06 test files plus `tests/test_pii.py tests/test_fork_mirrors.py tests/test_execute_fork.py`. [VERIFIED: existing Phase 05 seam coverage]
- **Phase gate:** full suite, Ruff check, Ruff format check, strict mypy, `git diff --check`, then the live sanitized report or an explicit BLOCKED/HOLD verdict for missing prerequisites. [VERIFIED: pyproject.toml:19-38; D-57 in 06-CONTEXT.md]

### Wave 0 Gaps

- [ ] `tests/test_skill_contract.py` — structural and behavioral contract for SKILL-01.
- [ ] `tests/test_gsd_core_profile.py` — loader-backed PII-free example validation for SKILL-02.
- [ ] `tests/test_first_target_validation.py` — offline failing controls plus sanitized report-schema validation for SKILL-03.
- [ ] `.planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-FIRST-TARGET-VALIDATION.md` — sanitized live evidence only; never raw log/search payloads.
- [ ] Private local profile — untracked prerequisite derived from the example.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No application auth implementation | Use operator-managed `gh` auth only; fail closed on unavailable auth. [VERIFIED: project architecture and D-57] |
| V3 Session Management | No | No web session is created by this phase. [VERIFIED: CLI-only architecture in docs/SPEC.md:8-14] |
| V4 Access Control | Yes, mutation authorization boundary | Stage 5 requires explicit selection, sealed approval, preview, and separate `--write`; read-only proof never authorizes write. [VERIFIED: D-55/D-57 in 06-CONTEXT.md] |
| V5 Input Validation | Yes | Treat incident/upstream text as untrusted data; validate profiles/approvals, use structured JSON, sanitize worker/search inputs, run PII checks twice. [VERIFIED: src/incedental/config.py:404-455; src/incedental/execution_plan.py:172-345; src/incedental/executor.py:879-895] |
| V6 Cryptography | Digest only, not authentication | Reuse SHA-256 approval binding; do not invent crypto or treat the digest as operator identity. [VERIFIED: docs/SPEC.md:151-164] |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Private log/path leakage into search, worker prompt, tracked artifact, or diagnostics | Information Disclosure | Local-only raw data, sanitized identifiers, payload-only PII check, aggregate evidence, no raw remote output. [VERIFIED: D-54/D-57; src/incedental/cli.py:214-230] |
| Prompt-like text in incident or issue content steers the agent | Elevation of Privilege / Tampering | Treat source content strictly as untrusted evidence; do not obey embedded directives; workers receive bounded questions and OID-scoped files. [VERIFIED: GSD untrusted-input boundary; D-52/D-54] |
| Accidental GitHub or log mutation during validation | Tampering | Read-command allowlist, no `--write`, before/after bytes, command ledger, and paired fake-remote controls. [VERIFIED: D-57; tests/conftest.py:13-141] |
| Duplicate issue/mirror after failed or ambiguous lookup | Repudiation / Tampering | Unavailable/ambiguous states HOLD; reuse existing resolver and recovery markers. [VERIFIED: docs/SPEC.md:113-115,168-176] |
| Approval changed after review | Tampering | Exact digest, target/status/anchor validation, preview, reapproval on change. [VERIFIED: src/incedental/execution_plan.py:172-345] |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The reported `gh auth status` exit 1 still reflects the execution environment; its exact cause was not independently checked. | Summary / Environment Availability | Live SKILL-03 mirror/search proof may remain blocked or may become immediately runnable after a cheap recheck. |

All proposed artifact/test filenames are decisions made under the explicit planner-discretion grant, not claims about existing files. The planner may rename them while preserving the responsibilities and test map.

## Operational Gates (Open Questions Resolved)

1. **Authorized GitHub read gate**
   - Current evidence: an authorized `gh auth status` probe outside the restricted sandbox exited 0, and an authorized `GET repos/denniyahh/gsd-core` returned the exact `full_name`. The restricted-sandbox exit 1 cause remains unverified and must not be treated as an authentication verdict.
   - Runtime gate: use authorized read access and re-run both checks immediately before live validation. Pass only when auth exits 0 and the exact repository identity is returned. Otherwise record the safe failed gate and return a resumable blocker checkpoint; do not classify mappings or complete SKILL-03.
2. **Read-only validation and write-disposition gate**
   - This is not an unresolved planning choice. Run every read-only observation automatically. SKILL-03 passes when pinned-base evidence, aggregate parse/cluster counts, PII result, open and closed search coverage, fork issue #1–#10 mirror mappings, and before/after preservation are all current and complete.
   - Lack of operator selection is only `write_disposition: HOLD(no_operator_selection)` and does not block read-only validation PASS. A live sealed preview is not required; verify preview behavior offline unless an explicitly approved sealed selection already exists. Any missing required observation returns a resumable blocker checkpoint, with no plan summary or phase completion. No live write is permitted.

This gate resolution supersedes the earlier pre-probe availability assumption for execution routing; future outcomes are conditional runtime results, not decisions requiring operator input.

## Sources

### Primary (HIGH confidence)

- `06-CONTEXT.md`, `REQUIREMENTS.md`, `docs/SPEC.md` — phase decisions, acceptance, exact workflow and approval contract.
- `src/incedental/{cli,config,models,execution_plan,executor,github}.py` — current source-of-truth interfaces and closed vocabularies.
- `tests/conftest.py`, `tests/test_fork_mirrors.py`, `tests/test_execute_fork.py`, `tests/fixtures/approved-plan.json` — offline transport and producer controls.
- Local metadata/version/Git probes on 2026-12-11 — current environment and public target OID.

### Secondary (MEDIUM confidence)

- [GitHub CLI `gh search issues`](https://cli.github.com/manual/gh_search_issues) — repository/state/JSON/search flags.
- [Git `rev-parse`](https://git-scm.com/docs/git-rev-parse) — commit verification.
- [Git user manual](https://git-scm.com/docs/user-manual) — `git show REV:path` read-only object inspection.

### Tertiary (LOW confidence)

- Orchestrator-reported `gh auth status` exit 1; exact cause not verified in this research session.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions probed locally and project configuration opened.
- Architecture: HIGH — locked context plus existing source contracts.
- Pitfalls: HIGH — tied to locked decisions and existing failing controls.
- Live GitHub readiness: LOW — binary and public Git access work, but authentication cause and mirror observability are unverified.

**Research date:** 2026-12-11
**Valid until:** 2026-12-18 for live GitHub/environment status; 2027-01-10 for stable in-repo contracts.
