---
phase: "09"
slug: ownership-routing-and-github-publication
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-23"
---

# Phase 09 — Validation Strategy

## Test Infrastructure

| Property | Value |
|---|---|
| Framework | Locked pytest and CI-pinned Hypothesis |
| Config file | `pyproject.toml` and `.github/workflows/property-tests.yml` |
| Quick run command | `timeout 90s .venv/bin/python -m pytest -q tests/test_authority.py tests/test_publication.py tests/test_publication_cli.py` |
| Full suite command | `timeout 300s .venv/bin/python -m pytest -q` |
| Feedback budget | 90 seconds targeted, 300 seconds full suite. See the current audit results below. |

## Sampling Rate

- Run the plan's named targeted checks after every task, including the failing control for each guard.
- Run the full suite after each wave. Run the property job for touched invariants.
- Before verification, run the full suite, static checks, and installed-wheel acceptance tests.

## Per-Task Verification Map

| Plan / Task | Requirements and decisions | Test target created in task | Automated gate | Wave | Status |
|---|---|---|---|---|---|
| 09-01 Task 1 | OWN-01, OWN-04, D-01–D-06 | `tests/test_publication_cli.py` covers schema rollback, target attribution, scoped issuance, read-only inspection, revocation and immutable replay. Run incumbent database tests too. | `timeout 120s .venv/bin/python -m pytest -q tests/test_publication_cli.py tests/test_intake_db.py tests/test_intake_cli.py` | 1 | COVERED |
| 09-02 Task 1 | OWN-02, OWN-03, OWN-04, BAT-04; D-04–D-07 | `tests/test_authority.py`, `tests/test_publication_properties.py`; valid versus forged/self-asserted, missing, expired, mismatched, revoked/freshness grant controls and pure validation of scoped verification inputs | Example gate plus exact required property-job command from the plan | 2 | COVERED |
| 09-03 Task 1 | DUP-04; D-08, D-10, D-11 | `tests/test_publication.py`; extend existing `tests/test_execute_remote.py`/`tests/conftest.py` before production edits | `timeout 90s .venv/bin/python -m pytest -q tests/test_publication.py tests/test_execute_remote.py` | 2 | COVERED |
| 09-04 Task 1 | DUP-04, OWN-01, BAT-04, D-07–D-12 | `tests/test_publication.py` and `tests/test_publication_properties.py` cover preflight-before-start ordering, concurrent claims, stale ownership, per-coordinate verification, selected observation IDs, ordering, conflicts and private-only controls | Publication/decision/matching examples plus property job | 3 | COVERED |
| 09-05 Task 1 | OWN-01, DUP-04, BAT-04, D-03, D-05, D-07, D-11–D-14 | `tests/test_publication.py` and `tests/test_publication_properties.py` cover template, attribution, provenance binding, grant freshness, final duplicate check, crash boundaries and competing SQLite connections | Publication/remote/database examples plus property job | 4 | COVERED |
| 09-06 Task 1 | all six requirements, D-01–D-14 | `tests/test_intake_acceptance.py` executes installed README operator, verifier and agent workflows. `tests/test_publication_cli.py` checks skill instructions. | Full 09-06 gate below, then `graphify . --update` from the recorded execution worktree with root, resulting commit and ignored-output checks | 5 | COVERED |

### Installed acceptance gate

Run the complete 09-06 automated command. The module step is `timeout 300s .venv/bin/python -m pytest -q -vv tests/test_intake_acceptance.py --junitxml=.gsd/tdd-evidence/09-06/installed.xml`. Preserve every command's exit status. The following seven test names must appear in this run's JUnit results and pass, including all parameter cases. Missing, skipped, failed or errored cases and unreadable reports fail the gate. Prove a removed or skipped required case fails using disposable report copies.

- `test_installed_immediate_issue_publication_acceptance`
- `test_installed_invalid_task_grants_never_call_gh_or_allow_fix`
- `test_installed_deferred_routes_never_call_gh`
- `test_installed_log_stays_offline`
- `test_installed_interruption_retry_posts_once`
- `test_installed_operator_grant_lifecycle`
- `test_installed_public_evidence_controls`

## Wave 0 Requirements

- [x] Every production task introduces its named focused test in the same RED commit; no verify target depends on a later plan to create it.
- [x] `tests/test_publication_properties.py` is introduced in 09-02 and extended later; the existing required job collects `tests/test_*_properties.py` with pinned Hypothesis.
- [x] The `.venv/bin/python` path and the Phase 08 `timeout 90s`/`timeout 120s` command forms exist at planning head.

## Spec-Less Probe Predicates

- **OWN-01 — idempotency/concurrency**. Race two connections on a single database with distinct proposed operation IDs and on one prepared row. Require one committed dispatch winner, one fake create and one confirmed link. A crash before claim commit allows a revalidated resume. After commit, even before process launch, zero markers keep recovery pending and permit no retry POST.
- **DUP-04 — adjacency/empty/ordering:** adjacent candidates are retained; complete empty and incomplete empty differ; page partition/order and identical repeats cannot change the typed result.
- **DUP-04 — investigation ownership**. Count starts in 09-04 and the existing installed publication and public-evidence cases. Require zero on rejection, issue or PR match or incomplete inventory. Require one committed owner and one start across concurrent recurrences, unchanged on private-only recurrence. Reject stale completion and prevent automatic restart after interruption.
- **BAT-04 — adjacency/empty/ordering:** every adjacent material input is bound, filing permission and the actual verified registrar grant are separate, an empty/forged/expired/revoked/mismatched grant blocks, and grant validation plus action intent/recovery ordering cannot be rearranged into remote-before-verification or write-before-intent.
- **BAT-04 — evidence and privacy**. Vary one public row, proof source, affected coordinate, template revision, field or attribution value. Missing or conflicting required inputs block creation. Plant clean private canaries and check intent, argv, stdin, output and errors. Reordering rows and adding a private-only occurrence must never silently change the outbound report.
- **OWN-02/03/04 — unclassified assumptions:** remain visibly flagged until 09-02's direct routing and zero-remote controls pass; `overnight` is only a route, not Phase 10 execution.

## Prohibition Recall

- Kept as descriptor-less flagged prohibitions in plan frontmatter: caller actor/reference text never supplies task authority; no conversion of observation/fork discovery into consent; no widening filing authorization into comment/remediation/destination/payload authority.
- Private-data disclosure, command injection, and access-control canon route to the Phase 09 ASVS L1 threat registers and `$gsd-secure-phase`; they are not duplicated as bespoke prohibitions.
- Routine correctness candidates (empty sets, ordering, idempotency, mutation, retry) are owned by the edge predicates and automated tests above.

## Manual-Only Verifications

No live manual step is required. Use disposable ledgers and the installed operator runbook for synthetic policy and grant lifecycle tests. Exercise a separate trusted verifier and fake GitHub. Keep all real operator stores and live GitHub untouched. Standing filing rules and current scoped task authority remain separate.

## Validation Sign-Off

- [x] All tasks have runnable automated coverage.
- [x] Guard tests exercise failing controls.
- [x] Full suite and property job pass on the reviewed candidate `c8100ba`.
- [x] Nyquist coverage status reflects execution evidence.

DevFlow question `18f60790c654bebc` recorded denniyahh's choice to fix the installed console gap. The failing preflight control at `706b241` preceded the implementation at `c0da11c`. The installed module passed 14 cases and exercised console creation and lost-reply reconciliation against simulated GitHub. After the final recovery correction, the full suite at `c8100ba` passed 1,127 tests and 51 subtests. Two live advisory tests were skipped. The pinned CI-profile property suite passed eight tests. Strict production mypy, Ruff, and formatting passed. The pinned whole-tree mypy diagnostic in an incumbent property test was reproduced at the phase base.

## Multi-Source Coverage Audit

| Source | ID | Feature / constraint | Plan(s) | Status |
|---|---|---|---|---|
| GOAL | — | Immediate authorized personal issue plus validated resumable remote actions, with operator grant verified independently of caller text | 09-01, 09-02, 09-05, 09-06 | COVERED |
| REQ | OWN-01 | qualifying issue before immediate fix | 09-01, 09-04, 09-05, 09-06 | COVERED |
| REQ | OWN-02 | personal/no-immediate queues locally | 09-02, 09-06 | COVERED |
| REQ | OWN-03 | third-party queues with no daytime write | 09-02, 09-06 | COVERED |
| REQ | OWN-04 | unknown/ambiguous stays local without inference | 09-01, 09-02, 09-06 | COVERED |
| REQ | DUP-04 | rejection history plus complete issue/PR checks and final refresh | 09-03, 09-04, 09-05, 09-06 | COVERED |
| REQ | BAT-04 | scoped verification, explicit disclosure, rule validation, exact binding and uncertain-effect recovery | 09-02, 09-04, 09-05, 09-06 | COVERED |
| CONTEXT | D-01–D-03 | dedicated offline-adjacent immediate handoff and blocking result | 09-01, 09-06 | COVERED |
| CONTEXT | D-04–D-07 | explicit registry, independent permissions, operator-issued scoped task grant, safe routing, standing exact filing policy | 09-01, 09-02, 09-05, 09-06 | COVERED |
| CONTEXT | D-08–D-11 | single claimed investigation after eligible preflight, current policy, PR coverage, complete/final search | 09-03, 09-04, 09-05, 09-06 | COVERED |
| CONTEXT | D-12–D-14 | explicit publishable sources, durable preparation, single-winner dispatch and reconciliation after possible send | 09-01, 09-04, 09-05, 09-06 | COVERED |
| RESEARCH | — | additive SQLite authority/action schema; no file journal | 09-01, 09-05 | COVERED |
| RESEARCH | — | preserve `list_issues`, add typed issue/PR inventory | 09-03 | COVERED |
| RESEARCH | — | verified per-observation content, current template and attribution, exact marked payload and at-most-once recovery | 09-02, 09-04, 09-05, 09-06 | COVERED |
| RESEARCH | — | Hypothesis required-job invariants and installed-wheel normal use | 09-02, 09-04, 09-05, 09-06 | COVERED |
| RESEARCH | — | installed production registrar issuance, inspection and revocation independent of caller audit text. Explicit operator policy writer and disposable acceptance only | 09-01, 09-02, 09-05, 09-06 | COVERED |
| BOUNDARY | — | Phase 10 scheduling, Phase 11 review/Jev, Phase 12 migration/cutover | none | EXCLUDED — assigned later |

## Validation Audit 2026-12-24

| Metric | Count |
|---|---|
| Gaps found | 1 |
| Resolved | 1 |
| Escalated | 0 |

## Validation Audit 2026-12-24

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

Revalidated `7c2afb7` across all six Phase 09 requirements. The combined
authority, publication, CLI, decision, matching and database gate passed
161 tests in 11.87 seconds. The pinned CI-profile property gate passed
8 tests in 7.72 seconds. The installed wheel passed all 14 acceptance
cases in 28.80 seconds, and the required-case report check rejected a
missing case and a skipped case. Ruff lint and format checks and strict
production mypy passed.
