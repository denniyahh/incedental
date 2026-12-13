# Phase 08 — Agent Lookup and Upstream Decision History Discussion Log

> Audit trail for the discussion. Use the context file for implementation decisions.

**Date** 2026-12-13
**Phase** 08 — Agent Lookup and Upstream Decision History
**Areas discussed** Lookup and skill behavior, Recording upstream decisions, Reopening a suppressed recurrence
**Final confirmation** The operator replied “ready” after completing the three selected areas.

## Lookup and skill behavior

### When should the skill run a lookup?

| Option | Selected |
| --- | --- |
| When there’s a stable clue | Yes |
| On first suspicion |  |
| After one reproduction attempt |  |

**Decision** Check early once the agent can name the dependency and supply a concrete clue such as the failing operation, diagnostic, or issue reference.

### How should the agent handle several plausible matches?

| Option | Selected |
| --- | --- |
| Show a short list and distinguishing evidence | Yes |
| Show only the strongest unconfirmed lead |  |
| Return inconclusive and leave candidates to operator inspection |  |

**Decision** Show a bounded shortlist and the evidence needed to distinguish candidates. Withhold issue-specific guidance until applicability is confirmed.

### What should the skill do when the local store is unreadable?

| Option | Selected |
| --- | --- |
| Report unavailable and continue local diagnosis | Yes |
| Stop diagnosis until the store is readable |  |
| Continue diagnosis and automatically retry |  |

**Decision** Report that the lookup is unavailable, keep the failed check visible for later publication handling, and continue local diagnosis.

### When does a confirmed failure produce an occurrence?

| Option | Selected |
| --- | --- |
| After observing the failure | Yes |
| Only if the workaround fails |  |
| Only if the operator explicitly asks |  |

**Decision** Record a linked occurrence after actually observing the failure even if the workaround succeeds. A briefing or exploratory lookup creates no occurrence.

## Recording upstream decisions

### How should an operator add a sourced decision?

| Option | Selected |
| --- | --- |
| Dedicated local command | Yes |
| Documented JSON input |  |
| Both flags and a structured input file |  |

**Decision** Use a dedicated local command keyed by stable issue ID. Require source, decision date, disposition and rationale. Optionally include a screened excerpt or separately scoped workaround.

### What if two applicable recorded decisions conflict?

| Option | Selected |
| --- | --- |
| Show both and flag the conflict | Yes |
| Use the most recent maintainer decision |  |
| Ask the operator to select a current decision first |  |

**Decision** Show both sources and dates and flag the conflict. Withhold suppression based on the disputed decision until it is resolved.

### How should the record distinguish statements from interpretations?

| Option | Selected |
| --- | --- |
| Require explicit attribution | Yes |
| Default to operator inference |  |
| Require a maintainer statement for every entry |  |

**Decision** Require explicit attribution distinguishing maintainer statements from operator inferences. Use an inference as a lead. Suppression requires a sourced applicable decision.

### How should private details in original wording be handled?

| Option | Selected |
| --- | --- |
| Screened paraphrase and optional excerpt | Yes |
| Source and disposition only if original is unsafe |  |
| Require a screened excerpt for suppression |  |

**Decision** Keep the source and screened paraphrase. Make a screened verbatim excerpt optional. Reject unsafe submissions and allow a safe resubmission.

## Reopening a suppressed recurrence

### What changes trigger reassessment?

| Option | Selected |
| --- | --- |
| Material to the rationale or scope | Yes |
| Any version or revision change |  |
| Only new maintainer guidance |  |

**Decision** Reassess on evidence material to the prior rationale or applicability, such as an out-of-scope version, a reproducibly different failure, or newly sourced upstream guidance.

### How should intake record a changed but indeterminate failure?

| Option | Selected |
| --- | --- |
| Pending observation with prior issue as candidate | Yes |
| Attach to the old issue and mark for reassessment |  |
| Create a separate issue immediately |  |

**Decision** Keep the observation pending and include the prior issue as a candidate. Show the prior rationale and changed evidence. Wait for enough evidence to confirm association or a distinct issue.

### What if the fix exists upstream but is absent in the installed release?

| Option | Selected |
| --- | --- |
| Show applicable workaround and known fix location | Yes |
| Suggest trying the upstream branch |  |
| Keep the branch fix in history only |  |

**Decision** Keep the applicable workaround active and show where the fix exists. Recommend upgrading only when a release containing the fix is known and relevant to the installed version.

### What should an equivalent suppressed recurrence show?

| Option | Selected |
| --- | --- |
| Concise reason, source and next action | Yes |
| Full applicable decision history |  |
| Suppression reason and issue ID only |  |

**Decision** Return a concise suppression reason, issue ID, dated source, and next action, including the applicable workaround when available. Make the full decision timeline available through inspection.

## Planner discretion

The operator selected areas 2, 3, and 4. Briefing scope was outside the selected discussion and remains governed by the roadmap and PRD. CLI syntax and storage design remain planning decisions.

## Deferred Ideas

The discussion produced no new deferred feature requests.
