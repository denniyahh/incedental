---
phase: 09-ownership-routing-and-github-publication
verified: 2026-12-24T12:34:45Z
status: human_needed
score: 6/6 must-haves verified
covered_files:
  - .planning/phases/09-ownership-routing-and-github-publication/09-01-PLAN.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-01-SUMMARY.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-02-PLAN.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-02-SUMMARY.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-03-PLAN.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-03-SUMMARY.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-04-PLAN.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-04-SUMMARY.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-05-PLAN.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-05-SUMMARY.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-06-PLAN.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-06-SUMMARY.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-REVIEW-DISPOSITION.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-REVIEW-FIX.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-REVIEW.md
  - .planning/phases/09-ownership-routing-and-github-publication/09-SECURITY.md
  - README.md
  - skills/incident-triage/SKILL.md
  - src/incedental/authority.py
  - src/incedental/cli.py
  - src/incedental/github.py
  - src/incedental/intake_db.py
  - src/incedental/publication.py
  - tests/conftest.py
  - tests/test_authority.py
  - tests/test_decisions.py
  - tests/test_execute_remote.py
  - tests/test_fork_mirrors.py
  - tests/test_intake_acceptance.py
  - tests/test_intake_db.py
  - tests/test_publication.py
  - tests/test_publication_cli.py
  - tests/test_publication_properties.py
covered_digest: "v4:sha256:9ecab5f9e83e46deed528ac930535fb202f8e79778cb2351e27e69703d755847"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 14
  total: 14
  not_honored: []
human_verification:
  - test: "Resolve whether a sealed create action may perform recovery-only GitHub reads after its task grant expires or is revoked."
    expected: "Choose either the current Plan 09-05 policy (renewed current grant required before recovery reads) or recovery without current send authority, then align the runbook, review disposition, implementation, and tests to that policy."
    why_human: "The approved plan explicitly requires current authority for reconciliation reads, while CR-01 argues that safe resumption should allow recovery-only reads after grant loss. Code evidence can prove the current behavior but cannot choose the authority policy."
---

# Phase 9: Ownership Routing and GitHub Publication Verification Report

**Phase Goal:** An agent doing an authorized personal fix can obtain the required issue immediately, and each remote action can be validated and safely resumed.
**Verified:** 2026-12-24T12:34:45Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | An authorized immediate personal fix obtains a verified existing or newly created issue with required attribution before editing; the durable link prevents duplicate filing. | ✓ VERIFIED | `ensure_issue` resolves explicit policy and a current scoped grant, verifies issue identity/attribution, records reuse or runs bound creation, and rechecks authority. Fresh causal controls for production preflight, two local issues sharing one remote issue, attribution boundaries, grant validity, and concurrent creation passed. |
| 2 | Personal observations without an immediate fix and all third-party observations route overnight; unknown or ambiguous authority/destination remains local without inferred ownership. | ✓ VERIFIED | `resolve_authority` derives routes only from the operator-owned destination/policy/grant records. Fresh personal, third-party, project/fork non-inference, permission-matrix, and invalid-grant tests passed with no remote path. |
| 3 | Shared candidates receive one investigation after current rejection history and complete open/closed issue/PR checks; incomplete coverage and a final duplicate block creation. | ✓ VERIFIED | Typed paginated inventory preserves issues and PRs, `fold_current_publication` evaluates current per-coordinate decisions, the claim table admits one owner per generation, and the final inventory refresh precedes dispatch. Fresh inventory, abandonment, and concurrency controls passed. |
| 4 | Outbound publication requires a verified destination, scoped evidence, contribution rules, selected public content, a screened exact payload, and separately bound filing/task authority; material drift requires revalidation. | ✓ VERIFIED | `render_publication_report`, `_validate_public_report_facts`, `publication_action_binding`, and `_dispatch_snapshot_valid` trace selected verification records through the pinned/no-template policy into exact marked transport bytes. Fresh binding, report-fact, grant-freshness, and final-claim drift controls passed. |
| 5 | Interrupted publication is at-most-once: prepared work may resume after revalidation, while a committed dispatch can only reconcile and a confirmed effect is retained. | ✓ VERIFIED | The SQLite state machine distinguishes `prepared`, `dispatching`, `pending_reconciliation`, and `confirmed`; only the committed CAS winner sends. Fresh lost-reply, competing-caller, and local-drift tests passed. Under the currently approved policy, remote recovery reads still require a current grant; whether that policy should change is the human checkpoint below. |
| 6 | The installed agent/operator handoff uses production CLI/package entry points, keeps `log` offline, and does not move Phase 10–12 work into this phase. | ✓ VERIFIED | The CLI exposes local `record-policy`, `route-authority`, and `ensure-issue`; grant mutation remains operator-Python-only. The runbook and skill require verified identity, attribution, and grant-backed `remediation_authorized`; installed-wheel tests cover publication, recovery, invalid grants, deferred routes, and offline logging against simulated GitHub. |

**Score:** 6/6 truths verified (0 present, behavior-unverified)

### Required Artifacts

`verify.artifacts` passed all 18 declared artifact checks across Plans 09-01 through 09-06. Manual inspection confirmed substance and production use rather than placeholders.

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `src/incedental/authority.py` | Policy, independent permissions, scoped grant lifecycle, routing, verification validation | ✓ VERIFIED | 861 substantive lines; production CLI/publication imports its registrar, policy, route, and verification APIs. |
| `src/incedental/publication.py` | Duplicate/policy fold, investigation ownership, exact report binding, dispatch and recovery | ✓ VERIFIED | 1,895 substantive lines; wired to authority, SQLite, GitHub, decisions, PII screening, profiles, and templates. |
| `src/incedental/github.py` | Typed issue/PR inventory plus create/reconcile adapter | ✓ VERIFIED | Paginated strict parsing, issue-only compatibility, fixed command construction, marker reconciliation, and identity validation are used by publication. |
| `src/incedental/intake_db.py` | Additive schema-v4 authority/evidence/action/effect state | ✓ VERIFIED | Migration and capability checks create the durable constraints consumed by authority/publication transactions. |
| `src/incedental/cli.py` | Installed local routing and ensure-issue entry points | ✓ VERIFIED | Parser dispatches `record-policy`, `route-authority`, and `ensure-issue` before profile-required legacy commands and emits bounded JSON. |
| `README.md` and `skills/incident-triage/SKILL.md` | Operator runbook and ordinary-agent handoff | ✓ VERIFIED | Link to the production registrar, trusted verifier, and installed CLI; retain later-phase boundaries. Recovery-order wording depends on the pending CR-01 policy decision. |
| Phase test artifacts | Example, fault, property, and installed-wheel controls | ✓ VERIFIED | Active behavioral tests are wired into pytest and the required property-test workflow. No requirement-linked test is disabled. |

### Key Link Verification

`verify.key-links` verified all 19 declared links across the six plans.

| From | To | Via | Status | Details |
|---|---|---|---|---|
| CLI | authority/publication | `record_repository_policy`, `resolve_authority`, `ensure_issue` | ✓ WIRED | Normal installed commands call production services and propagate structured outcomes. |
| publication | authority/decisions/SQLite | scoped authority, current policy fold, claim/effect transactions | ✓ WIRED | Eligibility is checked before investigation, intent, dispatch, and remediation handoff. |
| publication | GitHub/template/PII | typed inventory, pinned rendering, exact subject screening, create/reconcile | ✓ WIRED | Exact prepared bytes flow to the single permitted dispatch and recovery adapter. |
| operator/agent docs | installed package/CLI | registrar, trusted verifier, `ensure-issue` | ✓ WIRED | Examples name real exported APIs; skill requires the public installed route. |
| installed acceptance | built wheel and fake GitHub | offline wheel harness and exact executable guard | ✓ WIRED | Tests resolve modules outside checkout imports and allow only the simulated GitHub executable. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| `route-authority` output | route/reason/permissions | SQLite destination, policy constraints, and current grant rows | Yes | ✓ FLOWING |
| `ensure-issue` output | issue identity, attribution, outcome, remediation authority | SQLite state plus validated GitHub issue/inventory data | Yes | ✓ FLOWING |
| publication report | title/body/labels | selected `publishable_texts` joined to completed verification records and current policy/template | Yes | ✓ FLOWING |
| recovery result | effect/link/outcome | durable action marker plus reconciled GitHub issue identity | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

All remote behavior below used disposable SQLite databases and simulated GitHub adapters. No live effect ran.

| Behavior | Command | Result | Status |
|---|---|---|---|
| Production preflight, reuse audit, typed inventory, abandonment, lost-reply recovery, local routing | Eight named pytest nodes | 10 passed in 1.02s | ✓ PASS |
| Concurrent create, material binding, grant freshness, verified-report agreement, authority non-inference | Eight named pytest nodes | 12 passed in 1.02s | ✓ PASS |
| Phase Python lint | `.venv/bin/ruff check` on implementation and linked tests | All checks passed | ✓ PASS |
| Production typing | `.venv/bin/mypy --strict src/incedental` | Success across 21 source files | ✓ PASS |
| Property suite | Base venv import check; prior pinned run bound to implementation `637f1a0` | Base venv has no Hypothesis; no package/network action taken. Supplied pinned evidence records 8 passing property tests, and `637f1a0..HEAD` changes only phase evidence docs. | ? NOT RERUN |
| Full regression | Supplied exact implementation-head evidence | 1,125 passed, 2 live-advisory skips, 51 subtests; implementation unchanged afterward | ✓ RECORDED EVIDENCE |

### Probe Execution

No conventional or phase-declared probe script applies. This phase's runnable checks are pytest, installed-wheel acceptance, property tests, Ruff, and mypy.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|---|---|---|---|---|
| OWN-01 | 09-01, 09-04, 09-05, 09-06 | Immediate authorized fix obtains a qualifying issue before work and records the link. | ✓ SATISFIED | Grant-backed reuse/create paths, attribution checks, durable effect/link, and installed CLI controls. |
| OWN-02 | 09-02, 09-06 | Personal observation without immediate fix remains queued locally for overnight. | ✓ SATISFIED | `personal_without_immediate_fix` route and zero-action tests. |
| OWN-03 | 09-02, 09-06 | Third-party observation receives no daytime publication. | ✓ SATISFIED | `third_party_target` route and zero-remote tests. |
| OWN-04 | 09-01, 09-02, 09-06 | Unknown/ambiguous target remains local and ownership is never inferred. | ✓ SATISFIED | Destination/policy ambiguity gates and project/fork/caller non-inference controls. |
| DUP-04 | 09-03, 09-04, 09-05, 09-06 | Group once, apply rejection history, search all issue/PR states, recheck before creation. | ✓ SATISFIED | Typed complete inventory, per-coordinate decision fold, unique investigation claim, and final refresh. |
| BAT-04 | 09-02, 09-04, 09-05, 09-06 | Verify destination/evidence/rules/exact payload and authorization; reconcile uncertain effects. | ✓ SATISFIED | Scoped verification, selected-public evidence, exact action binding, dispatch CAS, and recovery-only uncertain states. |

No Phase 09 requirement is orphaned from plan frontmatter. REQUIREMENTS.md checkboxes remain a milestone bookkeeping update, not missing implementation evidence.

### Decision Coverage

All 14 trackable CONTEXT.md decisions are honored by shipped artifacts. The deterministic decision-coverage gate reported `14/14` and no missing decision.

### Prohibition Verification

| Prohibition | Enforcement evidence | Status |
|---|---|---|
| Caller actor/reference text must not become current-task authorization. | Grant lookup ignores caller audit values; causal authority tests and the routing property vary caller text without creating authority. | ✓ VERIFIED |
| Logging, repository discovery, or a fork relationship must not become consent to file/comment/remediate. | `log` remains offline; authority routes derive from stored policy and tests vary project/fork facts with zero actions. | ✓ VERIFIED |
| Filing authorization must not widen into comment/remediation/destination/payload authority. | Permission booleans are independent; exact destination, grant scope, policy revision, payload, and evidence are bound and mutation-tested. | ✓ VERIFIED |

### Test Quality Audit

| Test File | Linked Requirements | Active Tests | Disabled | Circular | Assertion Level | Verdict |
|---|---|---:|---:|---|---|---|
| `tests/test_authority.py` | OWN-02/03/04, BAT-04 | 12 | 0 | No | Behavioral/causal | ✓ STRONG |
| `tests/test_publication.py` | OWN-01, DUP-04, BAT-04 | 28 | 0 | No | Behavioral, concurrency, fault transition | ✓ STRONG |
| `tests/test_publication_cli.py` | OWN-01/04 | 13 | 0 | No | Integration/value | ✓ STRONG |
| `tests/test_publication_properties.py` | authority, ordering, binding invariants | 6 property functions | 0 | No | Property | ✓ STRONG |
| `tests/test_intake_acceptance.py` | all six requirements | 14 | 0 | No | Installed-wheel end-to-end | ✓ STRONG |

Fixture writers create independent disposable inputs and fake transport state; they do not generate expected values by calling the system under test. Two conditional kernel-limit skips in the incumbent remote-executor module are platform-specific and are not the sole evidence for any Phase 09 requirement.

### Anti-Patterns Found

No unreferenced `TBD`, `FIXME`, or `XXX` markers, placeholder implementations, hardcoded empty user data, or disabled requirement tests were found in the phase implementation/artifacts. `git diff --check` passes for the implementation range.

### Human Verification Required

#### 1. Recovery-read authority after grant loss

**Test/decision:** Resolve whether a sealed `dispatching`/`pending_reconciliation` action may read GitHub solely to reconcile its immutable marker after the original task grant expires or is revoked.

**Expected:** Choose one policy and align the runbook, CR-01 disposition, implementation, and tests:

- Keep the current approved Plan 09-05 behavior: a current grant is required before recovery reads, so the operator renews authority before reconciliation.
- Permit recovery-only reads without current send authority, while keeping remediation authorization separately gated and preserving the no-repost invariant.

**Why human:** The implementation is internally consistent with the approved plan: `ensure_issue` resolves current authority before loading an action, and `publish_novel_issue` requires current authority before reconciliation. CR-01 proposes a different authority boundary. Existing requirements require safe reconciliation but do not unambiguously choose between those policies. DevFlow question `18fe0d2097a86106` is the recorded decision checkpoint.

### Gaps Summary

No observable implementation gap remains against the currently approved Phase 09 plan and requirements. Automated behavior, wiring, data flow, requirement coverage, and security evidence are green. The phase is not marked passed or complete because the recovery-read authority policy is unresolved; the report therefore routes to `human_needed` rather than inventing an answer.

---

_Verified: 2026-12-24T12:34:45Z_
_Verifier: Codex (gsd-verifier)_
