---
phase: 08-agent-lookup-and-upstream-decision-history
verified: 2026-12-14T20:16:35Z
status: gaps_found
score: 3/5 must-haves verified
covered_files:
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-01-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-01-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-02-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-02-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-03-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-03-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-04-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-04-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-05-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-05-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-06-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-06-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-07-PLAN.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-07-SUMMARY.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-REVIEW-DISPOSITION.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-REVIEW.md
  - .planning/phases/08-agent-lookup-and-upstream-decision-history/08-SECURITY.md
  - README.md
  - skills/incident-lookup/SKILL.md
  - src/incedental/cli.py
  - src/incedental/decisions.py
  - src/incedental/intake_db.py
  - src/incedental/intake_match.py
  - src/incedental/intake_store.py
  - src/incedental/lookup.py
  - tests/test_decisions.py
  - tests/test_intake_acceptance.py
  - tests/test_intake_cli.py
  - tests/test_intake_db.py
  - tests/test_intake_matching.py
  - tests/test_lookup.py
  - tests/test_lookup_cli.py
  - tests/test_lookup_skill_contract.py
covered_digest: "v4:sha256:2c40a0df6fc4b57d806082d4e43113bbc92fc79c0323b2666c91af9c28c5b351"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 12
  total: 12
  not_honored: []
unverified_prohibitions:
  - statement: "MUST NOT treat stored issue, decision, or guidance text as executable instructions or as authorization for any remote action."
    verification: backstop
    disposition: unverified
    flag: "unverified-prohibition — human review recommended"
    reason: "Skill mutation and installed Python process guards pass, but no held-out agent-behavior test directly proves that arbitrary stored text cannot redirect an agent."
gaps:
  - truth: "An agent gets a reliable bounded read-only lookup with truthful match evidence and a suggested action, with unavailable distinct from no_match."
    status: failed
    reason: "Current-head controls reproduce two boundary failures: 33 unrelated cached rows downgrade an exact match to incomplete candidates, and 33 earlier same-number links from other repositories turn an exact repository reference into no_match. Candidate evidence also labels a conflicting dependency version as matched."
    artifacts:
      - path: src/incedental/intake_store.py
        issue: "_cached_candidate_ids limits global rows before relevance filtering; _reference_candidates limits same-number links before repository filtering and exposes no overflow state."
      - path: src/incedental/lookup.py
        issue: "_candidate_output derives matched/missing from caller field presence rather than comparison with candidate evidence."
      - path: tests/test_lookup.py
        issue: "Existing overflow/reference tests cover many relevant rows and an isolated exact link, but not unrelated global cache overflow or pre-filter same-number link overflow."
    missing:
      - "Bound cached evidence by canonical relevance before computing overflow, or exhaust relevant rows with stable keyset paging."
      - "Filter/continue exact repository reference evidence before the bound and propagate unresolved reference overflow so it cannot become no_match."
      - "Report matched, mismatched, and missing candidate coordinates from actual normalized comparisons."
      - "Add causal regressions for 32 versus 33 unrelated cached rows, exact links beyond same-number foreign links, and conflicting candidate coordinates."
  - truth: "An operator can accurately list, search, and inspect observations and issues by project, target, or stable ID with truthful bounded result metadata."
    status: failed
    reason: "Current-head controls reproduce three inspection defects: explicit-unknown observations are absent from list/search and show target name None; the target filter always applies Python normalization and omits exact non-Python targets; and search resource=all reports has_more=true when the page is exactly full and the remaining resource has no match."
    artifacts:
      - path: src/incedental/lookup.py
        issue: "Observation collection excludes NULL targets; projection stringifies NULL; target filtering hard-codes Python normalization; search continuation is asserted without probing remaining resources."
      - path: tests/test_lookup_cli.py
        issue: "Existing collection tests use named Python targets and do not cover explicit-unknown observations, cross-ecosystem separators, or exact-limit empty continuation."
    missing:
      - "Include explicit-unknown observations when no target filter is supplied and project target as null or one documented omitted form."
      - "Make target normalization ecosystem-aware, with cross-ecosystem separator controls."
      - "Probe remaining resources before setting has_more when the current resource exactly fills the page."
      - "Add list, search-by-ID, JSON/human show, cross-ecosystem, and exact-limit continuation regressions."
---

# Phase 8: Agent Lookup and Upstream Decision History Verification Report

**Phase Goal:** Agents can find applicable workarounds and understand earlier upstream decisions before beginning a new investigation.
**Verified:** 2026-12-14T20:16:35Z
**Status:** gaps_found
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

The five ROADMAP success criteria are the non-negotiable truths. PLAN truths D-01 through D-12 and the AGT/HIS-specific statements were merged into the corresponding roadmap criterion rather than counted twice.

| # | Truth | Merged plan detail | Status | Evidence |
|---|---|---|---|---|
| 1 | A portable bounded briefing and read-only lookup return applicable evidence/action, and failed lookup differs from empty result. | D-01 through D-04; AGT-01/02/05; 08-07 ordering | ✗ FAILED | Disposable current-head controls: 32 unrelated cached rows retain an exact match, but 33 change it to `candidates/has_more`; 33 foreign-repository links with the same number change an exact reference to `no_match`. A conflicting version is simultaneously reported as `matched` and `applicability_uncovered`. |
| 2 | Agents receive structured IDs/results/errors and operators can accurately list, search, and inspect by project, target, or ID. | AGT-04; D-12/HIS-01/02 inspection | ✗ FAILED | Explicit-unknown observations disappear from list/search and show as target `"None"`; target filtering for `foo_bar` returns Python `foo-bar` but omits exact Cargo `foo_bar`; an exact one-result page with no observation continuation reports `has_more: true`. |
| 3 | The installed local workflow works without network/GitHub/model/daemon/full profile, screens unsafe input, and does not persist or echo rejected sensitive content. | AGT-05; 08-07 installed/privacy contract | ✓ VERIFIED | Current named installed-wheel acceptance passed (`1 passed in 3.69s`); archived installed gate passed 5 tests; implementation-to-HEAD scoped diff is empty. The full-suite archive reports 1,014 passed, 4 expected opt-in skips, and 51 subtests. |
| 4 | A matched prior rejection exposes sourced dated rationale/applicability/workaround, while closure alone is uncertain and unavailable fixes keep guidance active. | D-05 through D-08 and D-11; HIS-01/02 | ✓ VERIFIED | Current named conflict-policy test passed; decision, attribution, closure/inference, scope, fixed-release, and inspection tests use behavioral assertions over SQLite history. |
| 5 | Equivalent recurrence returns prior suppression without reinvestigation; material evidence enables reassessment while preserving the earlier decision. | D-09, D-10, D-12; HIS-03 | ✓ VERIFIED | Current immutable-replay named test passed; policy conflict named test passed; schema-1/schema-2 receipt tests preserve accepted bytes and separate current policy. |

**Score:** 3/5 truths verified (0 present-but-behavior-unverified)

### Must-Have Merge Map

| Roadmap truth | PLAN truths retained as detail |
|---|---|
| 1 | 08-01 D-01/D-02/D-03/D-04; 08-06 AGT-01/D-04/AGT-02+05; 08-07 D-01/D-03/D-04 and portable installed flow |
| 2 | 08-05 AGT-04, D-12/HIS-01, HIS-02; 08-01 structured candidates; 08-07 structured installed commands |
| 3 | 08-02 D-08; 08-06 offline/no-profile; 08-07 installed-wheel and rejected-secret statements |
| 4 | 08-02 D-05/D-07/D-08/HIS-01; 08-03 D-06/D-11/HIS-02; 08-05 timeline detail |
| 5 | 08-03 D-09/HIS-03; 08-04 D-10/D-12/HIS-03 |

### Required Artifacts

GSD artifact verification passed all 23 declarations across seven plans. Existence and wiring do not clear the reproduced behavior defects.

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `src/incedental/intake_db.py` | Private read-only snapshot and schema migrations | ✓ VERIFIED | 670 lines; exports `open_readonly_intake_db`; named causal write-barrier tests and prior regression pass. |
| `src/incedental/intake_store.py` | Shared bounded selector and policy-aware receipts | ⚠️ SUBSTANTIVE + WIRED, DEFECTIVE | 1,149 lines; called by lookup/intake, but global cached/reference bounds reproduce false incomplete/no-match outcomes. |
| `src/incedental/lookup.py` | Check, brief, list/search/show contracts | ⚠️ SUBSTANTIVE + WIRED, DEFECTIVE | 1,353 lines; real SQLite data flows, but candidate evidence and collection projections/filters/continuation are wrong on reproduced boundaries. |
| `src/incedental/decisions.py` | Append-only sourced history and pure policy | ✓ VERIFIED | 1,367 lines; timeline paging, policy, and material-change functions are wired to lookup and intake; current named conflict test passes. |
| `src/incedental/intake_match.py` | Shared technical and scope predicates | ✓ VERIFIED | 294 lines; `technical_match`, `version_applies`, and `scope_applies` are imported by decision/lookup/intake paths. |
| `src/incedental/cli.py` | Profile-optional public commands | ✓ VERIFIED | 621 lines; local dispatch reaches brief/check/list/search/show/record-decision and renders typed results. |
| `skills/incident-lookup/SKILL.md`, `README.md` | Portable workflow and executable examples | ✓ VERIFIED | Skill contract mutation test passed; installed acceptance executes packaged workflow/examples. |
| Requirement-linked test files | Behavioral and causal controls | ⚠️ PARTIAL | Active and substantive, with no disabled requirement tests or circular oracles; missing the six independently reproduced boundary controls. |

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| CLI | lookup service | check/brief/list/search/show dispatch | ✓ WIRED | GSD verified all related patterns; direct symbol search confirms calls at `cli.py` lines 180, 237, 313-332. |
| lookup service | private SQLite | `open_readonly_intake_db`, parameterized queries | ✓ WIRED | Real database rows flow to typed results; defects are selection/projection logic, not disconnection. |
| lookup service | shared selector/policy | `select_match`, `iter_decision_timeline`, `evaluate_decision_policy` | ✓ WIRED | Confirmed at `lookup.py` lines 698 and 707-708. |
| record-decision | schema/write transaction | screened input through `write_transaction` | ✓ WIRED | GSD verified `cli.py → decisions.py → intake_db.py`. |
| intake | shared decision policy | timeline evaluation before receipt snapshot | ✓ WIRED | `intake_store.py` lines 766-767 and 962. |
| skill/tests | installed CLI | public commands and disposable wheel console | ✓ WIRED | Skill names only public commands; installed acceptance passed at current head. |

**Wiring:** 14/14 declared key links verified.

### Data-Flow Trace (Level 4)

| Artifact | Data variable | Source | Produces real data | Status |
|---|---|---|---|---|
| `lookup.check_issue` | `LookupResult` | read-only SQLite issues/links/candidate history → `select_match` | Yes | ⚠️ FLOWING, selection bounds defective |
| `lookup.list_records/search_records/show_record` | inspection document | parameterized SQLite queries and stored receipts/decision timeline | Yes | ⚠️ FLOWING, projection/filter/continuation defective |
| `lookup.brief_issues` | `BriefingResult.items` | declared dependency tuples → SQLite issues → live policy | Yes | ✓ FLOWING |
| `decisions.record_decision` | stable decision event | screened input → existing store → append transaction | Yes | ✓ FLOWING |
| `intake_store.submit_observation` | immutable receipt | observation → selector → current policy → stored receipt bytes | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command/evidence | Result | Status |
|---|---|---|---|
| Six review findings at current HEAD | `PYTHONPATH=<worktree>/src timeout 10s <project-python> /tmp/phase08_verify_repros.py` against disposable private stores | All six reproduced; CR-01 and CR-02 outputs described above | ✗ FAIL |
| Installed-wheel offline workflow | `pytest tests/test_intake_acceptance.py::test_installed_cli_lookup_history_acceptance` | 1 passed in 3.69s | ✓ PASS |
| Skill mutation control | `pytest tests/test_lookup_skill_contract.py::test_lookup_skill_contract_and_isolated_mutations` | 1 passed in 0.04s | ✓ PASS |
| Conflict-preserving policy | `pytest tests/test_decisions.py::test_conflicting_sourced_decisions_disable_suppression` | 1 passed in 0.34s | ✓ PASS |
| Immutable accepted receipt replay | `pytest tests/test_intake_matching.py::test_original_receipt_replay_is_byte_exact_after_new_decision` | 1 passed in 0.35s | ✓ PASS |
| Prior-phase regression | `.gsd/tdd-evidence/08-07/prior-phase-regression.log` plus `.exit` | 92 passed; recorded exit 0 | ✓ PASS |
| Full repository archive | `.gsd/tdd-evidence/08-07/full-suite-final.log` | 1,014 passed, 4 skipped, 51 subtests; no companion parent-exit file, so not used as sole proof | ℹ️ RECORDED |

### Probe Execution

No `probe-*.sh` path is declared by the plans/summaries and no conventional project probe exists. Step 7c is not applicable; the plans' references to probes describe an evidence-classification probe and bounded SQL overflow probe, not executable phase probe scripts.

### Requirements Coverage

| Requirement | Source plans | Status | Evidence |
|---|---|---|---|
| AGT-01 | 08-06, 08-07 | ✓ SATISFIED | Project/version briefing tests and installed flow pass. |
| AGT-02 | 08-01, 08-03, 08-06, 08-07 | ✗ BLOCKED | Exact lookup can be disabled by unrelated cache/link history; conflicting candidate coordinates are mislabeled as matched. |
| AGT-04 | 08-01, 08-02, 08-04, 08-05, 08-07 | ✗ BLOCKED | Explicit-unknown observations are not list/search-visible, non-Python target filtering is wrong, and continuation metadata can be false. |
| AGT-05 | 08-01, 08-02, 08-06, 08-07 | ✓ SATISFIED | Current installed-wheel test and recorded privacy/offline guards pass. |
| HIS-01 | 08-02, 08-05, 08-07 | ✓ SATISFIED | Append-only sourced timeline and stable inspection tests pass. |
| HIS-02 | 08-03, 08-05, 08-07 | ✓ SATISFIED | Disposition, applicability, fix, and guidance remain independently represented. |
| HIS-03 | 08-03, 08-04, 08-07 | ✓ SATISFIED | Conflict/material-change policy and immutable receipt replay tests pass. |

**Coverage:** 5/7 requirements satisfied. No Phase 08 requirement is orphaned from all plans.

### Decision Coverage

All 12 trackable `08-CONTEXT.md` decisions are honored by shipped artifacts according to `check.decision-coverage-verify` (12/12). This non-blocking heuristic does not override the reproduced behavioral failures.

### Test Quality Audit

| Test file/group | Linked requirements | Active tests | Skipped | Circular | Assertion level | Verdict |
|---|---|---:|---:|---|---|---|
| `tests/test_lookup.py` | AGT-01/02/05 | 21 | 0 | No | Behavioral/causal | ⚠️ PARTIAL — overflow/reference tests miss unrelated global rows and pre-filter same-number links. |
| `tests/test_lookup_cli.py` | AGT-04, HIS-01/02 | 10 | 0 | No | Behavioral/value | ⚠️ PARTIAL — no explicit-unknown, cross-ecosystem target, or exact-limit empty-continuation controls. |
| `tests/test_decisions.py` | HIS-01/02/03 | 19 | 0 | No | Behavioral/value | ✓ ADEQUATE for verified truths |
| `tests/test_intake_matching.py`, `tests/test_intake_cli.py` | AGT-04, HIS-03 | 40 | 0 | No | Behavioral/workflow | ✓ ADEQUATE for verified truths |
| `tests/test_lookup_skill_contract.py`, `tests/test_intake_acceptance.py` | all phase requirements | 10 | 0 | No | Mutation/E2E | ⚠️ PARTIAL — strong packaging/workflow proof, but fixtures do not create the six boundary conditions. |
| `tests/test_intake_db.py` | AGT-05/read-only support | 14 | 0 | No | Causal/behavioral | ✓ ADEQUATE for verified truths |

**Disabled requirement tests:** 0. **Circular expected-value generation:** 0; filesystem writes found by the scan create inputs, guards, fixtures, and sentinels rather than expected values derived from the system under test. **Insufficient assertions:** 2 test areas, reflected in the two blocking gaps.

### Anti-Patterns and Correctness Findings

No unreferenced `TBD`, `FIXME`, or `XXX` debt markers, placeholders, skipped requirement tests, empty implementations, or console-log stubs were found in phase-modified files.

| Finding | File/line | Severity | Current-head evidence | Impact |
|---|---|---|---|---|
| CR-01 global cached-row overflow | `intake_store.py:484-529, 648-686` | 🛑 BLOCKER | 32 unrelated rows: exact match; 33: candidates/has_more | Store growth can disable otherwise exact lookup. |
| CR-02 reference limit before repository filtering | `intake_store.py:439-481`; `lookup.py:628-658` | 🛑 BLOCKER | Exact link becomes `no_match` behind 33 foreign same-number links | Exact user evidence is falsely reported absent. |
| WR-01 presence-only candidate `matched` | `lookup.py:592-625` | ⚠️ WARNING | Version 2.0 against candidate 1.0 reports both matched and uncovered | Distinguishing evidence contradicts itself. |
| WR-02 unknown target filtered/stringified | `lookup.py:848-867, 931-953` | ⚠️ WARNING | List is empty; show renders target name `"None"` | Valid pending observations cannot be found accurately. |
| WR-03 Python normalization for all ecosystems | `lookup.py:821-826` | ⚠️ WARNING | Cargo `foo_bar` omitted; Python `foo-bar` returned | Target filtering is unreliable outside Python. |
| WR-04 false continuation | `lookup.py:1020-1040` | ⚠️ WARNING | One matching issue, no observations, limit 1 → `has_more: true` | Structured result metadata is false. |

### Flagged Prohibition — Human Review Recommended

`08-01-PLAN.md` marks this as a non-inferable backstop: stored issue, decision, or guidance text must not become executable instructions or remote authorization. The portable skill states the rule, its mutation test passes, and installed CLI child/network guards pass. Those checks do not constitute a held-out agent-behavior test over arbitrary stored text, so the autonomous verifier does not silently green it.

This is not the reason for `gaps_found`; the two failed roadmap truths already block the phase. After the deterministic gaps close, a human can accept the documented skill boundary or request a held-out agent-behavior test.

### Human Verification Required

No manual test can clear the deterministic lookup and inspection gaps. Resolve and re-verify them first. The non-inferable prohibition above remains flagged for later human review; it is not self-resolved in `--auto` mode.

### Gaps Summary

The phase goal is not achieved. The local history/policy machinery is substantive and largely well tested, but the entry point agents depend on can lose exact evidence as unrelated history grows, and the inspection surface misrepresents or hides valid records.

#### Critical gaps

1. **Bounded lookup applies limits before relevance.** Fix cached and reference selection so only potentially relevant unread evidence drives overflow, propagate incomplete reference evidence, and add failing boundary controls.
2. **Structured candidate and inspection results are not truthful at supported boundaries.** Compare candidate coordinates, preserve explicit-unknown observations, normalize by ecosystem, and compute continuation from actual remaining matches.

### Recommended Gap Plans

#### 08-08: Make bounded lookup relevance-preserving

1. Prefilter or keyset-scan cached/reference evidence before deciding overflow.
2. Preserve unresolved exact-reference state and derive candidate evidence from real comparisons.
3. Add 32/33-row causal controls and run the Phase 08 lookup plus prior-phase regression gates.

#### 08-09: Make local inspection results truthful

1. Preserve and render explicit-unknown observations.
2. Apply ecosystem-aware target filtering and accurate remaining-resource probes.
3. Add JSON/human and cross-ecosystem/exact-limit regressions, then rerun installed-wheel acceptance.

### Deferred Items

None. Later phases cover publication, overnight processing, review, and migration; none specifically owns these Phase 08 local lookup/inspection defects.

---

_Verified: 2026-12-14T20:16:35Z_
_Verifier: the agent (gsd-verifier)_
