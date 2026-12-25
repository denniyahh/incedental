---
phase: 09-ownership-routing-and-github-publication
verified: 2026-12-25T13:48:59Z
status: passed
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
  - README.md
  - skills/incident-triage/SKILL.md
  - src/incedental/authority.py
  - src/incedental/cli.py
  - src/incedental/github.py
  - src/incedental/intake_db.py
  - src/incedental/pii.py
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
  - tests/test_publication_recovery.py
covered_digest: "v4:sha256:6e42a91fdf828008a5a6b347a8e90c431ef34c9e7c369ee21445b137ef94117e"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 14
  total: 14
  not_honored: []
re_verification:
  previous_status: passed
  previous_score: 6/6
  previous_verified: 2026-12-24T18:39:23Z
  gaps_closed:
    - "Since the previous record (implementation c8100ba): a new post is refused without --config, is screened with the profile's pii_patterns, and goes out only under the pattern set the policy revision pins (#50, #64)."
    - "link-issue links a named open issue explicitly, and duplicate matching uses the error code, the component or the package name (#60)."
    - "Each task grant is bound to the policy revision it was issued under; a policy change revokes the issue's grants; an unbound grant authorizes nothing (#64, #65)."
    - "Operator-only dismiss_duplicate_match, refused for a linked issue and while a create is unreconciled (#64, #65, b630f6d)."
    - "Stale prepared creates are retired to publication_invalidations; verifier approval and proof freshness are enforced at record, selection and dispatch; the proof is part of the action binding (#51, #54, #56, #62, #63)."
    - "Grant loss stops GitHub contact at each remote step; reuse survives grant renewal; failed reproduction abandons its claim (#52, #53, #55, #57, #58, #59, #61)."
  gaps_remaining: []
  regressions: []
advisory:
  - finding: "Policy input: a policy may set attribution.exempt and still carry a section and fields (the exemption wins), and record-policy does not screen policy text (#66)."
    category: other
    reason: "Tracked in #66 as contradicting plan 09-01/09-02 task text; not a roadmap criterion or a frontmatter must-have. Outbound posts are still screened as a whole."
    evidence_status: "confirmed by code reading (authority.py:214-215, cli.py:310-338); no failing test"
  - finding: "The pinned screening digest is not in the action binding or the dispatch snapshot, and --config is checked after the remote duplicate listing (#66)."
    category: security
    reason: "The pin is protected only by policy revisions being immutable; no path that posts under another pattern set was found."
    evidence_status: "confirmed by code reading (publication.py:2397-2425, 2169-2282, 1361-1383); no failing test"
  - finding: "Only ATX headings end the attribution section; verification and rendering normalize expected/actual differently (#66)."
    category: other
    reason: "Reported by the external review as not reproduced; not reproduced here either."
    evidence_status: "none provided"
  - finding: "A crash between the dispatch claim and the send leaves the create reconcile-only for good, and there is no command to undo a link or a dismissal (#66)."
    category: architectural
    reason: "At-most-once holds; the cost is a stranded local issue that only a store edit can release."
    evidence_status: "behaviour shown by tests/test_publication.py:1014 (never reposts); no retire path exists in the code"
  - finding: "inspect_task_grant reports a grant with no bound policy revision as active although it authorizes nothing (#66, recorded in a comment on the issue rather than its body)."
    category: other
    reason: "Misleading operator read-out only; resolve_authority and ensure-issue refuse such a grant."
    evidence_status: "confirmed by code reading (authority.py:657-697 does not join task_grant_policies)"
  - finding: "An identical public recurrence changes the material generation and needs a new verification (#66)."
    category: other
    reason: "Plan 09-04 task text excludes recurrence counts from the generation; the frontmatter must-have (private-only recurrence reuses the finding) holds. Needs an operator decision per #66."
    evidence_status: "confirmed by code reading (publication.py:484-490)"
  - finding: "Disputed (Codex round 10): a store holding both a link and a dismissal for the same issue would still authorize reuse."
    category: security
    reason: "Not fixed. The current code refuses to create that state in either order; it could only have been written by 2a1f49a."
    evidence_status: "reuse of a stored link does not consult dismissals (publication.py:1206-1207); state not reproduced through the current API"
  - finding: "b630f6d (dismissal refusal during an unreconciled create, resolved-id dismissal lookup, upgrade test) has no external review."
    category: other
    reason: "Stated in the external review summary. Mutation controls run for this report turn its tests red, which is not a substitute for that review."
    evidence_status: "controls M1, M2 and M6 in this report"
  - finding: "No behaviour was exercised against live GitHub; every remote call ran against the simulated gh."
    category: other
    reason: "09-VALIDATION.md declares no live manual step. The issue listing endpoint predates the phase; the pull-request read is new and has only simulated coverage."
    evidence_status: "none provided"
  - finding: "A single component word can hold a post behind unrelated open issues, cleared one operator dismissal per call (verifier observation)."
    category: other
    reason: "Fail-closed by design; a usability cost for the immediate handoff in a repository with many issues."
    evidence_status: "tests/test_publication_recovery.py:2111 shows the 55-then-56 sequence; not a defect"
coincidental_reliance_items:
  - truth: "The installed agent/operator handoff uses production CLI/package entry points, keeps log offline, and does not move Phase 10-12 work into this phase."
    reason: fixture-only
    harden: "Run the documented chain (log, record-policy --config, register_task_grant, investigate_novel_issue, ensure-issue --config) end to end from the built wheel instead of building state with test helpers and an in-place screening pin (#66)."
---

# Phase 9: Ownership Routing and GitHub Publication Verification Report

**Phase Goal:** An agent doing an authorized personal fix can obtain the required issue immediately, and each remote action can be validated and safely resumed.
**Verified:** 2026-12-25T13:48:59Z
**Status:** passed
**Re-verification:** Yes — after 13 implementation commits that fixed externally reviewed defects and added operator-approved behaviour

**Verified commit:** `8bc50da` on `feature/phase-09`. The request named `2985ade`; `8bc50da` ("docs(09): extract phase 09 learnings") landed on the branch at 2026-12-25T13:32:20Z while this verification ran. It changes `.planning/STATE.md` and adds `09-LEARNINGS.md` only: `git diff --stat 2985ade..8bc50da -- src tests README.md skills` is empty, so the implementation is the one at `2985ade`. `git log c8100ba..8bc50da` holds 19 commits, 13 of which change `src/` or `tests/`.

The previous record was written against implementation `c8100ba` and passed 6/6. It had no open gaps, so every truth was verified again in full rather than spot-checked.

## Goal Achievement

### Observable Truths

All remote behaviour below ran against the simulated `gh`. Line numbers are at `8bc50da`.

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | An authorized immediate personal fix obtains an existing or newly filed issue with required attribution before work starts. The recorded link prevents a later duplicate filing. | ✓ VERIFIED | `ensure_issue` resolves authority first and reuses a stored link or creates only after a complete novel preflight, ready proof and a profile (`src/incedental/publication.py:1276-1407`). An unlinked open match is returned as `confirmed_open_issue` and adopted only through `link_issue` (`publication.py:1410-1480`), which requires an open issue, a recorded identifier, the policy's attribution and unchanged authority (`publication.py:1483-1622`), then links inside one transaction (`publication.py:1144-1160`, `1198-1269`). A new report that would fail the attribution check is refused before it is prepared (`publication.py:1842-1851`); a created issue's link, effect and confirmed state are written together (`publication.py:2028-2088`). A link blocks any later create (`publication.py:563-576`, `2186-2199`; `src/incedental/intake_db.py:795-800`, `812`). Tests passed: `tests/test_publication_cli.py:146`, `260`, `524`; `tests/test_publication_recovery.py:449`, `469`, `1219`, `1249`, `1263`, `2013`; `tests/test_publication.py:1065`; `tests/test_publication_properties.py:641`. Verifier probe: the documented chain created one attributed issue and, separately, linked an existing one (see Behavioral Spot-Checks). |
| 2 | Personal observations without an immediate fix and third-party observations remain queued for overnight processing. An unknown or ambiguous target stays local until authority and destination are established. | ✓ VERIFIED | `_fold_authority` routes from stored destination, policy and grant rows only: no or ambiguous destination and missing policy block (`src/incedental/authority.py:883-905`), third party routes overnight (`957-964`), unknown ownership blocks (`965-971`), personal without an immediate fix routes overnight (`979-986`). `route-authority` reads only the local store (`src/incedental/cli.py:530-569`). Tests passed: `tests/test_authority.py:125`, `373`, `385`, `397`, `417`; `tests/test_publication_properties.py:139`; `tests/test_intake_acceptance.py:1483`, `1502`. |
| 3 | Reports sharing a candidate get one investigation after checking rejection history and open and closed upstream issue and PR matches. An incomplete search or a duplicate found during the final check prevents creation. | ✓ VERIFIED | The inventory lists every state and keeps pull requests typed (`src/incedental/github.py:290-312`, `373-382`). Candidates are items naming every word of the recorded code, component or package name (`publication.py:213-234`), minus operator dismissals for this issue (`publication.py:341`, `397-403`). `fold_current_publication` applies per-coordinate decision policy (`publication.py:259-319`, `475-483`). One claim per issue and material generation (`publication.py:589-677`; `intake_db.py:753`). The final listing runs after the binding check and before the dispatch claim; an incomplete listing holds and a match retires the unsent action with its evidence (`publication.py:2520-2535`). Tests passed: `tests/test_publication.py:93`, `130`, `149`, `176`, `233`, `252`, `294`, `426`, `465`, `1024`; `tests/test_publication_recovery.py:1135`, `1157`, `1378`, `1906`, `2111`, `2147`; `tests/test_publication_properties.py:187`, `211`, `697`, `827`. |
| 4 | Outbound actions require a verified destination, adequate evidence, applicable contribution rules and a screened payload bound to recorded authorization. Changing the payload requires new validation. | ✓ VERIFIED | The prepared action binds destination, marked title and body, labels, policy revision and validity, template and attribution rules, grant id, issuer, scope, expiry and generation, investigation and proof records, observation ids and text digests, caller audit text, search generation and the exact transport bytes (`publication.py:2397-2426`). A post needs a pinned pattern digest equal to the supplied profile's (`publication.py:2380-2383`; pin written by `record-policy --config`, `cli.py:435-437`, `authority.py:343-356`) and a clean scan of every subject with built-in and profile rules (`publication.py:2393-2396`, `2504-2509`; `src/incedental/pii.py:140-191`). Without `--config` nothing is prepared or sent (`publication.py:1339-1348`, `1382-1383`; `cli.py:486-488`). Any drift retires the unsent action to `publication_invalidations` (`publication.py:2510-2519`, `1953-1978`; `intake_db.py:816-832`). The dispatch claim revalidates grant, policy, proof and sources in its own transaction (`publication.py:2169-2282`, `2543-2568`). Proof must come from a policy-approved verifier and be fresh at record, selection and dispatch (`publication.py:748-771`, `1008-1010`, `2264`; `authority.py:1055-1099`). Tests passed: `tests/test_publication.py:709`, `846`, `991`, `1130`; `tests/test_publication_recovery.py:119`, `157`, `179`, `265`, `433`, `568`, `610`, `792`, `1873`, `2013`, `2034`, `2053`; `tests/test_publication_properties.py:498`, `548`, `589`, `669`, `788`. |
| 5 | After an interruption between GitHub creation and local acknowledgement, a retry reconciles the existing issue before considering any further write. | ✓ VERIFIED | Behaviour-dependent; verified by passing behavioural tests. A `dispatching` or `pending_reconciliation` action can only reconcile by marker and never reaches the send (`publication.py:2321-2346`; `github.py:452-468`). A lost reply leaves the action pending (`publication.py:2594-2618`; `github.py:471-482`). Without a current grant, sealed state is reported from SQLite with no GitHub contact and no remediation permission (`publication.py:1321-1330`, `1902-1950`). A confirmed action never adopts another issue (`publication.py:2046-2053`). Tests passed: `tests/test_publication.py:788`, `810`, `1004`, `1014`, `1034`, `1048`; `tests/test_publication_recovery.py:382`, `407`, `883`, `1548`, `1784`, `2325`; `tests/test_publication_properties.py:454`, `618`; `tests/test_intake_acceptance.py:1516`. |
| 6 | The installed agent/operator handoff uses production CLI/package entry points, keeps `log` offline, and does not move Phase 10–12 work into this phase. | ✓ VERIFIED (coincidental-reliance) | The CLI exposes `record-policy`, `ensure-issue`, `link-issue` and `route-authority` and no grant or dismissal command (`cli.py:63-75`, `463-527`, `880-890`; `tests/test_publication_recovery.py:2189`). The runbook and skill name the real entry points, the `--config` rule, `link-issue`, operator-only dismissal and the later-phase boundary (`README.md:204-388`; `skills/incident-triage/SKILL.md:23-47`); every README Python call binds to the current signatures. Installed-wheel tests passed: grant lifecycle (`tests/test_intake_acceptance.py:1364`), publication (`1403`), evidence controls (`1429`), invalid grant (`1460`), deferred route (`1483`), offline `log` (`1502`), interruption (`1516`). The publication, evidence and interruption cases build their state with test helpers and an in-place screening pin rather than the documented commands; see `coincidental_reliance_items`. |

**Score:** 6/6 truths verified (0 present, behavior-unverified)

### Plan Must-Have Truths

The 26 frontmatter truths of Plans 09-01 to 09-06 all hold. Those whose evidence changed since the previous record:

| Plan | Truth (short) | Status | Note |
|---|---|---|---|
| 09-01 | Operator issues, inspects and revokes a scoped grant through the package; the CLI only consumes it | ✓ VERIFIED | `register_task_grant` now requires `policy_revision` and refuses a revision the issue no longer points at (`authority.py:521-654`). `inspect_task_grant` reports an unbound grant as active (advisory). |
| 09-02 | Standing policy authorizes only its exact action class, destination, rule evidence and revision | ✓ VERIFIED | Revisions are immutable (`authority.py:299-311`, `341-351`); a grant counts only under its own revision (`authority.py:1005`); a revision change revokes the issue's grants (`authority.py:357-358`, `413-439`). |
| 09-04 | Confirmed open issue is reused; closed state alone never means rejection | ✓ VERIFIED | The match is reported and reused only after an explicit `link-issue`, by operator decision (`publication.py:273-276`, `1393-1400`, `1410-1480`). |
| 09-04 | One investigation per canonical issue and material generation; a private-only recurrence reuses the finding | ✓ VERIFIED | `tests/test_publication.py:426`. An identical public recurrence needs a new verification (advisory). |
| 09-05 | Prepared is provably unsent and resumable after revalidation; only the claim winner sends | ✓ VERIFIED | A stale prepared action is retired with its record instead of being held (`publication.py:1981-2025`); `tests/test_publication_recovery.py:265`, `310`, `1548`. |
| 09-06 | Documented operator workflow and installed publication safeguards | ✓ VERIFIED (coincidental-reliance) | See truth 6. |

The other 20 plan truths are covered by the evidence for truths 1–5 and are unchanged in substance.

### Advisory (New Scope, Unevidenced)

Known limitations. None is a pass and none blocks the phase; each is recorded in `advisory:` above.

| # | Finding | Category | Why Advisory |
|---|---|---|---|
| 1 | Contradictory attribution exemption accepted; policy text not screened by `record-policy` | other | Tracked in #66; contradicts plan task text, not a must-have; outbound posts are still screened |
| 2 | Screening pin not in the action binding; `--config` checked after remote reads | security | Tracked in #66; no path to a post under another pattern set found |
| 3 | Attribution section ends only at ATX headings; expected and actual normalized differently | other | Tracked in #66; not reproduced |
| 4 | Crash between dispatch claim and send strands the create; no undo for a link or dismissal | architectural | Tracked in #66; at-most-once holds |
| 5 | `inspect_task_grant` reports an unbound grant as active | other | Tracked in a comment on #66; read-out only, authority resolution refuses the grant |
| 6 | Identical public recurrence needs a new verification | other | Tracked in #66; needs an operator decision |
| 7 | Disputed: a store with both a link and a dismissal would authorize reuse | security | Not fixed; unreachable through the current API |
| 8 | `b630f6d` has no external review | other | Stated by the review summary |
| 9 | Nothing ran against live GitHub | other | Declared out of scope by `09-VALIDATION.md` |
| 10 | One component word can hold a post behind unrelated open issues | other | Fail-closed design cost, observed by the verifier |

Other #66 items not examined here: a repository transfer after the last listing (speculation), a process killed during reproduction leaving its claim held, a template mapping that omits the affected version, and the two test gaps it names (binding tests do not show that dispatch enforces every field; the schema 4 migration test does not assert the late tables).

### Required Artifacts

`verify.artifacts` passed all 18 declared artifact checks across Plans 09-01 to 09-06 at this commit.

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `src/incedental/authority.py` | Policy, independent permissions, scoped grant lifecycle, routing, verification validation | ✓ VERIFIED | 1,099 lines. Adds the screening pin, grant-to-revision binding, revocation on policy change and `dismiss_duplicate_match`; imported by the CLI and publication. |
| `src/incedental/publication.py` | Duplicate and policy fold, investigation ownership, exact report binding, dispatch and recovery | ✓ VERIFIED | 2,626 lines. Adds `link_issue`, dismissal-aware discovery, proof policy checks, pinned screening and invalidation history. |
| `src/incedental/github.py` | Typed issue/PR inventory plus create/reconcile adapter | ✓ VERIFIED | `create_issue` takes a `hold` that stops the receipt read when authority is lost (`github.py:471-482`). |
| `src/incedental/intake_db.py` | Additive schema-v4 authority, evidence, action and effect state | ✓ VERIFIED | Adds `publication_invalidations`, `repository_policy_screening`, `duplicate_dismissals`, `task_grant_policies` (`intake_db.py:816-860`); an existing v4 store gains them in place (`863-870`, `923-930`). |
| `src/incedental/cli.py` | Installed local routing and issue entry points | ✓ VERIFIED | `link-issue` added; `--config` feeds screening for `ensure-issue` and the pin for `record-policy`. |
| `README.md` and `skills/incident-triage/SKILL.md` | Operator runbook and ordinary-agent handoff | ✓ VERIFIED | Describe the current commands, reasons and operator-only steps. |
| Phase test artifacts | Example, fault, property and installed-wheel controls | ✓ VERIFIED | `tests/test_publication_recovery.py` is new (89 test functions). No requirement-linked test is skipped or disabled. |

### Key Link Verification

`verify.key-links` verified all 19 declared links across the six plans at this commit.

| From | To | Via | Status | Details |
|---|---|---|---|---|
| CLI | authority/publication | `record_repository_policy`, `resolve_authority`, `ensure_issue`, `link_issue` | ✓ WIRED | `cli.py:407-438`, `475-491`, `535-543`. |
| publication | authority/decisions/SQLite | scoped authority, current policy fold, claim and effect transactions | ✓ WIRED | Authority is re-read before investigation, intent, dispatch and the returned permission. |
| publication | GitHub/template/PII | typed inventory, pinned rendering, subject screening, create and reconcile | ✓ WIRED | Exact prepared bytes reach the single permitted send (`publication.py:2594-2600`). |
| operator/agent docs | installed package/CLI | registrar, trusted verifier, `ensure-issue`, `link-issue` | ✓ WIRED | README calls bind to current signatures. |
| installed acceptance | built wheel and fake GitHub | offline wheel harness and exact executable guard | ✓ WIRED | Modules resolve outside the checkout (`tests/test_intake_acceptance.py:1426`). |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| `route-authority` output | route, reason, permissions | SQLite destination, policy constraints and grant rows | Yes | ✓ FLOWING |
| `ensure-issue` / `link-issue` output | issue identity, attribution, outcome, remediation authority | SQLite state plus validated GitHub issue and inventory data | Yes | ✓ FLOWING |
| publication report | title, body, labels | selected `publishable_texts` joined to completed verification records and the current policy or template | Yes | ✓ FLOWING |
| recovery result | effect, link, outcome | durable action marker plus reconciled GitHub issue identity | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

Run by the verifier at `8bc50da` with the project's pinned environment (`uv run --locked --with 'hypothesis==6.177.1'`). No live effect ran.

| Behavior | Command | Result | Status |
|---|---|---|---|
| Full regression | `pytest -q --no-header -p no:cacheprovider -rs` | 1,291 passed, 4 skipped, 51 subtests in 367 s. The skips are the environment-gated dependency-audit (2) and Gitleaks (2) controls. | ✓ PASS |
| Phase test files, from the same run | junit per-file totals | `test_authority` 16, `test_publication` 40, `test_publication_cli` 13, `test_publication_properties` 17, `test_publication_recovery` 144, `test_intake_acceptance` 14; 0 skipped, 0 failed | ✓ PASS |
| Documented chain creates one issue | Verifier probe through `cli.main` and the operator API: `log`, `record-policy --config`, `register_task_grant`, `ensure-issue`, `investigate_novel_issue`, `ensure-issue --config` | `task_grant_required`, then `verification_required`, then `screening_profile_required` without a profile, then `created` with `remediation_authorized: true`; one POST carrying the attribution and marker and no private text; a repeat returned the same number with no second POST | ✓ PASS |
| Documented chain links an existing issue | Same probe with an attributed open issue naming the error code | `confirmed_open_issue` 55, then `link-issue` returned `reused` with `remediation_authorized: true`; no POST; dismissing the linked issue was refused | ✓ PASS |
| Guards are causal | Seven single-line mutations on a scratch copy of `src/`, each run against its named tests (unmutated copy: 5 passed) | M1 dismissal refusal during an unreconciled create, M2 grant-to-revision check, M3 pinned-digest comparison, M4 refusal without a profile, M5 dismissal check in the link write, M6 dismissal lookup under the resolved id, M7 revocation on policy change: every mutant failed its tests | ✓ PASS |
| Lint and format | `ruff check src tests`; `ruff format --check src tests` | All checks passed; 64 files already formatted | ✓ PASS |
| Production typing | `mypy --strict src/incedental` | Success, 21 source files | ✓ PASS |
| README operator snippets | Bound each documented call to the installed signature | 7 of 7 calls bind | ✓ PASS |
| Property suite under the CI command | `.github/workflows/property-tests.yml` | Not rerun under the CI profile or interpreter pin; the 17 property functions passed in the full run above | ? NOT RERUN |
| Gitleaks and dependency audit | Environment-gated | Not run | ? NOT RERUN |

The probe and the mutated copy lived in a scratch directory and were removed; the worktree was clean after every run.

### Probe Execution

No conventional or phase-declared probe script applies. This phase's runnable checks are pytest, installed-wheel acceptance, property tests, Ruff and mypy.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|---|---|---|---|---|
| OWN-01 | 09-01, 09-04, 09-05, 09-06 | Retrieve or create the issue immediately, satisfy attribution and issue-before-fix rules, record the link. | ✓ SATISFIED | Truth 1. Retrieval of an unlinked match is the explicit `link-issue` step. |
| OWN-02 | 09-02, 09-06 | Personal observation without an immediate fix is captured locally for overnight. | ✓ SATISFIED | Truth 2; `authority.py:979-986`. |
| OWN-03 | 09-02, 09-06 | Third-party observation receives no daytime publication. | ✓ SATISFIED | Truth 2; `authority.py:957-964`. |
| OWN-04 | 09-01, 09-02, 09-06 | Unknown or ambiguous target stays local; ownership is never inferred. | ✓ SATISFIED | Truth 2; `authority.py:849-856` validates the reporting project, fork and caller text and never uses them. |
| DUP-04 | 09-03, 09-04, 09-05, 09-06 | Group once, apply rejection history, search all issue and PR states, recheck before creation. | ✓ SATISFIED | Truth 3. |
| BAT-04 | 09-02, 09-04, 09-05, 09-06 | Verify destination, evidence, rules and exact payload; bind authorization; revalidate changes; reconcile uncertain effects. | ✓ SATISFIED | Truths 4 and 5. |

No Phase 09 requirement is orphaned: `REQUIREMENTS.md` maps exactly these six to Phase 09 and marks them complete.

### Decision Coverage

All 14 trackable CONTEXT.md decisions are honored by shipped artifacts. The decision-coverage gate reported `14/14` and no missing decision at this commit.

### Prohibition Verification

The three prohibitions carry `verification: backstop`, so each needs a passing wired property test or directly observed behaviour; presence alone does not count.

| Prohibition | Enforcement evidence | Status |
|---|---|---|
| Caller actor/reference text must not become current-task authorization. | Property `tests/test_publication_properties.py:104` and `tests/test_publication_cli.py:186` passed; the probe's self-asserted caller got `task_grant_required` with zero `gh` calls. | ✓ VERIFIED |
| Logging, repository discovery, or a fork relationship must not become consent to file, comment or remediate. | Property `tests/test_publication_properties.py:139`, `tests/test_authority.py:125`, `tests/test_publication_cli.py:419` and `tests/test_intake_acceptance.py:1502` passed. | ✓ VERIFIED |
| Filing authorization must not widen into comment, remediation, destination or payload authority. | `tests/test_authority.py:164` (permission matrix), property `tests/test_publication_properties.py:669` and `tests/test_publication.py:709`, `1130` passed. The publication path has no comment action (`intake_db.py:777`). | ✓ VERIFIED |

### Test Quality Audit

| Test File | Linked Requirements | Active Tests | Disabled | Circular | Assertion Level | Verdict |
|---|---|---:|---:|---|---|---|
| `tests/test_authority.py` | OWN-02/03/04, BAT-04 | 12 | 0 | No | Behavioral/causal | ✓ STRONG |
| `tests/test_publication.py` | OWN-01, DUP-04, BAT-04 | 30 | 0 | No | Behavioral, concurrency, fault transition | ✓ STRONG |
| `tests/test_publication_cli.py` | OWN-01/04 | 13 | 0 | No | Integration/value | ✓ STRONG |
| `tests/test_publication_properties.py` | authority, ordering, binding, screening, dismissal invariants | 17 property functions | 0 | No | Property | ✓ STRONG |
| `tests/test_publication_recovery.py` | OWN-01, DUP-04, BAT-04 | 89 | 0 | No | Behavioral, fault transition, mutation-checked sample | ✓ STRONG |
| `tests/test_intake_acceptance.py` | all six requirements | 14 | 0 | No | Installed-wheel; publication state built by helpers | ⚠ ADEQUATE |

Expected values are literals, not values produced by the system under test. The audit read a sample of each file, not every test.

### Anti-Patterns Found

No `TBD`, `FIXME`, `XXX`, `TODO`, `HACK` or placeholder marker and no stub implementation in the files changed since `c8100ba`. `git diff --check c8100ba..HEAD -- src tests README.md skills` is clean.

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| `src/incedental/publication.py` | 2294, 2459, 2587 | `fault` test hook in `publish_novel_issue` | ℹ️ Info | Reachable only from Python; `ensure_issue` and the CLI never pass it. Present at the previous verification too. |

### Resolved Human Checkpoint

DevFlow question `18fe0d2097a86106` is the recorded source of operator denniyahh's `retain` decision: remote recovery reads require a current scoped grant. The gate the orchestrator answered is reported as id `18ff0d20b59c1e83`. The mapping between the two ids was not verified: the gate id appears in no planning file, and `STATE.md`, `09-UAT.md` and `09-REVIEW-FIX.md` cite only the question id. The behaviour the decision describes is verified under truth 5. `09-UAT.md` records the checkpoint as passed.

### External Review

Read from `.planning/reviews/phase-09-external/SUMMARY.md` (the raw outputs in `raw/` were not read). Ten rounds; defects tracked in #50–#65, open gaps in #66. All of #50–#66 exist and are open on GitHub; the fixes are on this unmerged branch. Operator decisions recorded there: `retain` for recovery reads, `--config` required for a new post, explicit `link-issue`, and the policy binding with operator-only dismissal.

Residual risks and "not reviewed externally" items from that summary are listed under Advisory as known limitations.

### Human Verification Required

None. No truth is uncertain or behaviour-unverified, and `09-VALIDATION.md` declares no live manual step.

### Gaps Summary

No must-have, requirement or key link fails at `8bc50da`. The behaviour added since the previous record is present, wired and exercised by tests that fail when their guard is removed.

What this report does not establish: behaviour against live GitHub; the documented chain run end to end from the built wheel; the DevFlow question-to-gate mapping; and an external review of `b630f6d`. The open items in #66 remain open, two of which that issue describes as contradicting approved plan text.

---

_Verified: 2026-12-25T13:48:59Z_
_Verifier: Claude (gsd-verifier)_
