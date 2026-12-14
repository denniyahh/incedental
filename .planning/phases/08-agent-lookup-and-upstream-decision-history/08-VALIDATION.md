---
phase: "08"
slug: "agent-lookup-and-upstream-decision-history"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-13"
---

# Phase 08 — Validation Strategy

## Test Infrastructure

| Property | Value |
|---|---|
| Framework | Project pytest and disposable SQLite fixtures |
| Config file | `pyproject.toml` |
| Incumbent intake regression | `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_db.py tests/test_intake_matching.py tests/test_intake_cli.py tests/test_intake_acceptance.py` |
| Full suite | `timeout 300s .venv/bin/python -m pytest -q` |
| Static gates | `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`, and `.venv/bin/mypy src tests` |

At source baseline `1c09ec2`, the four incumbent suites timed out at 120 seconds on the first run. A retry with `timeout 300s` and the same pytest selection (`-p no:cacheprovider`) passed 79 tests in 84.96 seconds. Phase 08 implementation tests remain execution work.

## Sampling Rate

- After each task, run its bounded command and record the expected failing control and passing case.
- After each wave, run the full suite and record skips and timeouts.
- Before phase verification, run the installed-wheel offline acceptance and all static gates.

## Per-Task Verification Map

| Plan / Task | Wave | Requirements | Threats | Bounded command | Failing direction | Status |
|---|---:|---|---|---|---|---|
| 08-01 T1 — read-only check tracer | 1 | AGT-02, AGT-04, AGT-05 | T-08-01, T-08-02 | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup.py tests/test_intake_matching.py tests/test_intake_db.py` | Run all six original controls plus hidden decisive rows, populated v1, standalone clue and streams, wrapper busy rollback, and zero-byte/stale sidecar controls. | COVERED |
| 08-02 T1 — append sourced decision | 2 | AGT-04, AGT-05, HIS-01 | T-08-03, T-08-04 | `timeout 120s .venv/bin/python -m pytest -q tests/test_decisions.py tests/test_intake_db.py tests/test_intake_cli.py tests/test_intake_acceptance.py` | Fault each migration stage, reject unknown/foreign scope without changes, isolate screened resubmission, test attestation, immutable guidance and public issue-coordinate scope. | COVERED |
| 08-03 T1 — shared policy evaluator | 3 | AGT-02, HIS-02, HIS-03 | T-08-05, T-08-06 | `timeout 90s .venv/bin/python -m pytest -q tests/test_decisions.py tests/test_lookup.py tests/test_intake_matching.py` | Later-page conflict removes suppression, unrelated event leaves conflict, scoped resolution restores policy with history intact, and missing constrained coordinates or rejected evidence withholds authority. | COVERED |
| 08-04 T1 — intake policy receipts | 4 | AGT-04, HIS-03 | T-08-07, T-08-08 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_matching.py tests/test_intake_cli.py tests/test_decisions.py` | Exact permitted replay and rejected strict replay, pre-create reassessment with prior, distinct creation without prior, and immutable legacy/new receipts. | COVERED |
| 08-05 T1 — list/search/show | 5 | AGT-04, HIS-01, HIS-02 | T-08-09, T-08-10 | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup_cli.py tests/test_cli.py tests/test_lookup.py` | Literal metacharacters, private-only discovery rejection, frozen traversal after backdated append, and actual log receipt before and after changed current policy. | COVERED |
| 08-06 T1 — bounded briefing | 6 | AGT-01, AGT-02, AGT-05 | T-08-11, T-08-12 | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup.py tests/test_lookup_cli.py` | New project with affected dependency gets guidance. Split evidence, uncovered coordinates and conflict withhold action. Quiescent snapshots and legacy reads are unchanged. | COVERED |
| 08-07 T1 — fast local skill/CLI contract | 7 | all seven | T-08-13, T-08-14, T-08-15 | `timeout 30s .venv/bin/python -m pytest -q tests/test_lookup_skill_contract.py tests/test_lookup_cli.py` | Command exceeds 30 seconds/nonzero, isolated skill mutation survives, command schema drifts, or the failed lookup handoff loses the observation ID. | COVERED |
| Phase 08 installed E2E gate | 7, required by 08-07 T1 | all seven | T-08-13, T-08-15 | `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_acceptance.py -k 'lookup or decision or readme'` | Network/forbidden-process controls do not fail first, wrong wheel origin is used, the read environment permits fixture Git, a marked README flag mutation survives, or planted content persists/echoes. | COVERED |

## Local review regression controls

Run these cases in the owning task commands above. Require each paired control before signing off the installed workflow.

| Wave | Control | Failure condition |
|---|---|---|
| 2 | test_scope_binding_tracks_revocation_without_rewriting_history | A committed revocation leaves authority live, rollback loses it, or retry restores it. |
| 3 | test_check_resolves_version_only_before_confirmation, test_check_independent_version_still_requires_revision, test_check_revoked_scope_loses_authority | Extra revision hides a version-only match, competing matches confirm, or missing, conflicting or revoked scope authorizes advice. |
| 4 | test_pending_reconciliation_survives_policy_and_redaction, test_recurrence_after_revocation_preserves_original_receipt | New pending output loses reconciliation, a fresh occurrence inherits revoked advice, or accepted bytes change. |
| 5 | test_show_revoked_scope_preserves_accepted_result | Revocation erases history or inspection reports the old authority as current. |
| 6 | test_brief_respects_revision_and_live_bindings | Briefing bypasses a revision pin or revocation. |
| 7 | test_lookup_skill_requires_check_even_after_brief | Skipping brief fails or making check optional passes. |

## Spec-Less Review Assumptions

No SPEC exists. The deterministic spec-less probe reported `applicable=7` and `unresolved/unclassified=7`, covering every Phase 08 requirement ID. These are review assumptions, not automatic classifications. Each is wired directly to acceptance:

| Requirement | Focused test | Installed-console assertion in `test_installed_cli_lookup_history_acceptance` unless named separately |
|---|---|---|
| AGT-01 | `test_brief_filters_project_and_version_and_is_quiet_when_empty` | Fresh project declaring affected version gets bounded results. Unrelated dependencies are quiet and unavailable has a safe nonzero result. |
| AGT-02 | `test_check_distinguishes_no_match_from_unavailable`, `test_lookup_skill_contract_and_isolated_mutations` | The skill mutation test requires check with or without briefing. Early check distinguishes match, candidates, no_match, and unavailable. Candidates withhold guidance and reads add no occurrence. |
| AGT-04 | `test_lookup_cli_json_human_list_search_show` | Use real IDs returned by log and record-decision through list/search/show. Show actual schema-2 accepted and current policy, plus sparse v1 receipt. |
| AGT-05 | `test_check_code_only_and_validation_streams`, `test_rejected_decision_neither_persists_nor_echoes` | Prove wheel origin and guarded Python paths. `test_installed_lookup_rejected_secret_neither_persists_nor_echoes` checks both safe rejection streams and persistence. |
| HIS-01 | `test_record_decision_preserves_append_only_attribution_and_source` | Record scoped attested source from the public issue ID. Inspect both conflicting sources and their later resolution, preserving history. |
| HIS-02 | `test_policy_keeps_disposition_applicability_fix_and_guidance_independent` | Check a version-only issue with an extra revision. Compare check and brief on a revision-pinned independent scope before and after revocation. Show retains history. Check an affected version with an applicable workaround and a fix elsewhere. Already-fixed version must not suggest that same upgrade. |
| HIS-03 | `test_public_log_decision_check_recurrence_without_scope_fixtures`, `test_material_change_precedes_identity_outcome` | Public log → record-decision → check → recurrence from an absent store with no SQL scope creation. Compare equivalent suppression, grounded pending reassessment with reconcile_observation and screened replay. |

The installed gate separately selects the fixture-Git denial control and the executable README test, including its single-flag mutation. Scope the offline guard claim to the instrumented Python paths and installed commands.

The assumption-delta detector matched “another investigation.” Plan 08-03 records `no-change`: canonical issue ID remains primary; an equivalent recurrence is subordinate and must reuse policy without another investigation.

## Prohibition Recall

The two-stage adversarial recall/precision pass was applied to all seven requirement statements. Routine correctness items were dropped, and SQL injection/path/privacy canon is owned by the ASVS L1 threat models. One genuine bespoke safety prohibition remains as a descriptor-less flagged projection in 08-01: stored issue, decision, or guidance text must never become executable agent instructions or remote-action authorization. Existing explicit privacy and closure/inference rules stay direct acceptance criteria rather than duplicate prohibition rows.

## Wave 0 Requirements

The owning tasks write `tests/test_lookup.py`, `tests/test_decisions.py`, `tests/test_lookup_cli.py`, and `tests/test_lookup_skill_contract.py` before production changes, and extend `tests/test_intake_acceptance.py` in its owning RED cycle. Reuse the existing pytest and offline wheel harness. `wave_0_complete` remains false until those RED artifacts exist and their JUnit evidence passes `tdd-red-evidence`.

Plan-time command validation fed each exact `<automated>` body to `bash -n` on stdin and observed exit 0; each `<verify>` records `[VALIDATED: bash-n exit 0]` immediately after `<fails_when>`. This is parse-only evidence, not a test result: the four new test modules are future RED targets created by their owning tasks. The separately executed incumbent baseline remains the 79-test result recorded above.

## Manual-Only Verifications

None. Skill instruction ordering, command examples, quiet-human behavior, and package origin are automated through mutation tests and the offline installed-wheel scenario. A runtime hook or model service is unnecessary.

## Multi-Source Coverage Audit

| Source | ID | Feature / constraint | Plan | Status |
|---|---|---|---|---|
| GOAL | — | Applicable workarounds and earlier upstream decisions before investigation | 01–07 | COVERED |
| REQ | AGT-01 | Optional bounded project/version briefing | 06, 07 | COVERED |
| REQ | AGT-02 | Portable early read-only check and explicit unavailable | 01, 03, 06, 07 | COVERED |
| REQ | AGT-04 | Stable structured IDs plus list/search/show | 01, 02, 04, 05, 07 | COVERED |
| REQ | AGT-05 | Offline local operation and screen-before-persist | 01, 02, 06, 07 | COVERED |
| REQ | HIS-01 | Sourced dated append-only attributed history | 02, 05, 07 | COVERED |
| REQ | HIS-02 | Independent disposition/applicability/action/fix | 03, 05, 07 | COVERED |
| REQ | HIS-03 | Shared suppression/material-change policy | 03, 04, 07 | COVERED |
| RESEARCH | R-READ | Private rollback-header preflight on a stable path, WAL refusal before sqlite3, independent `mode=ro`/`query_only`, coherent causal snapshot | 01 | COVERED |
| RESEARCH | R-MATCH | Shared association selector with conservative incomplete lookup and exhaustive intake | 01, 04 | COVERED |
| RESEARCH | R-HISTORY | Atomic additive schema 3, no fabricated guidance backfill | 02 | COVERED |
| RESEARCH | R-POLICY | Full-timeline conflict via bounded stable-cursor pages and structured material-change policy | 03, 04, 05 | COVERED |
| RESEARCH | R-QUERY | Typed JSON/human results, escaped output, parameterized bounded queries | 01, 05, 06 | COVERED |
| RESEARCH | R-SKILL | Separate profile-optional local lookup skill | 07 | COVERED |
| RESEARCH | R-WHEEL | Offline installed wheel, package origin, network/process/privacy controls | 07 | COVERED |
| CONTEXT | D-01 | Check early with dependency plus clue | 01, 07 | COVERED |
| CONTEXT | D-02 | Bounded candidates; withhold unconfirmed guidance | 01 | COVERED |
| CONTEXT | D-03 | Unavailable visible; continue diagnosis | 01, 07 | COVERED |
| CONTEXT | D-04 | Log only observed failures; reads create no occurrence | 01, 06, 07 | COVERED |
| CONTEXT | D-05 | Dedicated stable-ID decision command and required fields | 02 | COVERED |
| CONTEXT | D-06 | Preserve conflicts and withhold disputed suppression | 03 | COVERED |
| CONTEXT | D-07 | Explicit attribution; inference is a lead | 02, 03 | COVERED |
| CONTEXT | D-08 | Store source plus mandatory screened rationale as paraphrase; optional excerpt; safe resubmission | 02 | COVERED |
| CONTEXT | D-09 | Reassess only on material evidence | 03 | COVERED |
| CONTEXT | D-10 | Changed case pending with prior reason/evidence | 04 | COVERED |
| CONTEXT | D-11 | Keep workaround; upgrade only for relevant release | 03 | COVERED |
| CONTEXT | D-12 | Concise suppression plus full inspectable timeline through bounded cursor pages | 04, 05 | COVERED |

Deferred remote publication (Phase 09), overnight processing (Phase 10), and legacy import/cutover (Phase 12) are excluded, not gaps. The Phase 10 dependency is limited to calling the local pure policy contract.

## Final Sign-Off Commands

Run in this order and preserve each parent exit status:

1. `timeout 30s .venv/bin/python -m pytest -q tests/test_lookup_skill_contract.py tests/test_lookup_cli.py`
2. `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_acceptance.py -k 'lookup or decision or readme'`
3. `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_db.py tests/test_intake_matching.py tests/test_intake_cli.py tests/test_intake_acceptance.py`
4. `timeout 120s .venv/bin/python -m pytest -q tests/test_lookup.py tests/test_decisions.py tests/test_lookup_cli.py tests/test_lookup_skill_contract.py`
5. `timeout 300s .venv/bin/python -m pytest -q`
6. `.venv/bin/ruff check .`
7. `.venv/bin/ruff format --check .`
8. `.venv/bin/mypy src tests`
9. Offline wheel control inside the acceptance test: `uv --no-cache --offline build`, disposable environment creation, `uv pip install --no-deps`, and an assertion that console plus `incedental.__file__` resolve inside that environment.

Schema-gate note: no configured ORM schema path is in scope, so no production database push task is authorized. SQLite schema evolution is exercised only through the runtime transaction on disposable copies; live operator-store migration occurs only when the operator later invokes the installed CLI.

API-coverage note: Phase 08 uses a local Python standard-library/SQLite workflow and adds no external API, SDK, service, package, or user setup.

## Validation Sign-Off

- [x] All seven tasks have grounded bounded automated checks with immediate observable failure conditions.
- [x] Every mutation, read-only, snapshot, conflict, privacy, package-origin, and offline guard claim has a named failing control.
- [x] Every requirement and D-01 through D-12 maps to a direct plan and acceptance test.
- [x] The incumbent regression passed 79 tests on retry at `1c09ec2`.
- [x] Plans 08-01 through 08-07 recorded RED classifier evidence and passing task gates in their summaries.

## Execution Evidence

The final implementation is `4c6d8ae`. The offline wheel gate passed 5 tests, including the package origin, process denial, privacy, and executable README controls. The fast gate passed 13 tests, the incumbent intake regression passed 92, and the final combined lookup and decision selection passed 61 at `623f896`, which shares the same implementation. The full suite at `4c6d8ae` passed 1,014 tests and 51 subtests with four opt-in skips. Ruff lint, Ruff formatting, and strict mypy passed.

Waves 2 through 6 used their bounded plan gates and static checks. Full-suite results were recorded at waves 1 and 7.

### Nyquist rerun at `740db1f`

The fast skill and CLI gate passed 19 tests. A single run covering every mapped pytest file passed 233 tests, including the offline installed-wheel tests, process and network denial controls, and all six issue #40 behaviors. Both pytest runs exited 0. Ruff lint, Ruff formatting, and strict mypy also passed.

All seven Phase 08 requirements have passing automated coverage for their Phase 08 scope. The skill mutation tests check the written advisory contract, and the installed-wheel tests check the command boundaries. The held-out agent-behavior check described in `08-VERIFICATION.md` remains unverified.

## Validation Audit 2026-12-14

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
