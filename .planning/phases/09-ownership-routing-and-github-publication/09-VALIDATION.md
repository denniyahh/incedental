---
phase: "09"
slug: ownership-routing-and-github-publication
status: ready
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
| Feedback budget | 90 seconds targeted, 300 seconds full suite. Runtime pending execution. |

## Sampling Rate

- Run the plan's named targeted checks after every task, including the failing control for each guard.
- Run the full suite after each wave. Run the property job for touched invariants.
- Before verification, run the full suite, static checks, and installed-wheel acceptance tests.

## Per-Task Verification Map

| Plan / Task | Requirements and decisions | Test target created in task | Automated gate |
|---|---|---|---|
| 09-01 Task 1 | OWN-01, OWN-04; D-01–D-06 | `tests/test_publication_cli.py` plus schema/grant assertions in `tests/test_intake_db.py` | `timeout 120s .venv/bin/python -m pytest -q tests/test_publication_cli.py tests/test_intake_db.py tests/test_intake_cli.py` |
| 09-02 Task 1 | OWN-02, OWN-03, OWN-04, BAT-04; D-04–D-07 | `tests/test_authority.py`, `tests/test_publication_properties.py`; valid versus forged/self-asserted, missing, expired, mismatched, revoked/freshness grant controls | Example gate plus exact required property-job command from the plan |
| 09-03 Task 1 | DUP-04; D-08, D-10, D-11 | `tests/test_publication.py`; extend existing `tests/test_execute_remote.py`/`tests/conftest.py` before production edits | `timeout 90s .venv/bin/python -m pytest -q tests/test_publication.py tests/test_execute_remote.py` |
| 09-04 Task 1 | DUP-04, OWN-01; D-08–D-11 | Extend `tests/test_publication.py` and `tests/test_publication_properties.py` in the same RED commit | Publication/decision/matching examples plus property job |
| 09-05 Task 1 | OWN-01, DUP-04, BAT-04; D-05, D-07, D-11–D-14 | Extend `tests/test_publication.py` and `tests/test_publication_properties.py` in the same RED commit; bind filing permission separately from verified grant and recheck grant before remote/final handoff | Publication/remote/database examples plus property job |
| 09-06 Task 1 | all six requirements; D-01–D-14 | Extend existing `tests/test_intake_acceptance.py` and `tests/test_publication_cli.py` before skill edits; exercise installed valid and invalid grant paths through the normal CLI | fast CLI plus installed-wheel acceptance; then `graphify . --update` from the captured execution worktree with build-state root/resulting-head and ignored-output checks |

## Wave 0 Requirements

- [x] Every production task introduces its named focused test in the same RED commit; no verify target depends on a later plan to create it.
- [x] `tests/test_publication_properties.py` is introduced in 09-02 and extended later; the existing required job collects `tests/test_*_properties.py` with pinned Hypothesis.
- [x] The `.venv/bin/python` path and the Phase 08 `timeout 90s`/`timeout 120s` command forms exist at planning head.

## Spec-Less Probe Predicates

- **OWN-01 — idempotency/concurrency:** exact retry and synchronized concurrent calls converge on at most one create and one verified issue link.
- **DUP-04 — adjacency/empty/ordering:** adjacent candidates are retained; complete empty and incomplete empty differ; page partition/order and identical repeats cannot change the typed result.
- **BAT-04 — adjacency/empty/ordering:** every adjacent material input is bound, filing permission and the actual verified registrar grant are separate, an empty/forged/expired/revoked/mismatched grant blocks, and grant validation plus action intent/recovery ordering cannot be rearranged into remote-before-verification or write-before-intent.
- **OWN-02/03/04 — unclassified assumptions:** remain visibly flagged until 09-02's direct routing and zero-remote controls pass; `overnight` is only a route, not Phase 10 execution.

## Prohibition Recall

- Kept as descriptor-less flagged prohibitions in plan frontmatter: caller actor/reference text never supplies task authority; no conversion of observation/fork discovery into consent; no widening filing authorization into comment/remediation/destination/payload authority.
- Private-data disclosure, command injection, and access-control canon route to the Phase 09 ASVS L1 threat registers and `$gsd-secure-phase`; they are not duplicated as bespoke prohibitions.
- Routine correctness candidates (empty sets, ordering, idempotency, mutation, retry) are owned by the edge predicates and automated tests above.

## Manual-Only Verifications

Use disposable ledgers, operator-policy fixtures, trusted-registrar grant fixtures, and fake GitHub responses for automated acceptance. Perform no live registry/grant population. Any later live write requires explicit filing authorization for its exact target/payload plus a current grant for immediate remediation.

## Validation Sign-Off

- [ ] All tasks have runnable automated checks or declare the task that creates them.
- [ ] Guard tests exercise a failing control and vary only the relevant input.
- [ ] Full suite and property job pass.
- [ ] Set Nyquist status after execution evidence.

**Approval:** ready for execution; execution evidence still required before checking the sign-off boxes.

## Multi-Source Coverage Audit

| Source | ID | Feature / constraint | Plan(s) | Status |
|---|---|---|---|---|
| GOAL | — | Immediate authorized personal issue plus validated resumable remote actions, with operator grant verified independently of caller text | 09-01, 09-02, 09-05, 09-06 | COVERED |
| REQ | OWN-01 | qualifying issue before immediate fix | 09-01, 09-04, 09-05, 09-06 | COVERED |
| REQ | OWN-02 | personal/no-immediate queues locally | 09-02, 09-06 | COVERED |
| REQ | OWN-03 | third-party queues with no daytime write | 09-02, 09-06 | COVERED |
| REQ | OWN-04 | unknown/ambiguous stays local without inference | 09-01, 09-02, 09-06 | COVERED |
| REQ | DUP-04 | rejection history plus complete issue/PR checks and final refresh | 09-03, 09-04, 09-05, 09-06 | COVERED |
| REQ | BAT-04 | exact authorization/content binding and uncertain-effect recovery | 09-02, 09-05, 09-06 | COVERED |
| CONTEXT | D-01–D-03 | dedicated offline-adjacent immediate handoff and blocking result | 09-01, 09-06 | COVERED |
| CONTEXT | D-04–D-07 | explicit registry, independent permissions, operator-issued scoped task grant, safe routing, standing exact filing policy | 09-01, 09-02, 09-05, 09-06 | COVERED |
| CONTEXT | D-08–D-11 | shared investigation evidence, current policy, PR coverage, complete/final search | 09-03, 09-04, 09-05 | COVERED |
| CONTEXT | D-12–D-14 | intent before send, reconcile before retry, uncertain stays pending | 09-05, 09-06 | COVERED |
| RESEARCH | — | additive SQLite authority/action schema; no file journal | 09-01, 09-05 | COVERED |
| RESEARCH | — | preserve `list_issues`, add typed issue/PR inventory | 09-03 | COVERED |
| RESEARCH | — | exact marker-bearing payload screen/binding and at-most-once recovery | 09-05 | COVERED |
| RESEARCH | — | Hypothesis required-job invariants and installed-wheel normal use | 09-02, 09-04, 09-05, 09-06 | COVERED |
| RESEARCH | — | trusted registrar grant validity/scope/expiry/revocation independent of caller audit text; explicit operator policy writer; no live population | 09-01, 09-02, 09-05, 09-06 | COVERED |
| BOUNDARY | — | Phase 10 scheduling, Phase 11 review/Jev, Phase 12 migration/cutover | none | EXCLUDED — assigned later |
