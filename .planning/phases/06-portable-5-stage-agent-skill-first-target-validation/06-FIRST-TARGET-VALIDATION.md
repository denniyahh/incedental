# Phase 06 First-Target Read-Only Validation

This ledger contains sanitized aggregate evidence and public technical identities only. Raw
incident entries, profile values, drafts, search terms and results, remote diagnostics, and local
machine paths remained inside restricted temporary storage during the run.

## Run verdict

- observed_at_utc: 2026-12-12T13:25:58Z
- source_revision: b3b6cf43ac8e18022b90ce409aef5fafe13eaa8a
- prior_signed_live_snapshot: 63a9d1b5f2f0de982424307faa767de5558b898f
- revalidation_scope: issue-33
- pinned_oid: f29ac1391b2cbc54cd20f074bc7082edaf29a8e8
- auth_status: complete
- repository_identity_status: complete
- base_resolution_status: complete
- remote_local_oid_equal: true
- pinned_oid_stable_during_run: true
- open_search_status: complete
- closed_search_status: complete
- pii_passed: true
- pii_findings: 0
- mirror_inventory_status: complete
- log_bytes_equal: true
- directory_entries_equal: true
- command_allowlist_passed: true
- validation_status: PASS
- write_disposition: HOLD(no_operator_selection)
- preview_status: not_run_no_selection

The public `next` head was resolved twice to the same immutable OID. A shallow disposable clone
of public `next` resolved its `upstream/next` ref to that exact OID. No operator checkout or ref
was changed.

## Stage evidence

### Stage 1 — Parse and cluster

| observation | value |
| --- | ---: |
| profile validation | complete |
| parse command exit | 0 |
| cluster command exit | 0 |
| total entries | 235 |
| pre-linked entries | 42 |
| non-open entries | 22 |
| open unlinked entries | 171 |
| clusters | 171 |
| nominated candidate entries | 1 |

The nominated entry was open, had no parsed upstream reference, and mapped to one deterministic
cluster. Its bounded technical identifier passed the local scanner before use.

### Stage 2 — Pinned code inspection

- pinned_source_evidence_status: complete
- nominated_candidate_status: complete
- source_verdict: dup-of-existing-upstream
- upstream_action: LINK_ONLY
- upstream_url: https://github.com/open-gsd/gsd-core/issues/5321
- upstream_state: closed
- target_checkout_state_equal: true
- anchors_equal: true

The [pinned roadmap source](https://github.com/open-gsd/gsd-core/blob/f29ac1391b2cbc54cd20f074bc7082edaf29a8e8/src/roadmap.cts#L2131-L2138)
explicitly ties rebuilding existing wave annotations to issue 5321. A direct issue read verified
the repository, number, closed state, and matching behavior. The scoped open and closed searches
both completed, and the closed results contained the canonical issue exactly once. The direct read
reconciled its current closed state.

### Stage 3 — Repository-scoped issue search

- search_identifier_count: 1
- search_identifier_contract_status: complete
- search_limit: 100
- open_search_row_count: 8
- closed_search_row_count: 16
- open_search_saturated: false
- closed_search_saturated: false
- search_schema_status: complete
- search_coverage_status: complete
- exact_closed_search_match_status: complete
- exact_issue_identity_status: complete

Both searches used one locally screened lexical token through these exact command formats:

```sh
gh search issues --repo "$UPSTREAM_REPO" --state open --limit 100 --json number,url,title,state,isPullRequest -- "$IDENTIFIER"
gh search issues --repo "$UPSTREAM_REPO" --state closed --limit 100 --json number,url,title,state,isPullRequest -- "$IDENTIFIER"
```

Each returned an exit-zero well-formed array below the 100-row cap. The closed search supplied the
canonical match, and the direct issue read independently supplied its current identity and state.

### Stage 4 — Exact payload screening and mirror inventory

- renderer_status: complete
- template_source_status: pinned_checkout
- template_fallback_used: false
- template_fallback_reason: none
- profile_pii_patterns_status: adapted
- profile_pii_patterns_placeholder_count: 0
- payload_pii_status: complete
- payload_profile_pii_findings: 0
- report_pii_status: complete
- report_profile_pii_findings: 0
- payload_nonempty: true
- payload_byte_count: 922
- payload_contract_status: complete
- transport_preparation_status: complete
- operation_marker_status: unique_and_screened
- fork_label_scope_status: complete
- fork_label_count: 3
- fork_action: ENSURE_MIRROR
- candidate_mirror_status: confirmed_absence
- candidate_upstream_url: https://github.com/open-gsd/gsd-core/issues/5321
- mirror_inventory_recheck_status: complete

The exact nonempty fork payload used only public issue facts. It included the canonical upstream
header, the single incident date, an operation marker allocated before screening, the configured
`bug` label group, and all three verified fork labels. The normal local scanner returned zero
findings without changing the payload. Transport preparation validated the exact title, resolved
body, labels, and marker without launching a remote operation.

The complete all-state fork inventory classified upstream issue 5321 as a confirmed absence with
no competing match. The ten baseline mirrors remained unique:

| fork_issue | classification | upstream_issue |
| ---: | --- | ---: |
| 1 | unique | 5995 |
| 2 | unique | 5798 |
| 3 | unique | 4853 |
| 4 | unique | 6945 |
| 5 | unique | 6985 |
| 6 | unique | 6961 |
| 7 | unique | 6944 |
| 8 | unique | 6922 |
| 9 | unique | 6920 |
| 10 | unique | 6103 |

### Stage 5 — Boundary state

The operator nominated a read-only candidate but did not authorize remote or log mutation. No
sealed preview was required or run. The exact local payload and operation marker were removed with
the restricted run directory after evidence collection.

## Read command ledger

| family | shape | exit |
| --- | --- | ---: |
| git clone | public-read into restricted scratch | 0 |
| git ls-remote | public-read | 0 |
| incedental parse | local-read | 0 |
| incedental cluster | local-read | 0 |
| incedental render-template | local-read | 0 |
| incedental pii-check | local-read | 0 |
| gh auth status | read | 0 |
| gh api | method=GET | 0 |
| gh search issues | state=open | 0 |
| gh search issues | state=closed | 0 |
| incedental check-fork-mirrors | GET-only | 0 |

- mutation-shaped command count: 0

## Preservation evidence

- log_byte_count_before: 289907
- log_byte_count_after: 289907
- log_mode_before: 600
- log_mode_after: 600
- directory_digest_before: d9f809a852b6ec6b374b7db466edaa6e1de11c3d0584a784887b3419acfa3c8d
- directory_digest_after: d9f809a852b6ec6b374b7db466edaa6e1de11c3d0584a784887b3419acfa3c8d
- anchor_digest_before: bc9683bd943125c350437d5a1a6a5cc666124a0188efd01a28aabab8c7e3f3d6
- anchor_digest_after: bc9683bd943125c350437d5a1a6a5cc666124a0188efd01a28aabab8c7e3f3d6

The log digest, byte count, mode, parent-directory digest, parsed-anchor digest, and disposable
checkout state were identical before and after the run.

## Repository gate evidence

The prior signed live snapshot remains in history at `63a9d1b`. The issue-33 live check
used signed source revision `b3b6cf4`. The actual ledger passed 37 profile-aware tests with
the independently captured source revision and restricted adapted profile. A separate
109-test replay passed against the refreshed sanitized ledger.

At the same signed code tip, the full locked historical-ledger replay passed 861 tests
and 51 subtests with four opt-in skips. The preceding suite run had one eight-second
subprocess timeout in the unchanged surrogate fork-preflight case. The exact case passed
alone before the full rerun exited zero.
