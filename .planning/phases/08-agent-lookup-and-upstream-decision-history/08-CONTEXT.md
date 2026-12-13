# Phase 08 — Agent Lookup and Upstream Decision History Context

**Gathered** 2026-12-13
**Status** Ready for planning

<domain>
## Phase Boundary

Deliver the portable local agent workflow for an optional, bounded project and version-aware briefing, read-only lookup, human and structured inspection, and sourced upstream decision history. Phase 08 covers AGT-01, AGT-02, AGT-04, AGT-05, and HIS-01 through HIS-03. Phase 07 owns intake identity and replay. Phase 09 owns remote GitHub publication, and Phase 10 owns overnight processing.

</domain>

<decisions>
## Implementation Decisions

### Lookup and skill behavior

- **D-01:** Check early once the agent can name the dependency and supply a concrete clue such as the failing operation, diagnostic, or issue reference.
- **D-02:** Show a bounded shortlist and the evidence needed to distinguish candidates. Withhold issue-specific guidance until applicability is confirmed.
- **D-03:** Report that the lookup is unavailable, keep the failed check visible for later publication handling, and continue local diagnosis.
- **D-04:** Record a linked occurrence after actually observing the failure even if the workaround succeeds. A briefing or exploratory lookup creates no occurrence.

### Recording upstream decisions

- **D-05:** Use a dedicated local command keyed by stable issue ID. Require source, decision date, disposition and rationale. Optionally include a screened excerpt or separately scoped workaround.
- **D-06:** Show both sources and dates and flag the conflict. Withhold suppression based on the disputed decision until it is resolved.
- **D-07:** Require explicit attribution distinguishing maintainer statements from operator inferences. Use an inference as a lead. Suppression requires a sourced applicable decision.
- **D-08:** Keep the source and screened paraphrase. Make a screened verbatim excerpt optional. Reject unsafe submissions and allow a safe resubmission.

### Reopening a suppressed recurrence

- **D-09:** Reassess on evidence material to the prior rationale or applicability, such as an out-of-scope version, a reproducibly different failure, or newly sourced upstream guidance.
- **D-10:** Keep the observation pending and include the prior issue as a candidate. Show the prior rationale and changed evidence. Wait for enough evidence to confirm association or a distinct issue.
- **D-11:** Keep the applicable workaround active and show where the fix exists. Recommend upgrading only when a release containing the fix is known and relevant to the installed version.
- **D-12:** Return a concise suppression reason, issue ID, dated source, and next action, including the applicable workaround when available. Make the full decision timeline available through inspection.
### Planner discretion

The roadmap and PRD define the optional briefing requirements. Select the local dependency evidence, bounds, and presentation during planning within those requirements. Choose the CLI flag names, JSON representation, schema layout, and query design. Preserve Phase 07 stable IDs, immutable receipts, private SQLite storage, and screening before persistence.

</decisions>

<canonical_refs>
## Canonical References

Downstream agents should read these before planning or implementation.

- `.planning/ROADMAP.md` defines the Phase 08 boundary and five success criteria.
- `.planning/REQUIREMENTS.md` defines AGT-01, AGT-02, AGT-04, AGT-05, and HIS-01 through HIS-03.
- `.planning/PROJECT.md` defines the product baseline and implementation constraints.
- `docs/MVP-PRD.md` defines the local workflow, upstream disposition defaults, and acceptance scenarios.
- `.planning/phases/07-sqlite-intake-and-duplicate-detection/07-CONTEXT.md` defines intake, recurrence, provenance, and privacy decisions that carry forward.
- `.planning/phases/07-sqlite-intake-and-duplicate-detection/07-VERIFICATION.md` records the verified recurrence matching, version, replay, and installed CLI behavior.
- `skills/incident-triage/SKILL.md` documents the existing profile-based, approval-gated triage flow.
- `src/incedental/cli.py`, `src/incedental/intake_store.py`, `src/incedental/intake_match.py`, `src/incedental/intake_db.py`, and `src/incedental/pii.py` provide entry points and reusable local primitives.

</canonical_refs>

<code_context>
## Existing Code Insights

- `src/incedental/cli.py` routes local `log` through profile-optional dispatch. The existing `skills/incident-triage/SKILL.md` covers profile-based batch triage and supplies portability and evidence-handling patterns.
- `src/incedental/intake_store.py` separates receipt replay, candidate selection, transactional submission, and applicable guidance. `src/incedental/intake_match.py` resolves candidate evidence and version applicability.
- `src/incedental/intake_db.py` owns the private versioned SQLite store and already represents scoped issue guidance. Phase 07 screens received values before persistence and screens applicable guidance before returning it.
- Operators and agents need distinct outcomes for unavailable lookup, no match, uncertain candidates, and confirmed applicable guidance. Phase 07 makes the corresponding distinction between pending observations and confirmed occurrences.

</code_context>

<specifics>
## Specific Ideas

- A sourced rejection can suppress an equivalent repeat report while the installed version still needs its workaround.
- Two unresolved decisions for the same scope retain both dates and sources. Pause suppression that relies on the disputed decision.

</specifics>

<deferred>
## Deferred Ideas

The three selected areas stayed within Phase 08. Briefing details follow the roadmap and PRD. Remote publication, overnight processing, and legacy migration follow the later phases in the roadmap.

</deferred>
