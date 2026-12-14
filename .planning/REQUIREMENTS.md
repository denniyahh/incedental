# Requirements: Incedental

**Milestone** — v1.1 Dependency Incident Management MVP

The [MVP PRD](../docs/MVP-PRD.md) defines the requirements and acceptance scenarios.

## v1.1 Requirements

### Local agent workflow

- [ ] **AGT-01**: Offer an optional, bounded session-start briefing of actionable known problems for the current project's dependencies. Filter by known version where available. Show issue IDs, applicability, workarounds and relevant fixes. Stay quiet when nothing applies.
- [ ] **AGT-02**: Teach agents through a portable skill to check unexpected dependency failures before substantial debugging. A lookup is read-only. Return a suggested next action, match evidence, relevant upstream disposition and local mitigation. Distinguish a failed lookup from no match.
- [x] **AGT-03**: Accept structured input through a CLI usable by any coding agent. Require a target name or explicit unknown target, a title and observed behavior. Accept expected behavior, reproduction, diagnostic, workaround and external links. Capture project, version, revision and agent provenance when reliably available. Allow unconfigured packages.
- [ ] **AGT-04**: Return a stable issue or pending observation ID, outcome, candidate matches and next action as machine-readable output. Give actionable validation errors. Support human-readable lookup, listing, search and inspection by project, target or ID.
- [ ] **AGT-05**: Keep briefing, lookup and logging local and usable offline without AI, GitHub, a daemon or a full target profile. Screen input before persistence. Never echo sensitive rejected content into errors or logs.

### Identity and duplicate prevention

- [x] **DUP-01**: Separate a canonical issue from individual occurrences. Preserve each distinct observation with its project, time, affected version and evidence. Replaying the same submission key must return the original result without adding an occurrence. Reject conflicting reuse of a key. Concurrent submissions must preserve distinct evidence without creating duplicate canonical issues for confirmed matches.
- [x] **DUP-02**: Check submission identity, explicit repository and issue references, target-scoped fingerprints, known dispositions and cached matches before broader similarity search. Normalize incidental paths, timestamps or generated IDs only where safe. Preserve meaningful error codes, operations and version distinctions.
- [x] **DUP-03**: Attach confirmed recurrences and return known guidance immediately. Keep ambiguous observations separate and queue them for reconciliation. Similar wording alone cannot merge issues, suppress reports or establish regressions. Preserve the evidence behind each match.
- [ ] **DUP-04**: Before expensive investigation, group candidates, consult rejection history and search open and closed upstream issues and PRs. Investigate each unresolved problem once. Recheck for duplicates immediately before creating an issue. Incomplete searches defer creation.

### Ownership and action policy

- [ ] **OWN-01**: Personal dependency, authorized fix being undertaken now. Retrieve or create the GitHub issue immediately after applicable checks. Satisfy the target's attribution and issue-before-fix rules. Record the link so the overnight run cannot file again.
- [ ] **OWN-02**: Personal dependency, no immediate fix. Capture locally and process overnight.
- [ ] **OWN-03**: Third-party dependency. Capture locally during the session. Investigate, reconcile and publish only through overnight processing.
- [ ] **OWN-04**: Unknown ownership or ambiguous repository. Accept the observation. Defer external action until the destination and authority are established. Never infer ownership from the working project or a personal fork.

### Upstream decisions and local guidance

- [ ] **HIS-01**: Retain reported issues, external links, dated disposition history, maintainer rationale and source references. Preserve the original response where safe and distinguish maintainer statements from inferred classifications. Closure alone never proves rejection.
- [ ] **HIS-02**: Track upstream disposition, local applicability and recommended agent action independently. A rejected issue may still need a workaround. A fix on the upstream branch may be absent from the installed release.
- [ ] **HIS-03**: Consult past decisions during lookup, intake and overnight reconciliation. Return the reason for suppression and a useful next action. Reconsider only on relevant new evidence and preserve the earlier decision.

### Overnight processing and exceptions

- [ ] **BAT-01**: Provide a scheduled, resumable batch command with configurable time, concurrency, candidate, GitHub and AI budgets. Prevent overlapping runs. Record progress, bound retries and resume deferred work without repeating completed effects.
- [ ] **BAT-02**: Reconcile interrupted actions and refresh known upstream outcomes first. Run cheap duplicate checks before semantic review, source inspection or reproduction. Reuse previous findings until relevant inputs change.
- [ ] **BAT-03**: For unresolved candidates, verify the affected version and current upstream behavior, collect reproducible evidence and prepare a template-compliant report. Automatically file verified new defects under configured policy. Link existing issues locally. Comment only when authorized and materially new evidence warrants it.
- [ ] **BAT-04**: Require a verified destination, complete duplicate search, adequate evidence, applicable contribution rules and screening of the exact outbound payload. Record who or what authorized each action and bind that decision to the reviewed content. Changed content requires revalidation. Reconcile uncertain remote effects before retrying.
- [ ] **BAT-05**: Retry temporary failures automatically. Park insufficiently evidenced cases until new information arrives. Escalate only decisions requiring judgment, such as conflicting maintainer guidance or essential evidence that cannot safely be disclosed.
- [ ] **BAT-06**: Produce a concise morning summary of known matches, suppressions, submissions with links, deferred work and exceptions. Each exception includes the issue ID, evidence, unresolved decision and recommended action. Clearly distinguish incomplete runs from successful runs with no action required.

### Jev decision support

- [ ] **JEV-01**: Apply explicit rules first. Evaluate Jev only for discretionary choices that would otherwise reach the operator. Give it the minimum screened context needed. Its prediction concerns operator preference. Technical evidence, privacy, destination, rejection and publication rules remain mandatory.
- [ ] **JEV-02**: Begin in observation mode. Compare predictions against recorded Incedental decisions and measure both incorrect authorizations and avoided interruptions. Enable automated discretion only for decision classes with approved calibration and demonstrated benefit. Record model version, confidence, policy and outcome. Reassess on model changes. An unavailable or uncalibrated model cannot authorize an uncertain action. Routine rule-based processing continues independently.

### Storage and migration

- [x] **DB-01**: SQLite is the single authoritative store. Support stable IDs, transactional updates, schema upgrades and recovery. Retain targets, projects, issues, occurrences, external decisions, workarounds, processing state and authorization history. Keep private evidence separate from publishable text.
- [ ] **DB-02**: Import the legacy Markdown ledger once. Rehearse on a copy and verify fresh entry counts, stable mapping from old anchors, status notes, links and cluster parity. Repeating the import must not duplicate records. Back up the original and reconcile pending approvals and recovery journals against it before switching.
- [ ] **DB-03**: Switch agent instructions, profiles and retrospective readers together. Maintain one writer. Retain the restricted historical snapshot and verify a rollback procedure that preserves post-cutover observations. No Markdown export, dual writing or ongoing synchronization.

## Out of Scope

- Dependency rankings, recurrence reports, cross-project impact analytics, effort estimates and automated workaround retirement.
- Markdown export or synchronization, dashboard, MCP server and replacement of GSD planning.

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| AGT-01 | Phase 08 | Gaps Found |
| AGT-02 | Phase 08 | Gaps Found |
| AGT-03 | Phase 07 | Complete |
| AGT-04 | Phase 08 | Gaps Found |
| AGT-05 | Phase 08 | Gaps Found |
| DUP-01 | Phase 07 | Complete |
| DUP-02 | Phase 07 | Complete |
| DUP-03 | Phase 07 | Complete |
| DUP-04 | Phase 09 | Pending |
| OWN-01 | Phase 09 | Pending |
| OWN-02 | Phase 09 | Pending |
| OWN-03 | Phase 09 | Pending |
| OWN-04 | Phase 09 | Pending |
| HIS-01 | Phase 08 | Gaps Found |
| HIS-02 | Phase 08 | Gaps Found |
| HIS-03 | Phase 08 | Gaps Found |
| BAT-01 | Phase 10 | Pending |
| BAT-02 | Phase 10 | Pending |
| BAT-03 | Phase 10 | Pending |
| BAT-04 | Phase 09 | Pending |
| BAT-05 | Phase 11 | Pending |
| BAT-06 | Phase 11 | Pending |
| JEV-01 | Phase 11 | Pending |
| JEV-02 | Phase 11 | Pending |
| DB-01 | Phase 07 | Complete |
| DB-02 | Phase 12 | Pending |
| DB-03 | Phase 12 | Pending |
