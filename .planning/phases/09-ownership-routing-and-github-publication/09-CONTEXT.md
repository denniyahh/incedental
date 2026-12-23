# Phase 09: Ownership Routing and GitHub Publication - Context

**Gathered:** 2026-12-21
**Status:** Ready for planning

<domain>
## Phase Boundary

Give an agent undertaking an authorized personal dependency fix a verified GitHub issue before editing. Route other observations to the appropriate local queue. Provide the duplicate checks, publication safeguards and recovery behavior that the overnight processor will reuse. Covers OWN-01 through OWN-04, DUP-04 and BAT-04.
</domain>

<decisions>
## Implementation Decisions

### Immediate fix handoff

- **D-01:** Keep `incedental log` offline. Provide a dedicated operation keyed by stable local issue ID to obtain the required issue for an immediate personal fix.
- **D-02:** Return the verified GitHub number and URL, attribution status and whether the issue was created or reused. Persist the link in SQLite so overnight processing can reuse it.
- **D-03:** Enforce the target's issue-before-fix and attribution rules. If the agent cannot establish a qualifying issue, block the fix and return a safe reason and concrete next action.

### Ownership and filing authority

- **D-04:** Use an operator-controlled registry keyed by repository. Classify targets as personal, third-party or unknown. A reporting project or personal fork cannot establish ownership of a dependency.
- **D-05:** Give filing, commenting and immediate remediation independent permissions. An immediate fix also requires authorization from the current task. Recording an observation grants no authority.
- **D-06:** Queue personal observations without an immediate fix and all third-party observations for overnight processing. Keep unknown or ambiguous targets local until both destination and authority are established.
- **D-07:** Allow routine eligible filing under standing policy without another prompt. For every outbound action verify destination, evidence and contribution rules, screen the exact payload including its marker, and bind the authorizing actor or rule to the action and content. Revalidate any change to destination, policy, authorization or payload.

### Duplicate decisions

- **D-08:** Group candidates and check applicable rejections and open and closed issues and PRs before expensive investigation. Investigate each unresolved problem once and share findings across occurrences. Preserve distinct evidence and pending matches.
- **D-09:** Reuse confirmed open issues. For closed issues check disposition and applicability. Suppress equivalent reports with a sourced, applicable rejection and return the rationale. Reassess material changes using Phase 08 policy.
- **D-10:** Link matching open PRs and assess coverage. For merged PRs verify the affected version and whether a released fix covers it. A PR alone cannot satisfy a required issue. Hold unresolved matches for reconciliation.
- **D-11:** Defer creation on incomplete search coverage. Repeat duplicate checks immediately before filing a verified novel defect. Stop creation if a duplicate appears and retain the match.

### Interrupted filing

- **D-12:** Before sending, persist intent, destination, exact screened payload, authorization and an opaque operation identifier in SQLite. Include the corresponding recovery marker in the issue body. Keep private diagnostics separate from explicitly publishable text.
- **D-13:** Reconcile interrupted actions before any further write. Verify the recorded URL or locate the marker in the expected repository. Adopt one verified result and atomically record the link and outcome.
- **D-14:** When a write may have succeeded, missing, ambiguous or unverifiable evidence leaves the operation pending. Report the reason and recovery action. Never blindly repeat creation on a timeout.

### Planner discretion

Choose command spelling, response fields, registry representation, database layout and internal implementation within these contracts. Keep the Python standard library and authenticated `gh` baseline.
</decisions>

<canonical_refs>
## Canonical References

- `.planning/ROADMAP.md` — Phase 09 success criteria and Phase 10 handoff.
- `.planning/REQUIREMENTS.md` — OWN-01 through OWN-04, DUP-04 and BAT-04.
- `docs/MVP-PRD.md` — Ownership, upstream decisions and MVP acceptance scenarios.
- `.planning/PROJECT.md` — Runtime and publication constraints.
- `.planning/phases/07-sqlite-intake-and-duplicate-detection/07-CONTEXT.md` — Stable receipts, private evidence and matching.
- `.planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md` — Applicable decisions and reassessment.
- `.planning/phases/08-agent-lookup-and-upstream-decision-history/08-LEARNINGS.md` — Historical receipts and current authority.
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable assets

- `src/incedental/github.py` provides `prepare_create`, `create_issue` and `reconcile_create`. Its recovery listing filters PRs. Duplicate search must cover both issues and PRs.
- `src/incedental/decisions.py` provides `evaluate_decision_policy` for current applicability and suppression.

### Established patterns

- Preserve immutable receipts in `src/incedental/intake_store.py`. Evaluate current authority when acting. The existing file journal in `src/incedental/journal.py` illustrates recovery for legacy logs. SQLite owns the new action history.

### Integration points

- Connect the dedicated operation through `src/incedental/cli.py` and describe the agent handoff in `skills/incident-triage/SKILL.md`. Reuse screening in `src/incedental/pii.py` and template handling in `src/incedental/template.py`.
</code_context>

<specifics>
## Specific Ideas

An agent authorized to fix DevFlow could run `incedental ensure-issue <issue-id>` after logging. Treat this spelling as illustrative. Exercise the same failure against a third-party target and verify zero daytime remote actions. Simulate interruption after creation and confirm restart returns the original issue without a second post.
</specifics>

<deferred>
## Deferred Ideas

Phase 10 owns scheduling, budgets and overnight execution. Phase 11 owns morning review and Jev. Phase 12 owns legacy cutover.
</deferred>

---

*Phase: 09-Ownership Routing and GitHub Publication*
*Context gathered: 2026-12-21*
