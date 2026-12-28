# Roadmap: Incedental

## Milestones

- ✅ **v1.0 Incedental v1** — Phases 01–06 including 04.1 (archived 2026-12-12). [Roadmap archive](milestones/v1.0-ROADMAP.md) · [Requirements](milestones/v1.0-REQUIREMENTS.md) · [Audit](milestones/v1.0-MILESTONE-AUDIT.md)
- 🚧 **v1.1 Dependency Incident Management MVP** — Phases 07–12. [MVP PRD](../docs/MVP-PRD.md) · [Requirements](REQUIREMENTS.md)

## Overview

Agents can recognize and record dependency failures locally. Incedental then reconciles known issues and reports verified new defects to GitHub under the configured policy. The product baseline is v1.0 on `main`. Confirm GSD and DevFlow branch routing before implementation. Research takes place during phase planning.

## Phases

<details>
<summary>✅ v1.0 Incedental v1 (7 phases, 34 plans) — completed 2026-12-12</summary>

- [x] Phase 1: Project Scaffold, Shared Models & Profile Config (9/9 plans) — completed 2026-12-04
- [x] Phase 2: Lossless Markdown Parser & Atomic Status Updater (9/9 plans) — completed 2026-12-09
- [x] Phase 3: Deterministic Intra-Log Deduplication & Clustering (3/3 plans) — completed 2026-12-09
- [x] Phase 4: Issue Template Renderer & Fail-Closed PII Guard (4/4 plans) — completed 2026-12-10
- [x] Phase 04.1: Supply-chain scanning (3/3 plans) — completed 2026-12-10
- [x] Phase 5: GitHub CLI Wrapper, Plan Executor & Unified CLI (3/3 plans) — completed 2026-12-11
- [x] Phase 6: Portable 5-Stage Agent Skill & First Target Validation (3/3 plans) — completed 2026-12-11

</details>

- [x] **Phase 07: SQLite Intake and Duplicate Detection** - Capture screened observations and consolidate confirmed recurrences. (completed 2026-12-13)
- [x] **Phase 08: Agent Lookup and Upstream Decision History** - Show applicable guidance and explain prior upstream outcomes. (completed 2026-12-14)
- [x] **Phase 09: Ownership Routing and GitHub Publication** - Support immediate personal issue tracking with safeguards shared by overnight publication. (completed 2026-12-24)
- [ ] **Phase 09.1: Test Suite Health** - Make the test suite and type checks dependable before Phase 10.
- [ ] **Phase 09.2: Profile Loading Fixes** - Correct how profile paths, base refs and default labels load.
- [ ] **Phase 10: Resumable Overnight Processing** - Investigate and report queued defects within configured budgets.
- [ ] **Phase 11: Morning Review and Jev Decision Support** - Surface genuine exceptions and measure whether Jev can resolve them reliably.
- [ ] **Phase 11.1: Publication Hardening** - Close the remaining Phase 09 review findings and review the whole publication path again before cutover.
- [ ] **Phase 12: Legacy Ledger Migration and Cutover** - Rehearse the import and verify coordinated cutover and rollback.

## Milestone v1.1: Dependency Incident Management MVP

### Phase 7: SQLite Intake and Duplicate Detection

**Goal**: Agents can record a dependency failure locally and receive a durable result without losing distinct observations or conflating uncertain matches.
**Depends on**: Nothing
**Requirements**: AGT-03, DUP-01, DUP-02, DUP-03, DB-01
**Success Criteria**:
1. An agent can submit structured evidence for a named, unconfigured or unknown target. The stored observation preserves supplied details and reliably available provenance.
2. Concurrent confirmed recurrences produce one canonical issue with distinct occurrences and their evidence. An exact replay returns its original result, and conflicting reuse of a submission key is rejected.
3. An agent gets known guidance for a confirmed match. Target and operation differences remain distinguishable, and ambiguous observations stay available for reconciliation with match evidence intact.
4. Issue and observation IDs survive reopening and schema upgrades. Interrupted transactions recover without partial records, and publishable text stays separate from private evidence.
**Plans**: 4/4 plans complete
**Wave 1**
- [x] 07-01-PLAN.md — Log and replay a screened SQLite observation through the CLI.

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 07-02-PLAN.md — Upgrade the private database and verify concurrent recovery.

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 07-03-PLAN.md — Resolve applicable recurrences and retain ambiguous evidence.

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 07-04-PLAN.md — Verify the installed offline workflow and document intake.

### Phase 8: Agent Lookup and Upstream Decision History

**Goal**: Agents can find applicable workarounds and understand earlier upstream decisions before beginning a new investigation.
**Depends on**: Phase 07
**Requirements**: AGT-01, AGT-02, AGT-04, AGT-05, HIS-01, HIS-02, HIS-03
**Success Criteria**:
1. An agent can use the portable skill to get a bounded briefing scoped to the current project and known dependency versions, and perform a read-only lookup with match evidence and a suggested action. A failed lookup is distinguishable from an empty result.
2. An agent can consume structured IDs, results and validation errors, and an operator can list, search and inspect observations and issues by project, target or ID.
3. With networking, GitHub and model access disabled, the local workflow still works without a daemon or complete target profile. Unsafe submissions are screened before persistence and rejected sensitive content is absent from logs and errors.
4. A matched prior rejection shows the dated rationale, its source, applicability and any workaround. Closure alone leaves the reason uncertain, and a fix unavailable in the installed version leaves the local guidance active.
5. An equivalent recurrence returns the previous suppression reason without another investigation. Material new evidence allows reassessment while retaining the prior decision.
**Plans**: 7/7 plans complete

Plans:
**Wave 1**
- [x] 08-01-PLAN.md — Trace a bounded read-only dependency check through the local SQLite store.

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 08-02-PLAN.md — Add screened, sourced, append-only upstream decision history.

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 08-03-PLAN.md — Derive conflict-preserving policy and material-change decisions from bounded history pages.

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 08-04-PLAN.md — Return suppression or pending reassessment while preserving immutable receipts.

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 08-05-PLAN.md — Provide bounded list, search, and paged inspection by stable ID.

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 08-06-PLAN.md — Deliver a project- and version-scoped optional briefing without recording occurrences.

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 08-07-PLAN.md — Ship the portable lookup skill and offline installed-wheel acceptance.

### Phase 9: Ownership Routing and GitHub Publication

**Goal**: An agent doing an authorized personal fix can obtain the required issue immediately, and each remote action can be validated and safely resumed.
**Depends on**: Phase 08
**Requirements**: OWN-01, OWN-02, OWN-03, OWN-04, DUP-04, BAT-04
**Success Criteria**:
1. An authorized immediate personal fix obtains an existing or newly filed issue with required attribution before work starts. The recorded link prevents a later duplicate filing.
2. Personal observations without an immediate fix and third-party observations remain queued for overnight processing. An unknown or ambiguous target stays local until authority and destination are established.
3. Reports sharing a candidate get one investigation after checking rejection history and open and closed upstream issue and PR matches. An incomplete search or a duplicate found during the final check prevents creation.
4. Outbound actions require a verified destination, adequate evidence, applicable contribution rules and a screened payload bound to recorded authorization. Changing the payload requires new validation.
5. After an interruption between GitHub creation and local acknowledgement, a retry reconciles the existing issue before considering any further write.
**Plans:** 6/6 plans complete

Plans:
**Wave 1**
- [x] 09-01-PLAN.md — Reuse a verified issue through the immediate-fix command.

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 09-02-PLAN.md — Route observations from explicit repository and task authority.
- [x] 09-03-PLAN.md — Verify complete GitHub issue and pull request inventory.

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 09-04-PLAN.md — Apply current rejection and duplicate policy to grouped evidence.

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 09-05-PLAN.md — Bind, file, and reconcile authorized publication.

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 09-06-PLAN.md — Verify the installed CLI and portable skill handoff.

### Phase 9.1: Test Suite Health (INSERTED)

**Goal**: The test suite and type checks give dependable results before Phase 10 builds on them. No product code changes.
**Depends on**: Phase 09
**Requirements**: TBD
**Issues**: #6, #12, #38, #45, #46, #70
**Success Criteria**:
1. The cause of the slow fork test is measured and recorded, the test finishes well inside its limit, and a stuck child still fails (#45).
2. `mypy --strict src tests` reports no errors with Hypothesis installed (#46, #70).
3. The memory test handles a platform that cannot apply the limit without launching an unbounded child (#38).
4. Tests reject any lockfile source other than PyPI or the project itself, and confirm that successful profile loads leak no descriptors (#6, #12).
**Plans**: TBD

### Phase 9.2: Profile Loading Fixes (INSERTED)

**Goal**: Profiles fail early on values that would be unsafe or silently ignored, and `--config` accepts the documented path form.
**Depends on**: Phase 09.1
**Requirements**: TBD
**Issues**: #2, #3, #4, #5
**Success Criteria**:
1. A `base_ref` that git could read as an option, or that is not a valid ref name, is rejected when the profile loads (#3).
2. A profile with `fork_repo` and no `fork_labels.default` fails to load with a clear message; an explicit empty list is accepted (#5).
3. A leading `~` in `--config` expands by the same rules as profile path fields (#2).
4. `Profile` is documented as unhashable and a test pins it (#4).
**Plans**: TBD

### Phase 10: Resumable Overnight Processing

**Goal**: A scheduled run can reconcile and report verified defects without routine approval while staying within configured resource limits.
**Depends on**: Phase 09.2
**Requirements**: BAT-01, BAT-02, BAT-03
**Success Criteria**:
1. The operator can schedule processing with limits for time, concurrency, candidates, GitHub and AI use. A second run cannot overlap, and a later run resumes deferred work without repeating completed effects.
2. The run resolves interrupted actions and refreshes upstream outcomes first. It performs cheaper duplicate checks before deeper work and reuses earlier findings until relevant inputs change.
3. An eligible novel defect yields exactly one template-compliant issue with verified version, current upstream behavior and reproduction evidence. The run links existing issues locally and comments only with authorization and materially new evidence.
**Plans**: TBD

### Phase 11: Morning Review and Jev Decision Support

**Goal**: The operator can see which cases need judgment and whether Jev can resolve eligible decisions without weakening publication checks.
**Depends on**: Phase 10
**Requirements**: BAT-05, BAT-06, JEV-01, JEV-02
**Success Criteria**:
1. Temporary outages retry within configured limits, and cases with insufficient evidence wait for new information. A genuine judgment call shows the issue ID, evidence, unresolved decision and recommended next action.
2. The morning summary identifies matches, suppressions, submissions with links, deferrals and exceptions. It distinguishes an incomplete run from a complete run requiring no action.
3. Jev evaluates only unresolved discretionary choices and receives minimal screened context. Publication safeguards continue to block unsafe actions even when Jev expresses high confidence.
4. The operator can review recorded model versions, predictions, confidence, policy and outcomes, including incorrect authorizations and avoided interruptions. Automation is available only for decision classes with approved calibration and demonstrated benefit, and model changes trigger reassessment. Routine eligible cases still proceed with Jev unavailable.
**Plans**: TBD

### Phase 11.1: Publication Hardening (INSERTED)

**Goal**: The remaining Phase 09 review findings are resolved, and the complete publication path has passed a fresh external review before cutover and the v1.1 release.
**Depends on**: Phase 11
**Requirements**: TBD
**Success Criteria**:
1. Every finding in issue #66 is fixed with a test that failed first, or closed with a recorded reason. The two that contradict Plans 09-01 and 09-02 go first.
2. The operator has decided whether an identical public recurrence needs a new verification, and the behavior matches that decision.
3. The installed acceptance tests use the documented commands to build their state.
4. At least two external reviewers from different model families have reviewed the whole publication path, including what Phases 10 and 11 added, and no reproduced blocker remains.
**Plans**: TBD

### Phase 12: Legacy Ledger Migration and Cutover

**Goal**: The operator can switch the legacy incident workflow to SQLite while preserving prior history and later observations.
**Depends on**: Phase 11.1
**Requirements**: DB-02, DB-03
**Success Criteria**:
1. An import rehearsal on a copy verifies fresh counts, old-anchor mappings, status notes, links and cluster parity. Repeating the rehearsal does not produce duplicate records.
2. Before cutover, the operator can verify the backup and reconciliation of pending approvals and recovery journals against the original ledger.
3. The coordinated switch updates instructions, profiles and retrospective readers and retains a restricted historical snapshot. One authoritative writer remains active, and a rollback rehearsal preserves post-cutover observations.
**Plans**: TBD

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 07. SQLite Intake and Duplicate Detection | 4/4 | Complete - Ready to execute | 2026-12-13 |
| 08. Agent Lookup and Upstream Decision History | 7/7 | Complete    | 2026-12-14 |
| 09. Ownership Routing and GitHub Publication | 6/6 | Complete    | 2026-12-24 |
| 09.1. Test Suite Health | 0/TBD | Not started | — |
| 09.2. Profile Loading Fixes | 0/TBD | Not started | — |
| 10. Resumable Overnight Processing | 0/TBD | Not started | — |
| 11. Morning Review and Jev Decision Support | 0/TBD | Not started | — |
| 11.1. Publication Hardening | 0/TBD | Not started | — |
| 12. Legacy Ledger Migration and Cutover | 0/TBD | Not started | — |
