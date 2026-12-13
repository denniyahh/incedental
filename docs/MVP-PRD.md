# Incedental MVP product requirements

**Status** — Approved for the [v1.1 roadmap](../.planning/ROADMAP.md) on 2026-12-13

**Date** — 2026-12-12

**Audience** — The operator, coding agents and implementers

## Product outcome

An agent encountering a dependency failure should quickly learn whether it has happened before, what helped and whether anyone needs to act. If the problem is new, the agent should be able to record it and resume its task. Incedental should handle routine verification and GitHub reporting overnight. A normal morning requires no operator action.

A dependency can be software the operator maintains, such as DevFlow, or a third-party library, package or tool. The **project** is where the failure surfaced. The **target** is the software believed to be responsible. One target can affect many projects. Ownership of the target determines whether immediate remediation is available.

## Scope and baseline

The MVP includes both local incident management and autonomous overnight reporting. The earlier proposal called these v1.1 and v1.2. GSD can sequence them independently. Local capture and issue creation come first. Dependency analytics follow the MVP.

[The existing specification](SPEC.md) describes the Markdown-based triage and approval workflow. This PRD changes the authoritative store to SQLite and permits policy-authorized publication without routine per-batch approval. Preserve the existing verification, privacy, duplicate search and recovery protections. This document grants no live publication or migration authority.

## A typical session

An agent starts work in Usain. Its optional briefing identifies a known DevFlow failure affecting the installed version and gives a workaround. When the failure occurs, the agent checks the diagnostic locally and records another occurrence against the existing issue. It skips redundant investigation.

Later, the agent encounters an unfamiliar failure in a third-party package. It records the evidence and continues. Overnight, Incedental finds a maintainer's explanation that the behavior is intentional. It saves the explanation and links the workaround. The next agent sees that decision before spending time debugging or filing another report.

## Functional requirements

### Local agent workflow

| ID | Required behavior |
|---|---|
| AGT-01 | Offer an optional, bounded session-start briefing of actionable known problems for the current project's dependencies. Filter by known version where available. Show issue IDs, applicability, workarounds and relevant fixes. Stay quiet when nothing applies. |
| AGT-02 | Teach agents through a portable skill to check unexpected dependency failures before substantial debugging. A lookup is read-only. Return a suggested next action, match evidence, relevant upstream disposition and local mitigation. Distinguish a failed lookup from no match. |
| AGT-03 | Accept structured input through a CLI usable by any coding agent. Require a target name or explicit unknown target, a title and observed behavior. Accept expected behavior, reproduction, diagnostic, workaround and external links. Capture project, version, revision and agent provenance when reliably available. Allow unconfigured packages. |
| AGT-04 | Return a stable issue or pending observation ID, outcome, candidate matches and next action as machine-readable output. Give actionable validation errors. Support human-readable lookup, listing, search and inspection by project, target or ID. |
| AGT-05 | Keep briefing, lookup and logging local and usable offline without AI, GitHub, a daemon or a full target profile. Screen input before persistence. Never echo sensitive rejected content into errors or logs. |

Proposed CLI verbs are `brief`, `check`, `log`, `show`, `list`, `search` and `process`. The intake command always performs its own matching, even when the caller skipped the initial lookup.

### Identity and duplicate prevention

| ID | Required behavior |
|---|---|
| DUP-01 | Separate a canonical issue from individual occurrences. Preserve each distinct observation with its project, time, affected version and evidence. Replaying the same submission key must return the original result without adding an occurrence. Reject conflicting reuse of a key. Concurrent submissions must preserve distinct evidence without creating duplicate canonical issues for confirmed matches. |
| DUP-02 | Check submission identity, explicit repository and issue references, target-scoped fingerprints, known dispositions and cached matches before broader similarity search. Normalize incidental paths, timestamps or generated IDs only where safe. Preserve meaningful error codes, operations and version distinctions. |
| DUP-03 | Attach confirmed recurrences and return known guidance immediately. Keep ambiguous observations separate and queue them for reconciliation. Similar wording alone cannot merge issues, suppress reports or establish regressions. Preserve the evidence behind each match. |
| DUP-04 | Before expensive investigation, group candidates, consult rejection history and search open and closed upstream issues and PRs. Investigate each unresolved problem once. Recheck for duplicates immediately before creating an issue. Incomplete searches defer creation. |

### Ownership and action policy

| ID | Target and circumstance | Required action |
|---|---|---|
| OWN-01 | Personal dependency, authorized fix being undertaken now | Retrieve or create the GitHub issue immediately after applicable checks. Satisfy the target's attribution and issue-before-fix rules. Record the link so the overnight run cannot file again. |
| OWN-02 | Personal dependency, no immediate fix | Capture locally and process overnight. |
| OWN-03 | Third-party dependency | Capture locally during the session. Investigate, reconcile and publish only through overnight processing. |
| OWN-04 | Unknown ownership or ambiguous repository | Accept the observation. Defer external action until the destination and authority are established. Never infer ownership from the working project or a personal fork. |

Immediate remediation remains subject to the original task's authority. Logging a defect does not authorize an agent to change another repository.

### Upstream decisions and local guidance

| ID | Required behavior |
|---|---|
| HIS-01 | Retain reported issues, external links, dated disposition history, maintainer rationale and source references. Preserve the original response where safe and distinguish maintainer statements from inferred classifications. Closure alone never proves rejection. |
| HIS-02 | Track upstream disposition, local applicability and recommended agent action independently. A rejected issue may still need a workaround. A fix on the upstream branch may be absent from the installed release. |
| HIS-03 | Consult past decisions during lookup, intake and overnight reconciliation. Return the reason for suppression and a useful next action. Reconsider only on relevant new evidence and preserve the earlier decision. |

| Upstream evidence | Default response |
|---|---|
| Existing issue or duplicate | Link to the canonical issue. Skip repeat submissions. |
| Intended behavior, won't fix or out of scope | Suppress equivalent reports. Preserve the workaround or correct destination. |
| Insufficient information, cannot reproduce or unsupported version | Wait for material evidence such as a minimal reproduction on a supported release. |
| Fixed | Check the affected version. Recommend a relevant upgrade or investigate a possible regression. |
| Stale, automated closure or unclear decision | Keep the disposition uncertain. Reassess with new evidence. |

A new occurrence alone cannot override a rejection. Changed support policy, an explicit invitation to resubmit or evidence of a distinct defect can justify reassessment.

### Overnight processing and exceptions

| ID | Required behavior |
|---|---|
| BAT-01 | Provide a scheduled, resumable batch command with configurable time, concurrency, candidate, GitHub and AI budgets. Prevent overlapping runs. Record progress, bound retries and resume deferred work without repeating completed effects. |
| BAT-02 | Reconcile interrupted actions and refresh known upstream outcomes first. Run cheap duplicate checks before semantic review, source inspection or reproduction. Reuse previous findings until relevant inputs change. |
| BAT-03 | For unresolved candidates, verify the affected version and current upstream behavior, collect reproducible evidence and prepare a template-compliant report. Automatically file verified new defects under configured policy. Link existing issues locally. Comment only when authorized and materially new evidence warrants it. |
| BAT-04 | Require a verified destination, complete duplicate search, adequate evidence, applicable contribution rules and screening of the exact outbound payload. Record who or what authorized each action and bind that decision to the reviewed content. Changed content requires revalidation. Reconcile uncertain remote effects before retrying. |
| BAT-05 | Retry temporary failures automatically. Park insufficiently evidenced cases until new information arrives. Escalate only decisions requiring judgment, such as conflicting maintainer guidance or essential evidence that cannot safely be disclosed. |
| BAT-06 | Produce a concise morning summary of known matches, suppressions, submissions with links, deferred work and exceptions. Each exception includes the issue ID, evidence, unresolved decision and recommended action. Clearly distinguish incomplete runs from successful runs with no action required. |

### Jev decision support

**JEV-01.** Apply explicit rules first. Evaluate Jev only for discretionary choices that would otherwise reach the operator. Give it the minimum screened context needed. Its prediction concerns operator preference. Technical evidence, privacy, destination, rejection and publication rules remain mandatory.

**JEV-02.** Begin in observation mode. Compare predictions against recorded Incedental decisions and measure both incorrect authorizations and avoided interruptions. Enable automated discretion only for decision classes with approved calibration and demonstrated benefit. Record model version, confidence, policy and outcome. Reassess on model changes. An unavailable or uncalibrated model cannot authorize an uncertain action. Routine rule-based processing continues independently.

### Storage and migration

**DB-01.** SQLite is the single authoritative store. Support stable IDs, transactional updates, schema upgrades and recovery. Retain targets, projects, issues, occurrences, external decisions, workarounds, processing state and authorization history. Keep private evidence separate from publishable text.

**DB-02.** Import the legacy Markdown ledger once. Rehearse on a copy and verify fresh entry counts, stable mapping from old anchors, status notes, links and cluster parity. Repeating the import must not duplicate records. Back up the original and reconcile pending approvals and recovery journals against it before switching.

**DB-03.** Switch agent instructions, profiles and retrospective readers together. Maintain one writer. Retain the restricted historical snapshot and verify a rollback procedure that preserves post-cutover observations. No Markdown export, dual writing or ongoing synchronization.

## MVP acceptance scenarios

| Scenario | Pass condition |
|---|---|
| Offline session | A relevant briefing and lookup return guidance with network and model access disabled. An unrelated project receives no irrelevant briefing. |
| Concurrent intake | Two distinct observations of a confirmed match yield one issue and two occurrences. Replaying either yields no additional occurrence. A similar diagnostic for a different target stays separate. |
| Known rejection | An equivalent report returns the maintainer's reason and workaround without another investigation or submission. A materially changed case can be reassessed. |
| Ownership routing | An immediate personal fix obtains the required attributed issue first. The same failure in a third-party target produces no daytime remote action. |
| Autonomous filing | A verified novel defect produces exactly one issue without operator approval under configured policy. A duplicate discovered at the final check prevents creation. |
| Interrupted publication | A simulated interruption after remote creation but before local acknowledgement reconciles to the original issue on restart. |
| Publication safeguards | An unsafe draft, incomplete search or unresolved destination prevents submission even with high Jev confidence. An eligible rule-based case proceeds with Jev unavailable. |
| Morning review | Routine cases complete without prompts. A temporary outage is deferred. A genuine judgment call appears with evidence and a proposed decision. |
| Migration | A repeated rehearsal preserves historical meaning and links without duplicate rows. Rollback retains observations recorded after the switch. |

## Deferred work and planning boundaries

Record occurrence history now. Defer dependency rankings, recurrence trends, cross-project impact reports, effort estimates and automated workaround retirement. A dashboard, MCP server and replacement of GSD project planning are outside this MVP.

Use `main` as the product baseline and confirm phase branch routing before implementation. Before rollout, specify the overnight window, resource limits, target publication policies, Jev calibration criteria and migration observation period. GSD will derive development plans from these requirements.
