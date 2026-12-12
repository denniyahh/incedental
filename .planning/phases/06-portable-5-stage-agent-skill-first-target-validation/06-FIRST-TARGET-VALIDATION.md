# Phase 06 First-Target Read-Only Validation

This ledger contains sanitized aggregate evidence and public technical identities only. Raw
incident entries, profile values, drafts, search terms and results, remote diagnostics, and local
machine paths remained inside restricted temporary storage during the run.

## Run verdict

- observed_at_utc: 2026-12-12T01:19:54Z
- source_revision: 08a8dce454ccf61d5fde5b46c6aa74197ea14e4e
- pinned_oid: 7a62c4ad8eb6b1920a8b66a9ec1b7ee78d96b0be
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
| total entries | 231 |
| pre-linked entries | 42 |
| non-open entries | 22 |
| open unlinked entries | 167 |
| clusters | 167 |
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

The [pinned roadmap source](https://github.com/open-gsd/gsd-core/blob/7a62c4ad8eb6b1920a8b66a9ec1b7ee78d96b0be/src/roadmap.cts#L2289-L2305)
explicitly ties rebuilding existing wave annotations to issue 5321. A direct issue read verified
the repository, number, closed state, and matching behavior. The scoped open and closed searches
both completed with zero indexed results. The direct read established the exact match.

### Stage 3 — Repository-scoped issue search

- open_result_count: 0
- closed_result_count: 0
- search_coverage_status: complete
- exact_issue_identity_status: complete

Both searches used the upstream repository, explicit state, issue-only scope, structured output,
and a bounded result limit. The direct canonical issue read supplied the current identity and
state proof for the operator-nominated match.

### Stage 4 — Exact payload screening and mirror inventory

- renderer_status: complete
- payload_pii_status: complete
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

- log_byte_count_before: 285547
- log_byte_count_after: 285547
- log_mode_before: 600
- log_mode_after: 600
- directory_digest_before: 03235e1a93e3d6c8b97a441af59521462e087204fcd618549a1e6636fb52d96f
- directory_digest_after: 03235e1a93e3d6c8b97a441af59521462e087204fcd618549a1e6636fb52d96f
- anchor_digest_before: a63ccce58f45dd0552a7cc07e0de39b48b68c55c860fffe64f8b20daad5cd441
- anchor_digest_after: a63ccce58f45dd0552a7cc07e0de39b48b68c55c860fffe64f8b20daad5cd441

The log digest, byte count, mode, parent-directory digest, parsed-anchor digest, and disposable
checkout state were identical before and after the run.

## Repository gate evidence

The locked suite at `537e57f` exited zero with 825 passes, four opt-in skips and 17 passing subtests.
The actual ledger was selected with an explicitly supplied expected source revision of `08a8dce`.
The focused report suite, strict typing, lint, format and Git diff checks passed.
The re-review verified that write-shaped commands, conflicting evidence and local paths are rejected.
