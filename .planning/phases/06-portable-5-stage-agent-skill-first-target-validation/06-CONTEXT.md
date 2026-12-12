# Phase 06 — Portable 5-Stage Agent Skill & First Target Validation

**Gathered:** 2026-12-11
**Status:** Ready for planning
**Decision owner:** Codex, using the operator-invoked `--auto` mode

<domain>
## Phase Boundary

Deliver the portable `incident-triage` skill, a PII-free example profile for `gsd-core`, and a read-only run against the real incident log and fork mirrors. The run must exercise the existing Incedental CLI and verify that the log bytes and remote records are preserved. SKILL-01 through SKILL-03 define acceptance.
</domain>

<decisions>
## Implementation Decisions

### Base revision and evidence

- **D-52:** Resolve the configured `base_ref` to a fresh, immutable commit once per run. Each read-only verification worker uses that same revision and cites a revision-relative file and line or a fixing commit/PR with evidence that the fix is present at the pinned base. The operator's checkout, branch and working files are preserved. Failed freshness checks or weak evidence leave the affected work unresolved.
- **D-53:** Preserve the five verdict categories in `docs/SPEC.md`, using `new-upstream-bug` and `new-upstream-enhancement` as the two exact values for the actionable-new category. Stage 2 records the code finding and Stage 3 resolves upstream identity before a verdict can justify a write. Unverified or conflicting matches are review items and stay out of the executable selection. A closed exact match can support `LINK_ONLY`. A comment requires an open exact match and materially new evidence.

### Search, drafting and approval

- **D-54:** Build repository-scoped open and closed search queries from short, sanitized technical identifiers. Keep raw incident passages and private paths local. Treat failed searches or uncertain coverage as unresolved. Use the existing all-state mirror inventory for known upstream IDs and surface ambiguities for review.
- **D-55:** Present one ordered table with cluster IDs, entry counts, evidence, verdict, upstream and fork actions, and a visible reason for unavailable actions. Screen exact outbound payloads, with recovery markers already present, before showing them for approval. After explicit selection and write authorization, use the Phase 05 select-and-seal contract, including the exact `status_label` and expected raw status of each chosen anchor. Preview the sealed artifact before write. Reapproval is required if any bound material changes. Preserve the sealed artifact and recovery state across retries.

### Example profile and first-target proof

- **D-56:** Ship the repository slugs and canonical field mappings in a loadable example. Use neutral relative paths and example-safe settings for machine-specific fields and document how to adapt a private local copy. Keep private paths, credentials, and operator-specific patterns out of the tracked profile and evidence.
- **D-57:** Use a private local profile for the first-target run. Capture sanitized counts, the pinned revision, scan results, and the observed public upstream mappings for fork issues #1–#10. Verify byte-for-byte log preservation and record which GitHub read operations ran. The run ends with preview or a recorded hold before write. Missing live prerequisites or unobservable mappings are reported as blocked. Use deterministic offline controls for approval, PII, duplicate ambiguity, and the write boundary.

### Planner discretion

Choose the host-neutral wording for worker dispatch, the local artifact layout and the test organization. Reuse the existing CLI interfaces and the Phase 05 receipt contract.
</decisions>

<canonical_refs>
## Canonical References

**Read these before planning or implementing.**

- `.planning/ROADMAP.md` and `.planning/REQUIREMENTS.md` define SKILL-01 through SKILL-03.
- `docs/SPEC.md` defines the verdict taxonomy, portable workflow, example profile fields, version 1 approval envelope, and recovery behavior.
- `.planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md` defines the binding, mirror and recovery decisions.
- `.planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-03-SUMMARY.md` records the mirror CLI and approval producer coverage.
- `.planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-VERIFICATION.md` defines the offline coverage and the live boundary.
- `tests/fixtures/approved-plan.json` and `tests/test_execute_fork.py` show how an independent producer exercises both public CLI entry points.
</canonical_refs>

<code_context>
## Existing Code Insights

- `src/incedental/cli.py` is the public entry point for clustering, rendering, screening, mirror lookup and execution.
- `src/incedental/github.py` owns the existing all-page, all-state mirror resolver. `src/incedental/pii.py` scans decoded outbound strings.
- `src/incedental/execution_plan.py` validates the envelope and digest. `src/incedental/executor.py` owns preflight, recovery and cluster checkpoints.
- MemPalace drawers `drawer_incedental_general_2789dc2e9c2367b6eb4946ad` and `drawer_incedental_milestones_56ff14f752c6b4141f53136d` surfaced the existing producer fixture and its outbound-path and payload-change controls. The source and Phase 05 records carry the current contract.
</code_context>

<specifics>
## Specific Ideas

The validation evidence should let an operator distinguish a confirmed existing mirror, a confirmed absence, and an unresolved lookup without including raw incident prose.
</specifics>

<deferred>
## Deferred Ideas

None recorded.
</deferred>
