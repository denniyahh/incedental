---
phase: "08"
slug: "agent-lookup-and-upstream-decision-history"
status: ready
nyquist_compliant: true
wave_0_complete: false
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

The four incumbent suites passed 79 tests in 46.69 seconds at the current planning baseline, `5b0a3a1`.

## Sampling Rate

- After each task, run its bounded command and record the expected failing control and passing case.
- After each wave, run the full suite and record skips and timeouts.
- Before phase verification, run the installed-wheel offline acceptance and all static gates.

## Per-Task Verification Map

| Plan / Task | Wave | Requirements | Threats | Bounded command | Failing direction |
|---|---:|---|---|---|---|
| 08-01 T1 — read-only check tracer | 1 | AGT-02, AGT-04, AGT-05 | T-08-01, T-08-02 | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup.py tests/test_intake_matching.py tests/test_intake_db.py` | Exact `ro/on`, `rw/on`, and `ro/off` DML cases must be read-only; only `rw/off` writes. WAL/unrecognized header refuses before sqlite3. Deterministic rollback `BEGIN` blocks writer commit; removing only `BEGIN` permits commit and changed second SELECT. |
| 08-02 T1 — append sourced decision | 2 | AGT-04, AGT-05, HIS-01 | T-08-03, T-08-04 | `timeout 90s .venv/bin/python -m pytest -q tests/test_decisions.py tests/test_intake_db.py tests/test_intake_cli.py` | Injected DDL failure preserves prior schema/data; planted mandatory rationale/optional excerpt creates no row/file or echo; duplicate paraphrase key is rejected. |
| 08-03 T1 — shared policy evaluator | 3 | AGT-02, HIS-02, HIS-03 | T-08-05, T-08-06 | `timeout 90s .venv/bin/python -m pytest -q tests/test_decisions.py tests/test_lookup.py tests/test_intake_matching.py` | A single source suppresses; a conflict after the first 32-event page must remove suppression. Cursor pages cannot repeat/skip. Prose-only detail remains equivalent. |
| 08-04 T1 — intake policy receipts | 4 | AGT-04, HIS-03 | T-08-07, T-08-08 | `timeout 90s .venv/bin/python -m pytest -q tests/test_intake_matching.py tests/test_intake_cli.py tests/test_decisions.py` | Later policy changes must not change same-key replay bytes; a pending material-change candidate must not gain suppression/workaround. |
| 08-05 T1 — list/search/show | 4 | AGT-04, HIS-01, HIS-02 | T-08-09, T-08-10 | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup_cli.py tests/test_cli.py tests/test_lookup.py` | `%`, `_`, and `\` stay literal; decision pages stay at most 32 and cursor traversal cannot repeat/skip; raw controls/private evidence fail rendering. |
| 08-06 T1 — bounded briefing | 5 | AGT-01, AGT-02, AGT-05 | T-08-11, T-08-12 | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup.py tests/test_lookup_cli.py` | Unrelated project/version and unknown-coordinate fixtures are empty; quiescent rollback-store fingerprints match; WAL refuses before connect. |
| 08-07 T1 — fast local skill/CLI contract | 6 | all seven | T-08-13, T-08-14, T-08-15 | `timeout 30s .venv/bin/python -m pytest -q tests/test_lookup_skill_contract.py tests/test_lookup_cli.py` | Command exceeds 30 seconds/nonzero, isolated skill mutation survives, command schema drifts, or unavailable/no-match/log-after-observation ordering disappears. |
| Phase 08 installed E2E gate | after wave 6 | all seven | T-08-13, T-08-15 | `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_acceptance.py -k 'lookup or decision or readme'` | Network/forbidden-process controls do not fail first, wrong wheel origin is used, external path is reached, or planted content persists/echoes. |

## Spec-Less Review Assumptions

No SPEC exists. The deterministic spec-less probe reported `applicable=7` and `unresolved/unclassified=7`, covering every Phase 08 requirement ID. These are review assumptions, not automatic classifications. Each is wired directly to acceptance:

| Requirement | Direct acceptance test |
|---|---|
| AGT-01 | `test_brief_filters_project_and_version_and_is_quiet_when_empty` |
| AGT-02 | `test_check_distinguishes_no_match_from_unavailable` and `test_lookup_skill_contract_and_isolated_mutations` |
| AGT-04 | `test_lookup_cli_json_human_list_search_show` |
| AGT-05 | `test_installed_cli_lookup_history_acceptance` and `test_installed_lookup_rejected_secret_neither_persists_nor_echoes` |
| HIS-01 | `test_record_decision_preserves_append_only_attribution_and_source` |
| HIS-02 | `test_policy_keeps_disposition_applicability_fix_and_guidance_independent` |
| HIS-03 | `test_equivalent_recurrence_returns_sourced_suppression_snapshot` and `test_material_change_stays_pending_with_prior_reason` |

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
| RESEARCH | R-READ | Private rollback-header preflight, WAL refusal before sqlite3, independent `mode=ro`/`query_only`, coherent causal snapshot | 01 | COVERED |
| RESEARCH | R-MATCH | One shared selector for lookup and intake | 01, 04 | COVERED |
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
- [x] The current-head incumbent regression passed 79 tests at `5b0a3a1`.
- [ ] Execution must record RED classifier evidence and final sign-off outputs before phase verification marks implementation complete.
