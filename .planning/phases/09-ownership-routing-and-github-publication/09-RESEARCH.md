# Phase 09: Ownership Routing and GitHub Publication - Research

**Researched:** 2026-12-23
**Domain:** Target authority, duplicate-safe GitHub issue publication, and SQLite recovery
**Confidence:** HIGH for repository architecture and locked behavior; MEDIUM for official GitHub API behavior and the recommended new schema/CLI shape

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

<!-- DATA_7K2M9Q4V_START -->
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
<!-- DATA_7K2M9Q4V_END -->

### the agent's Discretion

Choose command spelling, response fields, registry representation, database layout and internal implementation within these contracts. Keep the Python standard library and authenticated `gh` baseline.

### Deferred Ideas (OUT OF SCOPE)

Phase 10 owns scheduling, budgets and overnight execution. Phase 11 owns morning review and Jev. Phase 12 owns legacy cutover.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|---|---|---|
| OWN-01 | An authorized immediate personal fix obtains a qualifying attributed issue before work and records the link. | Add one normal local CLI operation keyed by stable issue ID; independently verify an operator-issued local task grant, then resolve policy, duplicates, exact payload authorization, durable intent, reconciliation, and create or reuse. |
| OWN-02 | A personal dependency without an immediate fix stays local for overnight work. | Route from the repository registry and a currently valid operator-issued task grant; do not call `gh` when immediate remediation is absent or the grant is missing, forged, expired, revoked, or out of scope. |
| OWN-03 | A third-party dependency stays local during the session and is published only overnight. | Make third-party classification an unconditional no-daytime-write branch with a zero-`gh` failing control. |
| OWN-04 | Unknown ownership or ambiguous repository stays local; project/fork identity cannot imply ownership. | Require an explicit unique issue-to-repository mapping into an operator-controlled registry; no row or multiple destinations means defer. |
| DUP-04 | Check rejection history and open/closed issues and PRs before investigation and immediately before creation; incomplete coverage defers. | Reuse Phase 08 policy evaluation, retain PR rows from the complete all-state repository inventory, and make search coverage a stored prerequisite invalidated before send. |
| BAT-04 | Verify destination/evidence/rules, screen and authorize exact content, and reconcile uncertain effects before retry. | Bind verified observation sources, policy and exact bytes in prepared SQLite intent. Commit a single dispatch claim before POST. After a possible send only reconcile. |
</phase_requirements>

## Summary

Phase 09 should add a small publication service beside the existing SQLite intake and decision layers, not reuse the legacy file-journal executor as the authoritative store. The current code already provides the difficult transport primitives: frozen `gh issue create` arguments and stdin body bytes, full paginated REST reads, exact operation markers, issue identity verification, marker reconciliation, and create verification. It also already provides transactional SQLite migration, applicable decision evaluation, strict CLI dispatch, and fail-closed PII scanning. [VERIFIED: src/incedental/github.py:160-180,201-241,278-296,357-379; src/incedental/intake_db.py:195-233,315-341,627-670; src/incedental/decisions.py:1122-1344; src/incedental/cli.py:92-135]

The new work is the authority and orchestration boundary: an operator-owned repository policy, an explicit unique destination for the local issue, and an expiring task grant recorded by a trusted operator-side registrar and scoped to the local issue, canonical repository, and immediate remediation. The normal CLI looks up and verifies that durable grant; caller-supplied actor/reference text remains audit evidence and cannot create or replace authority. Issue/PR duplicate coverage and a SQLite publication-action row bind destination, exact screened payload, filing permission, verified grant provenance, duplicate evidence, operation marker, and remote result as separate inputs. SQLite records provably unsent preparation separately from a committed dispatch claim. A restart may revalidate a prepared action. A committed claim only permits reconciliation on restart. This refines the existing recovery pattern for SQLite. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:15-43,66-72; src/incedental/executor.py:431-479,740-785; src/incedental/journal.py:94-137]

For complete repository coverage, extend the existing all-state `repos/{repo}/issues?state=all&per_page=100` inventory so it preserves both issue and pull-request rows instead of filtering PRs. GitHub documents that issue endpoints return both types, distinguish PRs with the `pull_request` key, and accept `state=all`; `gh api --paginate --slurp` requests every page. Search API results may be useful as additional candidate evidence, but they must not be the completeness authority because official docs cap search at 1,000 results and may return `incomplete_results=true`. [VERIFIED: src/incedental/github.py:233-296] [CITED: https://docs.github.com/en/rest/issues/issues?apiVersion=latest] [CITED: https://cli.github.com/manual/gh_api] [CITED: https://docs.github.com/en/rest/search/search]

**Primary recommendation:** use the schema 4 SQLite authority/action store and profile-optional `ensure-issue ISSUE_ID`. Verify policy and grant. Check unresolved dispatches and confirmed links first. For new work, evaluate live policy and complete duplicate coverage, select verified public evidence, validate current form and attribution, bind the screened marked payload, commit preparation, refresh inventory and atomically claim dispatch. Verify and adopt a single effect, then recheck the grant before allowing a fix.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|---|---|---|---|
| CLI request and structured handoff | Browser / Client (CLI) | API / Backend (local service) | `argparse` owns syntax and safe JSON output; publication rules stay in reusable Python, not CLI branches. [VERIFIED: src/incedental/cli.py:92-135,519-625] |
| Repository ownership and action authority | Database / Storage | API / Backend | Operator-controlled policy and issue destination must be durable; an operator-side registrar separately records expiring task grants that the normal CLI verifies before remote work and before allowing remediation. Caller text is not an authority source. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:21-26,35-39] |
| Decision applicability and suppression | API / Backend | Database / Storage | The existing pure evaluator folds immutable sourced history against supplied coordinates; publication consumes the result. [VERIFIED: src/incedental/decisions.py:1122-1344] |
| Issue/PR discovery and remote identity verification | API / Backend (`gh` transport) | GitHub service boundary | Existing fixed-argv transport owns API calls and typed identity; orchestration consumes typed rows. [VERIFIED: src/incedental/github.py:201-296,357-379] |
| Durable intent and retry reconciliation | Database / Storage | API / Backend | SQLite records preparation and the exclusive dispatch claim before POST. Retry of a claim reconciles by URL or marker only. [VERIFIED: src/incedental/intake_db.py:315-341; src/incedental/executor.py:431-479,740-785] |
| Scheduling, budgets, overnight loop, morning review, migration | Out of Phase 09 | — | These are assigned to Phases 10, 11, and 12. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:81-85; .planning/ROADMAP.md:107-141] |

## Project Constraints (from user-provided AGENTS.md)

- Use the cheapest check that establishes the claim, verify current state, and keep unchecked claims explicitly unverified.
- Make reversible in-scope choices and tag recommended automatic choices `[auto]`; do not expand public API, delete/migrate data, or affect a release without the authority provided by this phase.
- Preserve unrelated work, follow project GSD/branch/commit rules, and leave commit/push to the orchestrator for signed trailer compliance.
- Use failing controls for regression and guard claims; remove the variable before claiming causation.
- Add Hypothesis properties in `tests/test_*_properties.py` for state, authorization, serialization, and retry invariants.
- Use current Graphify relationships and confirm source. The worktree graph was queried from `graphify-out/graph.json` at the recorded current scan root, and source files below were opened directly to confirm every code claim. [VERIFIED: graphify-out/.graphify_build_state.json:1]
- Keep secrets out of code, logs, subprocess arguments, and tool input; use the authenticated `gh` CLI instead of handling tokens.
- No publication, PR, merge, release, or external mutation is authorized by this research task.

## Operator Resolution

DevFlow answer `18f7f9198afe1220` was recorded as an operator decision: **`operator_grant`**. The trusted operator-side registrar records an expiring grant scoped to the local issue, canonical repository, and immediate remediation. The CLI looks up and verifies the grant; caller text alone cannot authorize anything. The registrar is the trusted control plane and is not exposed as an ordinary caller grant-writer route. The supported threat model protects against forged/self-asserted CLI fields and stale or out-of-scope grants; it does not claim isolation from code executing with access to the operator control plane or its owned inputs.

Repository-policy population is also resolved: use the already planned explicit operator policy-writer, with no live population during Phase 09 execution or acceptance.

**Operational path (09-01, 09-02, 09-06).** The installed operator Python session uses `incedental.authority.register_task_grant`, `inspect_task_grant` and `revoke_task_grant` on the same private database as the ordinary CLI. The operator verifies the task independently and supplies scope, issuer, task reference and UTC lifetime. Inspection is read-only and revocation is append-only. Replay cannot extend or reactivate a grant. The executable README runbook uses production functions and the policy writer. Its acceptance test runs in the installed wheel with disposable records. The ordinary CLI cannot administer grants.

## Recommended [auto] Decisions for the Planner

1. **[auto] Use SQLite for both repository policy and publication actions.** Reason: it is the existing private authoritative v1.1 store, gives one transaction boundary, and avoids a second config/journal consistency problem. This is reversible internal schema design within planner discretion. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:41-43,66-69]
2. **[auto] Use `ensure-issue ISSUE_ID` as the dedicated normal CLI route.** Reason: it matches the locked behavior and the context's illustrative spelling while remaining a conventional profile-optional local command. The spelling is not a previously locked public contract. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:17-19,72-78]
3. **[auto] Make the all-state repository issue inventory the completeness authority; treat Search API responses as optional candidate enrichment.** Reason: `gh api --paginate` requests every available repository-list page, while the Search API explicitly provides at most 1,000 results and may mark results incomplete. [CITED: https://cli.github.com/manual/gh_api] [CITED: https://docs.github.com/en/rest/search/search]
4. **[auto] Preserve `list_issues()` compatibility and add a typed issue/PR inventory function.** Reason: Phase 05 callers depend on issue-only behavior, while Phase 09 needs PR rows; a new wrapper is smaller and safer than changing old semantics. [VERIFIED: src/incedental/github.py:244-296,346-354; src/incedental/executor.py:628-640]

The orchestrator should record adopted `[auto]` choices with `state add-decision`; this researcher owns only `09-RESEARCH.md`.

## Current Repository Evidence

The current database compatibility values are quoted verbatim below. Phase 09 should migrate from database schema 3 to a new version while leaving receipt schema 1 unchanged. [VERIFIED: src/incedental/intake_db.py:12-20]

<!-- DATA_F8R3N6P2_START -->
`SCHEMA_VERSION = 1`

`DATABASE_SCHEMA_VERSION = 3`

`PRIVATE_DIRECTORY_MODE = 0o700`

`PRIVATE_FILE_MODE = 0o600`

`BUSY_TIMEOUT_SECONDS = 5.0`

`_SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")`
<!-- DATA_F8R3N6P2_END -->

Current schema 3 already contains `processing_state`, `authorization_events`, `issue_links`, and the five upstream-decision tables. Their exact table names are defined in the opened source; none currently binds a repository policy, exact outbound payload, duplicate-search generation, operation marker, or remote result into one publication action. [VERIFIED: src/incedental/intake_db.py:22-38,436-624]

The current `authorization_events` shape is only `id`, `issue_id`, `recorded_at`, `decision`, and `evidence_ref`; it is insufficient by itself for BAT-04 because it does not bind destination or payload bytes. Preserve it as history or migrate its meaning explicitly; do not silently reinterpret old rows as publication authority. [VERIFIED: src/incedental/intake_db.py:492-500]

The current GitHub `Issue` model has the exact fields `repo`, `number`, `state`, `title`, and `body`; `_parse_issue()` returns `None` whenever a `pull_request` key exists. Phase 09 needs a separate typed PR result or a tagged repository item without changing the issue-only callers. [VERIFIED: src/incedental/github.py:57-67,244-266]

The exact current recovery marker is `<!-- incedental-op:{operation_id} -->`; `has_operation_marker()` accepts it only when the body contains one marker and the exact marker is a standalone normalized line. Reuse this format. [VERIFIED: src/incedental/execution_plan.py:104-113]

The legacy executor already demonstrates the required ordering: append a pending checkpoint, save the operation with a null URL, create, save the verified effect URL, then finish the local checkpoint. On resume it calls `reconcile_create()` first; missing or ambiguous markers raise instead of reposting. Retain marker verification and add an explicit dispatch claim so a crash after preparation can resume without guessing from a null URL. [VERIFIED: src/incedental/executor.py:431-479,740-785; src/incedental/github.py:363-379]

Phase 08's evaluator returns distinct current states including no history, reassessment, conflict, guidance, suppression, awaiting material evidence, and fixed evidence. Publication must consume this current result for the coordinates represented by the pending issue; it must not infer rejection from closure or blindly reuse a historical receipt snapshot. [VERIFIED: src/incedental/decisions.py:1122-1344; .planning/phases/08-agent-lookup-and-upstream-decision-history/08-LEARNINGS.md:27-41,61-67]

## Standard Stack

### Core

| Library / Tool | Version | Purpose | Why Standard |
|---|---|---|---|
| Python standard library | Project requires `>=3.15`; host reports 3.15.3 | Dataclasses, strict JSON, SQLite, hashing, subprocess | Locked zero-runtime-dependency baseline. [VERIFIED: pyproject.toml:1-7] [VERIFIED: local `python3 --version`, 2026-12-23] |
| `sqlite3` | Python stdlib binding | Policy, action intent, search evidence, links, recovery | Existing authoritative store and transaction helper. [VERIFIED: src/incedental/intake_db.py:1-18,315-341] |
| `hashlib` + `json` | Python stdlib | Canonical payload/policy/authorization digests | Existing approval pattern already hashes sorted compact JSON; a digest detects drift but is not authentication. [VERIFIED: src/incedental/execution_plan.py:97-101,203-214] |
| GitHub CLI `gh` | Host reports 2.108.0 | Authenticated REST pagination and issue creation | Existing transport, no token handling or runtime SDK. [VERIFIED: local `gh --version` and `gh api --help`, 2026-12-23] [CITED: https://cli.github.com/manual/gh_api] |

### Supporting

| Library / Tool | Version | Purpose | When to Use |
|---|---|---|---|
| Existing PII scanner | In-repo | Screen exact repo/title/labels/body/marker before intent is authorized and before send | Every outbound action and safe error/result path. [VERIFIED: src/incedental/github.py:160-180; src/incedental/executor.py:307-348] |
| Existing decision evaluator | In-repo | Determine current applicable suppression, conflict, fix, or reassessment | Before remote inventory and again if policy inputs changed. [VERIFIED: src/incedental/decisions.py:1122-1344] |
| pytest / Ruff / mypy | Project minimums `pytest>=9.2.0`, `ruff>=0.17.4`, `mypy>=2.4.1` | TDD, static quality, strict typing | Targeted per task and full phase gate. [VERIFIED: pyproject.toml:12-38] |
| Hypothesis | CI pins `6.177.1` | Publication state-machine and authority invariants | Only `tests/test_*_properties.py`; existing workflow installs it separately. [VERIFIED: .github/workflows/property-tests.yml:23-51] |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|---|---|---|
| SQLite authority/action ledger | New JSON registry plus legacy file journal | A file pair creates cross-store drift and cannot atomically adopt the verified link; SQLite is already the authoritative private store. |
| Existing `gh` subprocess transport | PyGithub, requests/httpx, direct OAuth | Adds runtime dependencies and credential handling contrary to project constraints. [VERIFIED: .planning/PROJECT.md:42-47] |
| Complete all-state inventory | Search API alone | Search is efficient but officially limited to 1,000 results and can be incomplete; it cannot prove BAT-04 coverage by itself. [CITED: https://docs.github.com/en/rest/search/search] |
| Change `list_issues()` to include PRs | Add `list_repository_items()` and keep old wrapper | Preserves Phase 05 fork inventory semantics while exposing PRs to Phase 09. [VERIFIED: src/incedental/github.py:286-296,346-354] |

**Installation:** no new runtime package. Keep `dependencies = []`; the existing property workflow supplies Hypothesis only for CI property tests. [VERIFIED: pyproject.toml:6-7; .github/workflows/property-tests.yml:45-51]

## Package Legitimacy Audit

Not applicable. This phase should install no new external runtime package. If implementation proposes one, stop and revisit the locked standard-library-plus-`gh` boundary.

## Architecture Patterns

### System Architecture Diagram

```text
agent with current-task authority
        |
        v
ensure-issue ISSUE_ID  (normal installed CLI)
        |
        v
load one local issue + occurrences + explicit destination
        |
        +--> repository policy absent/ambiguous/third-party/no immediate authority
        |         -> queue/defer, structured reason, ZERO remote calls
        |
        v
after current grant checks, resolve existing action for the canonical issue
        +--> confirmed -> verify linked issue and attribution before reuse
        +--> dispatching / pending_reconciliation -> URL or marker recovery ONLY
        +--> prepared -> keep original ID and revalidate all inputs
        |
        v
evaluate current Phase 08 decision policy for represented coordinates
        |
        +--> suppress / await evidence / conflict / unresolved fix coverage
        |         -> retain evidence, structured next action, ZERO creation
        |
        v
complete all-state GitHub inventory (issues + PRs)
        |
        +--> open issue -> verify + atomically link + return reused
        +--> closed issue -> disposition/applicability decision
        +--> PR -> assess open/merged/release coverage; PR alone never qualifies
        +--> incomplete/ambiguous -> persist pending match + defer
        |
        v
claim one investigation per canonical issue and material generation
        -> committed owner runs verifier once -> scoped conditional completion
        -> verify selected public observation rows, reproduction, rules and attribution
        -> render exact public report and standalone marker
        -> freeze argv/body -> screen exact subjects -> compute binding digest
        -> commit or revalidate prepared intent (provably unsent)
        |
        v
FINAL duplicate refresh
        +--> changed coverage/policy/payload -> invalidate and defer/revalidate
        |
        v
commit one conditional prepared -> dispatching claim with final search binding
        +--> winner only -> send once -> verify effect -> atomic link + confirmed
        +--> loser or restart after claim -> verify recorded URL or unique marker
             +--> one verified identity -> adopt atomically and confirm
             +--> zero, ambiguous or unverified -> pending_reconciliation, never repost
```

### Recommended Project Structure

```text
src/incedental/
├── authority.py          # policy, installed registrar, verification validation and routing
├── publication.py        # pure eligibility + durable action state machine
├── intake_db.py          # v4 migration and schema capability validation
├── github.py             # typed issue/PR inventory and existing create/reconcile
├── decisions.py          # existing current applicability evaluator
├── pii.py                # existing exact outbound screening
└── cli.py                # ensure-issue and policy-recording routes
README.md                 # executable installed operator and verifier workflow
skills/incident-triage/
└── SKILL.md              # issue-before-fix handoff and safe deferred outcomes
tests/
├── test_authority.py
├── test_publication.py
├── test_publication_cli.py
├── test_publication_properties.py
├── test_github.py or existing remote executor tests
└── test_intake_acceptance.py
```

New filenames are planner-discretion recommendations; existing responsibilities are source-verified. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:58-73]

### Pattern 1: Resolve Authority from Repository Policy, Never Context

Represent an operator-owned repository policy independently from observations. Map a local issue to exactly one canonical `owner/repo` destination through an explicit stored binding. The policy must carry ownership class, separate file/comment/remediate permissions, contribution-rule evidence, and a revision/digest. Missing policy, multiple candidate repositories, a personal fork, or a personal reporting project cannot elevate authority. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:21-26]

The service decision should be deterministic:

| Registry + task facts | Immediate result |
|---|---|
| Personal, filing allowed, remediation allowed, current task authorization present | Continue through decision/duplicate/payload gates. |
| Personal, no current immediate fix | Queue for Phase 10; no `gh`. |
| Third-party | Queue for Phase 10; no daytime `gh`. |
| Unknown, absent, ambiguous, or destination mismatch | Defer locally with required operator action; no `gh`. |

These branches restate locked D-04 through D-06, not new inferred policy. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:21-26]

### Pattern 2: Current Decision Policy Before Remote Work

Load the full relevant decision timeline and call `evaluate_decision_policy()` using the coordinates represented by the issue's occurrences, not merely the seed issue or an old receipt. If linked occurrences span materially different coordinates and policy results differ, defer rather than collapsing them into one authorization. A sourced applicable suppression stops publication; conflict, awaiting evidence, and unresolved fixed-release coverage also stop creation and return their existing next actions. [VERIFIED: src/incedental/decisions.py:1122-1344; .planning/phases/08-agent-lookup-and-upstream-decision-history/08-LEARNINGS.md:27-41,61-67,103-117]

### Pattern 3: Complete Typed Repository Inventory

Add a tagged repository item model that validates number, URL, state, title, body, and type. Read `repos/{repo}/issues?state=all&per_page=100` using existing pagination and preserve `pull_request` rows. Keep `list_issues()` as an issue-only compatibility wrapper. For a PR candidate, follow its pull endpoint to distinguish open/closed/merged and record the evidence; only claim released coverage when a release/version mapping is actually established. [VERIFIED: src/incedental/github.py:233-296] [CITED: https://docs.github.com/en/rest/issues/issues?apiVersion=latest] [CITED: https://docs.github.com/en/rest/pulls/pulls?apiVersion=latest]

Candidate matching should be broad and deterministic over stored technical evidence plus remote title/body, preserve every plausible issue/PR match, and treat an unparseable page, conflicting duplicate row, transport failure, or unresolved candidate as incomplete coverage. A PR alone cannot satisfy the qualifying-issue response. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:28-33]

### Pattern 4: Verify Evidence and Bind the Exact Screened Payload

The installed trusted process passes a callable to `investigate_novel_issue`. It checks current authority, rejection history and complete issue/PR coverage before expensive work. Only a novel preflight permits an atomic SQLite claim unique per canonical issue and material generation. Compute the generation from technical scope, destination, relevant rules, decisions and distinct public evidence. Repeated reads and private-only recurrences at known coordinates preserve it. Persist the owner token, selected sources and preflight. Only the committed winner invokes the verifier outside the transaction. Contenders reuse the finding or hold. Never restart an interrupted owner automatically.

The owner returns dated reproduction results for each coordinate, with verifier, immutable run reference, expected and actual outcomes and selected observation IDs. Internal `record_publication_verification` rechecks owner, generation, scope, eligibility and sources before atomically storing all validated results and completing the claim. Stale or unclaimed results cannot qualify. Verification supplies facts without a second filing approval.

Join each selected observation to its canonical issue and `publishable_texts` row. Verify current digests, scope, freshness and agreement. Coalesce identical verified public content per coordinate in stable coordinate and observation-ID order. Hold missing, conflicting, stale or unverifiable selections. Only selected public text supplies the report title, affected coordinate, reproducible steps, expected and actual behavior and target-specific answers. A clean PII scan never authorizes use of private diagnostics. Bind all source IDs, content digests, verifier provenance, rule revisions and rendered template digest locally.

Check the repository-bound contribution rules, required attribution, field mappings, choices and label permissions. Use `render_template` on the matching pinned profile when a form is required. Reject fallback or changed forms. Use a standard layout only under explicit no-template policy. Verify required attribution again on the returned or reused issue before allowing edits.

Build the body with the operation marker first, then call existing `prepare_create()` to freeze exact argv/body and scan its `subjects`. Persist a deterministic digest over destination plus the exact prepared argv/body and labels, together with the repository-policy revision, authorizing actor/rule/reference, duplicate-search evidence generation, and operation ID. Any change invalidates the action and requires fresh search/screen/authorization. SHA-256 is a drift detector here, not proof of operator identity. [VERIFIED: src/incedental/github.py:160-180; src/incedental/execution_plan.py:97-113; .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:23-26,35-39]

### Pattern 5: Commit Preparation and Dispatch Separately

A short transaction commits `prepared` (exact unsent bytes, binding, search evidence, operation ID, no claim). A unique active create per canonical issue prevents a fresh ID or changed destination from racing an unresolved action. Revalidate prepared inputs and refresh complete duplicate coverage outside the lock. The final transaction checks the version, binding, grant, policy and absence of a link and conditionally advances the same prepared row to `dispatching` with the final search generation. Only the one invocation that changed a row and successfully committed may send immediately. Keep network I/O outside SQLite transactions.

A crash before claim commit leaves no claim. A committed `dispatching` row means a send is possible even if the sender died before spawning gh. Race losers and restarts treat this and `pending_reconciliation` as read-only remote recovery paths after current grant verification. Verify the recorded URL or unique exact marker in the original repository. Atomically link and mark `confirmed` on verified non-PR identity. Never downgrade a confirmed action. Zero, multiple, incomplete or unverifiable matches retain `pending_reconciliation` and a safe next action. Elapsed time, an absent URL or a replacement grant never allows another send. See 09-05 and the existing URL/marker and transaction primitives in `src/incedental/github.py` and `src/incedental/intake_db.py`.

The GitHub create endpoint documents `201 Created` plus failure statuses, but the consulted official documentation does not establish a retry-idempotency key for this workflow. Do not infer one; the marker reconciliation is the safety mechanism. [CITED: https://docs.github.com/en/rest/issues/issues?apiVersion=latest]

### Anti-Patterns to Avoid

- **Infer personal ownership from the reporting repository or fork:** explicitly forbidden; only the operator registry authorizes. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:23-26]
- **Treat a closed issue as rejection:** run the Phase 08 policy evaluator against current coordinates. [VERIFIED: src/incedental/decisions.py:1122-1344]
- **Treat a PR as the required issue:** retain it as coverage evidence; D-10 forbids satisfying issue-before-fix with a PR alone. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:30-33]
- **Use Search API success as complete coverage:** `incomplete_results=false` does not remove the documented 1,000-result cap; use complete repository pagination as authority. [CITED: https://docs.github.com/en/rest/search/search]
- **Authorize title/body and append marker later:** the marker is outbound content and must be included before screening and digesting. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:23-26,35-39]
- **Blindly retry a timeout:** the existing transport maps timeouts to `gh_timeout`; pending intent must reconcile first. [VERIFIED: src/incedental/github.py:201-223,363-379]
- **Echo private diagnostics into draft/error output:** only separately supplied publishable text may leave the private store. [VERIFIED: .planning/phases/07-sqlite-intake-and-duplicate-detection/07-CONTEXT.md:37-42]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| GitHub authentication/HTTP | Token store or HTTP client | Authenticated `gh api` / existing `_run()` | Existing fixed argv, noninteractive env, timeout, response validation. [VERIFIED: src/incedental/github.py:26-34,201-241] |
| Durable concurrency | JSON file and ad hoc locks | Existing SQLite `write_transaction()` | Bounded `BEGIN IMMEDIATE`, rollback on failure, busy normalization. [VERIFIED: src/incedental/intake_db.py:315-341] |
| Current rejection/fix policy | Closure/state heuristics | `evaluate_decision_policy()` | Already preserves scope, retirement, conflict, guidance, and fixes. [VERIFIED: src/incedental/decisions.py:1122-1344] |
| PII checks | New regex pass over body only | `prepare_create().subjects` + existing `scan_strings()` | Covers repo/title/labels/arguments/body including marker. [VERIFIED: src/incedental/github.py:160-180; src/incedental/executor.py:307-348] |
| Retry identity | Title search or timestamp | Existing opaque operation marker + URL/marker reconciliation | Title is mutable/non-unique; marker is exact and already verified. [VERIFIED: src/incedental/execution_plan.py:104-113; src/incedental/github.py:357-379] |
| Property runner | New Hypothesis setup | Existing `property-tests.yml` and `tests/conftest.py` profiles | CI already selects `test_*_properties.py` and pins Hypothesis. [VERIFIED: .github/workflows/property-tests.yml:1-51; tests/conftest.py:267-288] |

**Key insight:** the hard problem is not the POST; it is preserving evidence that the exact authorized action was either never sent or was already adopted. Existing transport, SQLite, screening, and decision primitives already cover the mechanics.

## Common Pitfalls

### Pitfall 1: Authority Collapses into Target Discovery

**What goes wrong:** a repository discovered from an observation, reporting checkout, or fork is treated as owned and immediately writable.

**Why it happens:** discovery and authorization are represented by the same string.

**How to avoid:** explicit issue-destination binding plus a separately versioned operator policy; no unique authorized policy means no remote call. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:21-26]

**Warning signs:** helper names such as `is_personal_repo()` infer from owner names, fork remotes, or cwd.

### Pitfall 2: Search Covers Issues but Silently Drops PRs

**What goes wrong:** the existing parser returns `None` on `pull_request`, so a superficially complete inventory misses all PR matches.

**Why it happens:** `list_issues()` was designed for fork mirror inventory.

**How to avoid:** typed issue/PR parsing plus compatibility filtering at the old public function boundary. [VERIFIED: src/incedental/github.py:244-296]

**Warning signs:** PR fixture rows produce an empty candidate set or no follow-up pull read.

### Pitfall 3: Historical Decision Is Applied to the Wrong Coordinates

**What goes wrong:** a prior suppression or fix is applied because it is active somewhere, not because it covers the current affected version/revision.

**Why it happens:** seed issue coordinates or historical receipt snapshots replace current occurrence coordinates.

**How to avoid:** evaluate current policy for every represented coordinate set; if results diverge, hold. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-LEARNINGS.md:27-41,61-67]

**Warning signs:** publication reads only `issues.dependency_version` while linked occurrences contain other coordinates.

### Pitfall 4: Authorization Digest Omits a Material Input

**What goes wrong:** destination, marker, labels, policy revision, or actor changes without invalidating authorization.

**Why it happens:** digest covers only title/body or is computed before marker insertion.

**How to avoid:** digest the prepared destination/argv/body plus policy and authorization identity; property-test one-field mutations. [VERIFIED: src/incedental/github.py:160-180; src/incedental/execution_plan.py:97-113]

**Warning signs:** payload mutation tests still resolve to the same stored action.

### Pitfall 5: Timeout Becomes a Second Post

**What goes wrong:** remote creation succeeds, local acknowledgment fails, and retry creates another issue.

**Why it happens:** intent is stored after POST or a null URL is interpreted as “not created.”

**How to avoid:** commit marker-bearing intent first; reconcile URL/marker on every pending retry; zero/multiple matches remain pending. [VERIFIED: src/incedental/executor.py:431-479,740-785]

**Warning signs:** fake `gh` create count becomes 2 after an injected post-success crash.

### Pitfall 6: Final Duplicate Check Is Not Bound to the Action

**What goes wrong:** an earlier complete search authorizes creation after payload, destination, policy, or remote inventory changed.

**Why it happens:** “searched” is a boolean instead of stored evidence/generation.

**How to avoid:** record search inputs/results/completion time or generation in the action binding, refresh immediately before send, and invalidate on any material change. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:28-39]

**Warning signs:** tests can mutate remote fixtures between preflight and send without blocking creation.

## Code Examples

Verified reusable patterns from the current repository:

### Freeze and Screen the Exact Outbound Post

<!-- DATA_D5H9S2L7_START -->
```python
post = github.prepare_create(
    profile.upstream_repo,
    cluster.draft_title,
    cluster.draft_body,
    cluster.draft_labels,
)
_scan_outbound(profile, plan.log_path, post.subjects, index)
```
<!-- DATA_D5H9S2L7_END -->

This is the existing pattern to reuse after the Phase 09 recovery marker has been inserted and before action intent is persisted. [VERIFIED: src/incedental/executor.py:319-348]

### Reconcile Before Further Write

<!-- DATA_C3W8J1T6_START -->
```python
def reconcile_create(repo: str, operation_id: str, url: str | None) -> Issue:
    if url is not None:
        return _verify_issue_marker(read_issue(repo, issue_number(url, repo)), operation_id)
    matches = [
        issue for issue in list_issues(repo) if has_operation_marker(issue.body, operation_id)
    ]
    if len(matches) != 1:
        reason = "operation_not_found" if not matches else "operation_ambiguous"
        raise GitHubError(reason)
    return matches[0]
```
<!-- DATA_C3W8J1T6_END -->

Use this reconciliation behavior for dispatching or pending_reconciliation on restart. A prepared intent has no dispatch claim and takes the revalidation path. [VERIFIED: src/incedental/github.py:363-373]

## State of the Art

| Old Approach | Current Phase 09 Approach | Impact |
|---|---|---|
| Legacy digest-bound plan + file journal beside Markdown log | Exact action binding + intent/result in authoritative SQLite | Overnight processing can reuse the link without cross-store recovery. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:17-18,35-39] |
| Issue-only repository list | Typed issue and PR inventory across open/closed state | DUP-04 and D-10 can preserve PR evidence instead of dropping it. [VERIFIED: src/incedental/github.py:244-296] |
| Historical receipt or closure heuristic | Current `evaluate_decision_policy()` at action time | Suppression/fix evidence respects current scope and conflicts. [VERIFIED: src/incedental/decisions.py:1122-1344] |
| Per-batch explicit approval | Recorded standing rule or actor bound to exact content | Routine eligible publication can proceed while changed content revalidates. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:23-26] |

**Deprecated/outdated for this phase:** using the file journal as the new v1.1 action store, filtering PR rows during duplicate coverage, and treating a successful preflight search as indefinitely reusable.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|---|---|---|
| A1 | `[ASSUMED]` The internal new schema can be version 4 and can use separate repository-policy, issue-destination, search-evidence, and publication-action tables. | Recommended architecture | Planner may choose different normalized tables; behavior contracts are unchanged. |
| A2 | `[RESOLVED — operator]` Caller-supplied `actor` plus `authority_ref` is audit evidence only. Immediate remediation requires a current expiring grant from the trusted operator-side registrar, scoped to local issue, canonical repository, and action. | Authority/payload binding | The normal CLI must fail closed on missing, forged, expired, revoked, or mismatched grants and must not expose a caller grant writer. |
| A3 | `[ASSUMED]` Complete all-state repository inventory plus conservative local candidate matching is acceptable for immediate personal repositories. | Duplicate search | Very large repositories may need a Phase 10 budgeted/indexed strategy, but incomplete coverage must still defer. |
| A4 | `[ASSUMED]` `ensure-issue` is the preferred public command spelling. | CLI | Renaming before release is cheap; context explicitly left spelling to planner discretion. |
| A5 | `[RESOLVED — planner discretion]` Phase 09 uses the planned explicit local operator policy-writer; acceptance performs no live registry population. | Open Questions | The writer remains operator-controlled and separate from observation intake and task-grant verification. |

The remaining assumptions are implementation choices within approved discretion. A2 and A5 are resolved and no longer open planning assumptions.

## Open Questions (RESOLVED)

1. **RESOLVED — What is the trusted source for current-task authorization?**
   - Operator decision: a trusted operator-side registrar records an expiring local task grant scoped to the local issue, canonical repository, and immediate remediation. The normal CLI independently looks up and verifies scope, validity interval, freshness, and revocation before any remote operation and again before it returns a result that allows remediation.
   - Boundary: caller-supplied actor/reference text is retained only as durable audit evidence. It cannot mint, select, extend, or replace the verified grant. Filing permission remains a separate operator-policy input, and the publication action binds both the filing authorization and the actual verified grant provenance.
   - Threat model: the registrar and its operator-owned inputs are trusted control-plane components. The plan does not claim OS-level isolation from a process that already controls that plane.

2. **RESOLVED — How are operator repository policies initially populated?**
   - Planner decision: include the explicit operator-controlled strict-JSON policy writer already adopted by the plans; it performs no remote call, infers nothing from a profile/fork/reporting repository, and uses exact replay/revision semantics matching `record-decision`.
   - Execution boundary: tests use disposable policy rows; Phase 09 performs no live operator registry population.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|---|---|---:|---|---|
| Python | Runtime/tests | ✓ | 3.15.3 | Project requires `>=3.15`. [VERIFIED: local command; pyproject.toml:6] |
| `uv` | Environment/build | ✓ | 0.13.10 | Existing project toolchain. [VERIFIED: local `uv --version`, 2026-12-23] |
| `gh` | GitHub inventory/create/reconcile | ✓ | 2.108.0 | None within locked scope. [VERIFIED: local `gh --version`, 2026-12-23] |
| Graphify | Relationship discovery | ✓ | 0.9.132 | Direct source inspection used for confirmation. [VERIFIED: local `graphify --version`, 2026-12-23] |
| `.venv` dev tools | Local targeted commands | ✗ in this worktree | — | Run `uv sync --locked` before execution, then use established `.venv/bin/...` commands. [VERIFIED: local availability probe, 2026-12-23] |
| Hypothesis | Property CI | Workflow-provided | 6.177.1 | `uv run --with` command in workflow. [VERIFIED: .github/workflows/property-tests.yml:45-51] |

**Missing dependencies with no fallback:** none for planning. `gh` is present; live authentication was not exercised because research authorizes no remote mutation.

**Missing dependencies with fallback:** local `.venv`; execution should create it with the locked `uv` environment before running repository checks.

## Validation Architecture

Nyquist validation and security enforcement are enabled. [VERIFIED: .planning/config.json:23-28,52-54]

### Test Framework

| Property | Value |
|---|---|
| Framework | pytest `>=9.2.0`; Hypothesis `6.177.1` in the dedicated property job. [VERIFIED: pyproject.toml:12-13; .github/workflows/property-tests.yml:45-51] |
| Config file | `pyproject.toml`. [VERIFIED: pyproject.toml:36-38] |
| Quick run command | `timeout 90s .venv/bin/python -m pytest -q tests/test_authority.py tests/test_publication.py tests/test_publication_cli.py` |
| Incumbent regression | `timeout 120s .venv/bin/python -m pytest -q tests/test_decisions.py tests/test_intake_db.py tests/test_intake_matching.py tests/test_execute_remote.py` |
| Full suite command | `timeout 300s .venv/bin/python -m pytest -q` |
| Static gates | `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src tests` |
| Property command | `uv run --locked --python 3.15.2 --with 'hypothesis==6.177.1' pytest tests -o python_files='test_*_properties.py'` [VERIFIED: .github/workflows/property-tests.yml:40-51] |

The full-suite/static command forms are the established Phase 08 validation commands; the proposed Phase 09 quick filenames are Wave 0 gaps. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-VALIDATION.md:18-20,126-133]

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|---|---|---|---|---|
| OWN-01 | Installed operator grant lifecycle and qualifying issue | integration + CLI | `timeout 300s .venv/bin/python -m pytest -q tests/test_intake_acceptance.py` plus 09-06 named report gate | extend existing |
| OWN-02 | Personal target without immediate fix queues with zero gh calls | unit + control | `timeout 90s .venv/bin/python -m pytest -q tests/test_authority.py` | ❌ Wave 0 |
| OWN-03 | Third-party target produces no daytime remote action | unit + installed guard | `timeout 300s .venv/bin/python -m pytest -q tests/test_authority.py tests/test_intake_acceptance.py` | ❌ / extend existing |
| OWN-04 | Unknown/ambiguous destination stays local; reporting project/fork cannot elevate | property + unit | `pytest -q tests/test_authority.py tests/test_publication_properties.py -k routing` | ❌ Wave 0 |
| DUP-04 | Open/closed issues and PRs plus current decision history are checked; incomplete/final duplicate blocks create | transport + integration | `pytest -q tests/test_publication.py tests/test_execute_remote.py -k 'duplicate or pull_request or incomplete'` | ❌ / extend existing |
| BAT-04 | Verified public content and rule binding, dispatch claims and recovery | property + fault integration | `timeout 90s .venv/bin/python -m pytest -q tests/test_publication.py` plus the pinned property command | ❌ Wave 0 |

### Required Failing Controls

1. **Authority non-inference:** same issue, target policy, and verified grant, vary only reporting project/fork ownership or caller actor/reference. Routing must not change. Then change only the operator registry row or actual registrar grant and require only the defined branch to change. This isolates the causal authority inputs.
2. **Separate permission and grant matrix:** filing allowed but remediation denied, remediation allowed but grant missing, forged/self-asserted, expired, revoked, wrong issue/repository/action, commenting denied, and fully allowed. Only a current correctly scoped registrar grant plus independent filing/remediation permissions reaches duplicate or remote work. Use single-variable controls for validity, expiry, scope, and revocation/freshness.
3. **PR inclusion red control:** fixture inventory has one matching PR and one unrelated issue. The baseline PR-filtering parser misses it; the Phase 09 parser preserves it and holds/assesses coverage.
4. **All-state coverage:** open issue, closed issue, open PR, merged PR across multiple pages produce the same deterministic typed set regardless of page partition/order. A malformed/conflicting/missing page blocks creation.
5. **Decision applicability:** an applicable sourced rejection suppresses; change only affected coordinates beyond its scope and require reassessment. A closed issue without sourced policy never becomes rejection.
6. **Exact binding mutation:** after authorization, mutate one of destination, title, body, labels, marker, policy revision, filing authorizer/rule/reference, verified grant ID/provenance/scope/expiry/revocation generation, or final-search generation. Each mutation must invalidate the action before `gh`; changing caller audit text alone must never manufacture a valid grant.
7. **Screened marker control:** unsafe text in the marker-bearing exact body rejects before action intent or remote call; a safe body passes. Assert planted private text is absent from stdout/stderr and publishable rows.
8. **Post-success interruption:** fake `gh` records the issue then exits/raises before local URL save. Restart must find the unique marker, return the original number/URL, persist one link, and leave fake create count exactly 1.
9. **Ambiguous/missing reconciliation:** zero or two marker matches after uncertain write keep the action pending and create count unchanged. Do not “prove no effect” from a failed lookup.
10. **Final-check race:** add a duplicate after initial search but before send. Final refresh must stop creation and retain the match.
11. **Installed normal route:** build the wheel and run the production README grant lifecycle in its interpreter, then call the console with unchanged inputs before and after revocation. Reject grant-writer attempts. Run the complete installed acceptance module and require all seven named tests from 09-06 to pass in its JUnit report. A missing or skipped required case must fail validation.
12. **Evidence and disclosure:** independently remove a verified source, selected public row, required field or attribution. Each blocks creation. PII-clean private canaries must never reach authorized bytes, transport or output.
13. **Claim boundary:** crash before and after claim commit. The former can resume after fresh checks, the latter cannot send on retry even with zero marker matches. Race two real connections on the same file and require one dispatch claim, one create and one confirmed link.
14. **Investigation ordering:** count verifier starts. Rejection, matches and incomplete inventory give zero. Concurrent recurrences and later private-only repeats share one start. Wrong owners and stale results cannot complete the claim.

### Required Property Tests

Create `tests/test_publication_properties.py` so the existing `property-tests` job collects it. [VERIFIED: .github/workflows/property-tests.yml:1-51]

- **Routing/grant invariant:** for generated reporting-project/fork identities and caller audit text, the result depends only on explicit destination, registry policy, independent permissions, and a currently valid registrar grant scoped to issue/repository/immediate-remediation; expiry, revocation, or scope mismatch always blocks.
- **Binding invariant:** any generated one-field mutation of material action input, filing authority, or verified grant provenance/scope/freshness changes the binding or makes stored authorization invalid.
- **Retry invariant:** for generated crash points, retries and competing operation IDs, one canonical issue produces at most one remote create and one verified link. Only unsent preparation can resume dispatch.
- **Disclosure invariant:** vary private observation fields and row order while public evidence is fixed. No private text becomes public and missing verification cannot authorize creation.
- **Inventory invariant:** generated page partitions/order/duplicate identical sightings produce the same typed issue/PR set; conflicting duplicate identities fail closed.
- **Policy invariant:** generated uncovered coordinates cannot inherit suppression merely because a decision is active for another coordinate set.

### Sampling Rate

- **Per task commit:** targeted test file plus its named failing control; schema work also runs `tests/test_intake_db.py`.
- **Per wave merge:** Phase 09 quick set, incumbent regression, and property tests.
- **Phase gate:** installed-wheel scenario, full suite, Ruff lint/format, strict mypy, property job, and exact-head GitHub checks before `$gsd-verify-work`.

### Wave 0 Gaps

- [ ] `tests/test_authority.py` — registry input, unique destination, permission matrix, non-inference.
- [ ] `tests/test_publication.py` — policy fold, issue/PR inventory, exact action binding, intent/reconciliation/create transaction flow.
- [ ] `tests/test_publication_cli.py` — structured `ensure-issue` success/defer/error contracts.
- [ ] `tests/test_publication_properties.py` — routing, binding, retry, inventory, policy invariants.
- [ ] Extend transport fixtures/tests for PR rows, multi-page inventory, and post-success interruption.
- [ ] Extend `tests/test_intake_acceptance.py` for the installed normal route and forbidden remote-call controls.
- [ ] Restore the locked `.venv` with `uv sync --locked` before using established local commands.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---|---|---|
| V2 Authentication | Yes, external boundary | Delegate authentication to `gh`; never read/store tokens. Verify expected host/repository identity on every response. [VERIFIED: src/incedental/github.py:29-34,233-241,278-296] |
| V3 Session Management | No | The locked design is a per-invocation CLI using authenticated `gh`; scheduling/daemon-like processing is deferred to Phase 10. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:41-43,81-85] |
| V4 Access Control | Yes | Operator repository policy, independent action permissions, separately verified expiring task grants, durable grant provenance, exact actor/rule audit, and fail-closed routing. [VERIFIED: .planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md:21-26] |
| V5 Input Validation | Yes | Strict bounded JSON, repository pattern validation, typed REST parsing, parameterized SQLite, duplicate-key rejection, exact PII screening. [VERIFIED: src/incedental/config.py:77-80; src/incedental/github.py:226-266; src/incedental/decisions.py:31-84,319-403] |
| V6 Cryptography | Limited | SHA-256 binds canonical content for drift detection; never present it as a signature or identity proof. [VERIFIED: src/incedental/execution_plan.py:97-101,203-214] |

### Known Threat Patterns for Local Python/SQLite + `gh`

| Pattern | STRIDE | Standard Mitigation |
|---|---|---|
| Reporting project/fork spoofs ownership | Spoofing / Elevation | Explicit operator policy keyed by canonical repo; property-test non-inference. |
| Caller text self-asserts current-task authority | Spoofing / Elevation | Ordinary CLI has no grant writer; look up the operator-registrar grant and verify issue/repository/action scope, time validity, and revocation before remote work and remediation. |
| Caller changes payload after authorization | Tampering | Exact prepared-payload digest plus policy/actor/search generation; revalidate on change. |
| Authorizer cannot be reconstructed | Repudiation | Store actor/rule/reference as audit data plus the independently verified grant ID, issuer provenance, scope, validity/revocation generation, policy revision, payload digest, time, and issue/action IDs. |
| Private diagnostic reaches GitHub/error output | Information disclosure | Separate publishable text, exact subject screening, planted-marker controls. |
| Timeout causes duplicate issue | Tampering / Repudiation | Require a committed single-winner claim before POST. Recover possible sends only by verified identity. |
| Huge or incomplete remote inventory | Denial of service | Bounded subprocess timeout, paginated typed parsing, incomplete outcome defers; Phase 10 owns budgets. |
| PR mistaken for qualifying issue | Spoofing | Explicit item kind and issue-only qualification; PR evidence remains pending/coverage metadata. |
| Search/API response injects instructions | Spoofing / Elevation | Treat all remote text as data only; deterministic matching and rendering; never execute content. |

## Sources

### Primary (HIGH confidence repository evidence)

- `.planning/phases/09-ownership-routing-and-github-publication/09-CONTEXT.md` — locked authority, duplicate, payload, and interruption decisions.
- `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `docs/MVP-PRD.md` — OWN-01–04, DUP-04, BAT-04 and acceptance boundaries.
- `src/incedental/github.py`, `execution_plan.py`, `executor.py` — fixed `gh` transport, markers, reconciliation, legacy intent ordering.
- `src/incedental/intake_db.py`, `decisions.py`, `intake_store.py` — schema 3, transactions, current policy, stable issue/occurrence records.
- `src/incedental/cli.py`, `pii.py`, and tests/workflows — normal entry point, screening, validation/property infrastructure.
- Graphify `graphify-out/graph.json` — 4,691-node current-worktree relationship discovery; direct opened source confirms every code claim.

### Official documentation (MEDIUM confidence via classify-confidence seam)

- https://docs.github.com/en/rest/issues/issues?apiVersion=latest — issue endpoints include PR rows, `pull_request` discriminator, `state=all`, create status.
- https://docs.github.com/en/rest/search/search — 1,000-result limit and `incomplete_results` behavior.
- https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests — default issue/PR search and type qualifiers.
- https://cli.github.com/manual/gh_api — `--paginate` and `--slurp` behavior.
- https://docs.github.com/en/rest/pulls/pulls?apiVersion=latest — pull detail/merge evidence.

### Tertiary (LOW confidence)

- None used as authority. New internal schema names and command spelling are listed explicitly in the Assumptions Log.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — locked project baseline and current local tool probes.
- Architecture: HIGH for reuse/order; MEDIUM for new table/module names because planner discretion remains.
- GitHub behavior: MEDIUM — current official docs plus local CLI help, classified MEDIUM by the research seam.
- Pitfalls/validation: HIGH — derived from locked requirements, existing recovery code, Phase 08 learnings, and established property workflow.

**Research date:** 2026-12-23
**Valid until:** 2027-01-06 for GitHub CLI/API details; repository findings remain valid only for worktree head `474dd2a346ad785224500f7b705413aaab7a967e`.
