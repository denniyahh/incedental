---
phase: "08"
slug: agent-lookup-and-upstream-decision-history
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-14"
---

# Phase 08 — Security

| Boundary | Data crossing |
|---|---|
| CLI to private database and output | Caller clues, decision attribution, receipts, and screened projections |
| Database path to SQLite | Private file identity, rollback-journal state, and schema capabilities |
| Stored history to policy | Applicable evidence, conflicts, guidance, and accepted receipt bytes |
| Installed console to process and network APIs | Instrumented Python calls, including the fixture Git provenance path |

## Threat Register

| Threat ID | Severity | Disposition | Verified mitigation | Status |
|---|---|---|---|---|
| T-08-01 | High | Mitigate | `open_readonly_intake_db` checks the rollback header before connecting and reads with independent `mode=ro` and `query_only` barriers. `test_readonly_barriers_are_independently_causal` and `test_wal_and_unrecognized_headers_refuse_before_connect` exercise both protections. | Closed |
| T-08-02 | High | Mitigate | `select_match` binds selector inputs, bounds lookup rows, and reports incomplete evidence without confirming identity. `test_check_overflow_never_confirms_or_reports_no_match` exercises the hidden-row control. | Closed |
| T-08-03 | High | Mitigate | `record_decision` screens before opening the writer and binds inserted values. `test_rejected_decision_neither_persists_nor_echoes` exercises rejection and persistence. | Closed |
| T-08-04 | High | Mitigate | `record_decision` requires attested, statement-specific attribution for authority and appends stable event IDs. `test_record_decision_preserves_append_only_attribution_and_source` and `test_closure_and_inference_do_not_become_maintainer_rejection` cover the attribution split. | Closed |
| T-08-05 | High | Mitigate | `evaluate_decision_policy` folds the applicable timeline and preserves disputed states. `test_policy_folds_bounded_timeline_pages_without_missing_conflict` places conflicting evidence on a later page. | Closed |
| T-08-06 | High | Mitigate | Policy distinguishes authoritative evidence from inference and screens guidance before output. `test_inference_and_unclear_closure_never_suppress` and `test_policy_equal_fixed_release_and_required_screening` exercise these boundaries. | Closed |
| T-08-07 | High | Mitigate | Intake stores and replays accepted bytes with schema-versioned receipt handling. `test_original_receipt_replay_is_byte_exact_after_new_decision` compares replay before and after a new decision. | Closed |
| T-08-08 | High | Mitigate | Intake evaluates structured material change and screens new receipt content. `test_pending_reconciliation_survives_policy_and_redaction` and `test_policy_receipt_screening_and_replay` exercise pending evidence and rejection. | Closed |
| T-08-09 | High | Mitigate | `_collection_query` binds filters and limits, escapes literal search, and selects public fields in stable order. `test_search_treats_percent_underscore_and_backslash_literally` and `test_search_cannot_discover_private_only_matches` cover the search boundary. | Closed |
| T-08-10 | Medium | Mitigate | `_screen_inspection` screens output and the CLI escapes human-facing strings. `test_lookup_output_omits_private_evidence_and_escapes_controls` checks both. | Closed |
| T-08-11 | High | Mitigate | `brief_issues` applies explicit project evidence and version/revision constraints. `test_brief_project_context_and_dependency_evidence_do_not_mix` and `test_brief_respects_revision_and_live_bindings` exercise conflicting evidence. | Closed |
| T-08-12 | Medium | Mitigate | `brief_issues` reuses the checked snapshot opener. `test_brief_is_bounded_deterministic_and_read_only` checks read-only behavior in the fixture store. | Closed |
| T-08-13 | High | Mitigate | Installed acceptance verifies the console and import origin and exercises the startup Python process and socket guards. The fixture Git denial control compares the read environment with the approved provenance fixture configuration. | Closed |
| T-08-14 | High | Mitigate | The portable skill treats stored content as data and requires an early public CLI check. `test_lookup_skill_contract_and_isolated_mutations` and `test_lookup_skill_requires_check_even_after_brief` protect the skill contract. | Closed |
| T-08-15 | High | Mitigate | `test_installed_lookup_rejected_secret_neither_persists_nor_echoes` checks the generated marker against output streams and disposable store bytes. | Closed |

## Accepted Risks Log

No accepted risks.

## Security Audit Trail

| Date | Threats | Closed | Open | Run by |
|---|---:|---:|---:|---|
| 2026-12-14 | 15 | 15 | 0 | Codex |

## Sign-Off

The planned ASVS Level 1 controls were checked against implementation `4c6d8ae`, its full suite, and the installed-wheel gate. The offline guard evidence covers the instrumented Python paths and invoked CLI commands.
