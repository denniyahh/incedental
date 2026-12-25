## CONFIRMED

### 1. BLOCKER — Outbound create can still run after the grant is revoked or expires
`src/incedental/publication.py:1932-1938`

```python
refreshed = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
if refreshed.status != "authorized":
    return _result_pending(issue_id, refreshed, refreshed.reason_code or "authority_required")
if _authority_dispatch_identity(refreshed) != _authority_dispatch_identity(authority):
    return _result_pending(issue_id, refreshed, "pending_reconciliation")
try:
    created = create_issue(post, str(action[1]), str(action[2]))
```

`revoke_task_grant` (`src/incedental/authority.py:509-580`) has no interaction with an active `dispatching` action, and there is a check-then-call gap between `resolve_authority` and `create_issue`.

**Failure scenario:** Process A has a valid grant expiring at `T`. At `T-5ms` line 1932 returns `authorized`. Process B runs `revoke_task_grant(grant_id=...)` and commits at `T-1ms`. At `T+10ms` Process A calls `create_issue` and posts. Equally, a grant expiring at `T` passes line 1932 at `T-1ms` and posts at `T+1ms`. Result: a GitHub POST after revocation/expiry, violating D-07/BAT-04 and review criterion 3.

The same gap exists earlier: line 1932 is the only check after the commuting `UPDATE ... state='dispatching'` (line 1910), and `create_issue` includes `gh issue create` plus verification reads.

**Suggested fix:** Make revocation and dispatch mutually exclusive. Record a dispatch claim tied to the grant generation, and have `revoke_task_grant` refuse or record a revocation-pending state while a `dispatching` action references that grant (requiring reconciliation first). Re-check grant `revoked_at`, generation, and `expires_at` inside the same `BEGIN IMMEDIATE` transaction or immediately before launching `gh`, and reject launch if `expires_at <= now` or generation changed. Add a test that revokes/expires the grant between the authority check and the transport call and asserts zero POSTs.

---

### 2. BLOCKER — Publication verification uses a fabricated policy, bypassing operator-approved verifier and freshness
`src/incedental/publication.py:661-665`

```python
policy = AuthorityResult(
    "policy",
    scope.issue_id,
    verification_sources=(verifier_name,),
    verification_freshness_seconds=3600,
)
```

`claim_novel_investigation` never checks `verifier.name` against `authority.verification_sources` (`_trusted_investigation_preflight` only returns `authority`, and it is unused for source validation). `record_publication_verification` then validates against a synthetic policy that trusts whatever verifier name was stored in the claim and always allows 3600 seconds. `select_publication_evidence` (`publication.py:793`) and `render_publication_report` never re-check `verification_records.verified_at` against the current policy freshness or source list.

**Failure scenario:** Operator policy is recorded with `verification_sources=(\"trusted-verifier\",)` and `verification_freshness_seconds=60`. Operator calls:
```python
investigate_novel_issue(db, issue_id=ID,
    verifier=TrustedVerifier(\"operator-verifier\"), reproduce=reproduce)
```
where `reproduce` returns `verified_at = now - 1800s`, `verdict=\"reproduced\"`, distinct `expected`/`actual`. The synthetic policy accepts the unapproved verifier name and accepts a 30-minute-old result under the 3600-second rule. `ensure_issue` then renders and creates the issue (and can grant remediation) on stale, unapproved verification, contrary to D-07/BAT-04 and plan 09-05’s “freshness” requirement.

**Suggested fix:** Pass the current `AuthorityResult` into `record_publication_verification`/`validate_publication_verification`; enforce `verifier.name in authority.verification_sources` at claim time and completion; use `authority.verification_freshness_seconds`; and revalidate `verification_records.verified_at` and verifier against the current policy in `select_publication_evidence`, `render_publication_report`, and `_dispatch_snapshot_valid`. Add a test where policy freshness is 60s and the recorded result is 30m old, and another with an unapproved verifier name.

---

### 3. BLOCKER — `not_reproduced` leaves a claim permanently claimed and reports reason `verified`
`src/incedental/publication.py:697-699, 731-746`

```python
if not validation.valid or result.verdict != "reproduced":
    _abandon_claim(connection, claim_id)
    raise PublicationError(validation.reason_code)
```

`validate_publication_verification` returns `VerificationResult(True, "verified")` for `verdict == "not_reproduced"` (`authority.py:846-848`). In that case `validation.reason_code` is `"verified"`. Raising inside `with write_transaction` rolls back the in-transaction `_abandon_claim`; the `except` block only re-abandons codes in the explicit set, and `"verified"` is absent.

**Failure scenario:** Reproduction returns `expected="artifact resolves"`, `actual="artifact missing"`, `verdict="not_reproduced"`. `record_publication_verification` rolls back, raises `PublicationError("verified")`, and leaves `investigation_claims.status='claimed'`. Every subsequent `investigate_novel_issue` returns `in_progress` (`investigation_in_progress`) and the issue can never be verified or re-investigated.

**Suggested fix:** Treat `not_reproduced` as an explicit non-successful verdict with a fixed failure reason (e.g. `verification_negative`) in the abandon set, and do not rely on abandoning inside a transaction that is immediately rolled back. Keep negative findings in a retained state rather than permanently `claimed`.

---

### 4. MAJOR — Renewed grant or policy revision makes reusing the same linked issue fail with `publication_reuse_conflict`
`src/incedental/publication.py:949-995`

```python
action_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"incedental:{authority.issue_id}:{issue.url}"))
...
binding = hashlib.sha256(
    json.dumps(binding_document, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()
...
stored_action = connection.execute(
    "SELECT issue_id, repository, binding_digest FROM publication_actions WHERE action_id=?",
    (action_id,),
).fetchone()
if stored_action != (authority.issue_id, issue.repo, binding):
    raise PublicationError("publication_reuse_conflict")
```

`action_id` is a pure function of `(issue_id, issue.url)`, while `binding` includes `grant_id`, `grant_generation`, and `policy_revision`. `INSERT OR IGNORE` therefore leaves the first row intact; the later binding always mismatches.

**Failure scenario:** Issue `issue-1` is linked to `example-org/example-repo#5`. First `ensure-issue` under grant G1 succeeds (records reuse action A with binding B1). G1 is revoked/expired; operator registers grant G2. Second `ensure-issue` resolves authority (authorized), reads and verifies attribution, then `_record_reuse` computes B2, hits the existing action_id A with B1, and raises `publication_reuse_conflict`. The CLI returns blocked even though the issue and authority are valid. The same occurs after any `record-policy` new revision, since `issue_destinations.policy_revision` is updated (`authority.py:325-334`). The only reuse test uses one grant and never renews it.

**Suggested fix:** Make the reuse action ID include the grant/policy binding (e.g. hash issue, URL, policy revision, grant ID/generation), or update the single reuse action’s provenance rather than `INSERT OR IGNORE` + immutable binding. Handle the `publication_effects UNIQUE(issue_id, repository, issue_number)` constraint consistently so repeated verified reuse under renewed authority is idempotent. Add a renewal test that revokes G1, issues G2, and expects the same verified issue with `remediation_authorized: true`.

---

### 5. MAJOR — A prepared unsent action becomes permanently stuck when authority, policy, evidence, or inventory changes
`src/incedental/publication.py:1886-1889` and `src/incedental/intake_db.py:794-798`

```python
if publication_action_binding(material) != str(action[7]) or publication_action_binding(
    current_material
) != str(action[7]):
    return _result_pending(issue_id, authority, "action_binding_changed")
```

```sql
CREATE UNIQUE INDEX publication_actions_one_active_create
ON publication_actions (issue_id)
WHERE action_kind = 'create' AND state IN (
    'prepared', 'dispatching', 'pending_reconciliation'
)
```

There is no delete/abandon path for `prepared` actions (`grep` shows updates only to `dispatching`, `pending_reconciliation`, and `confirmed`). A prepared row occupies the partial unique index forever.

**Failure scenario:** `publish_novel_issue` inserts a `prepared` action (or crashes after preparation / `fault="after_prepare"`). Before dispatch, the grant expires or is revoked and renewed, or a new policy revision/public source changes `current_material`. Retry recomputes `current_material` with the new `grant_id`/policy, fails the digest check, returns `action_binding_changed`, and leaves the row `prepared`. Every later retry fails the same way, and a new create action cannot be inserted because the unique index still sees the `prepared` row. The issue can never be published, even after a valid renewal and fresh duplicate search. This violates D-12’s “prepared is provably unsent and resumable after revalidation.”

**Suggested fix:** Since `prepared` has no dispatch claim, allow rebinding it after full revalidation (update binding/material for the same issue and action), or add an explicit `abandoned`/`cancelled` state excluded from the partial unique index with an audited transition. Also return a distinct `next_action` for “prepared needs rebind/cancel” instead of `reconcile_publication`.

---

### 6. MAJOR — `_confirmed_result` performs a GitHub read even when the freshly resolved authority is revoked/expired
`src/incedental/publication.py:1533-1539`

```python
refreshed = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
attribution_status = "not_checked"
attribution_reason = refreshed.reason_code
if refreshed.repository is not None:
    try:
        linked = read_issue(refreshed.repository, int(row[0]))
```

The `read_issue` call is gated only on `refreshed.repository`, not on `refreshed.status == "authorized"`.

**Failure scenario:** During `ensure_issue` for a confirmed action, or during `create_issue`/`reconcile_create` (up to 30 seconds each), the operator revokes or the grant expires. `publish_novel_issue` calls `_confirmed_result` (line 1747 or 1961). Inside `_confirmed_result`, `resolve_authority` returns `blocked`/`task_grant_revoked` (or `task_grant_expired`), `refreshed.repository` is still populated, and `read_issue` contacts GitHub without a current task grant. The README claim at `README.md:288` (“Sealed state remains visible without current authority and never causes a remote read”) is contradicted. The property test `test_no_current_grant_means_no_github_contact` does not catch this because it revokes before entry, taking the `_local_confirmed_result` branch instead of the mid-flight path.

**Suggested fix:** Move the `read_issue` inside a guard requiring `refreshed.status == "authorized"` and return the sealed/local result otherwise. Also avoid reading attribution when authority was lost; report stored effect identity with `remediation_authorized: false`. Add a test that revokes the grant while the fake `gh` create/reconcile call is in progress and asserts no second GitHub call.

---

### 7. MAJOR — Production `ensure-issue` never applies configured `pii_patterns` to the exact outbound payload
`src/incedental/publication.py:1695, 1774, 1881` and `src/incedental/publication.py:1078-1086, 1111-1118`; `src/incedental/cli.py:125-129`

```python
def publish_novel_issue(..., profile_patterns: Sequence[str] = (), ...)
...
if scan_strings(post.subjects, profile_patterns):
```

`ensure_issue` calls `publish_novel_issue(...)` without `profile_patterns`, and the CLI `ensure-issue` parser has no `--config`/pattern source. Therefore the documented agent path always calls `scan_strings(post.subjects, ())` (only builtin rules).

**Failure scenario:** Operator profile sets `pii_patterns: ["ACME-PRIVATE-42"]`. A database/observation whose publishable text contains `ACME-PRIVATE-42` (for example logged without `--config`, or a publishable row changed after a prior check) is submitted through `incedental ensure-issue`. The exact payload containing the configured private value passes screening, is screen-bound into the prepared action, and is posted to GitHub. The test `test_installed_public_evidence_controls` (`tests/test_intake_acceptance.py:1422-1440`) calls the internal `_publish(..., patterns=('synthetic resolver',))` directly, so it passes while the actual installed CLI path is unscreened against profile patterns.

**Suggested fix:** Thread the operator profile’s `pii_patterns` into `ensure_issue`/`publish_novel_issue` on every production path (load from the configured profile or store approved patterns in policy), and add an installed-CLI test with a custom profile pattern proving `payload_screening_failed` and zero post/action rows.

---

### 8. MAJOR — Ordinary CLI can rewrite operator policy under an existing grant
`src/incedental/cli.py:822-827`; `src/incedental/authority.py:325-334`; `skills/incident-triage/SKILL.md:33`

```python
if args.command == "record-policy":
    return _run_record_policy(...)
```

```sql
INSERT INTO issue_destinations (...) ...
ON CONFLICT (issue_id, repository) DO UPDATE SET
    policy_revision = excluded.policy_revision,
```

The README/skill say policy and destination recording are operator-owned and ordinary agents must not perform it, but `record-policy` is available in the same ordinary CLI with no caller/operator separation, and it immediately repoints `issue_destinations.policy_revision` while existing grants remain valid. Plan 09-01 did request a local policy-recording route before the profile gate, so this may be an intentional trust choice; however the code/skill claim of operator ownership is not enforced.

**Failure scenario:** An agent with an issued grant for a legitimate immediate fix runs `incedental record-policy` with a new `rule_revision` for the same repository/issue, setting `ownership: "personal"`, `filing/remediation: true`, `attribution.exempt: true`, and `no_template_rule: true`. `resolve_authority` now uses the new revision with the still-valid grant; `ensure_issue` skips attribution and template requirements (or `_record_reuse` records the new revision) and authorizes remediation under policy the agent itself wrote.

**Suggested fix:** Either remove policy writes from the ordinary agent CLI or protect them with an operator-only mechanism distinct from agent-callable commands; alternatively require a new grant/policy binding after any policy revision and document that policy writes are trusted operator code. Tests should attempt policy mutation from the ordinary CLI and prove rejection or that existing grants are invalidated.

---

### 9. MINOR — `inspect_task_grant` reports future-dated grants as `active`
`src/incedental/authority.py:491-494`

```python
status = (
    "revoked" if row[7] is not None else "expired" if datetime.now(UTC) >= expires else "active"
)
```

`issued_at` is never checked. Registering a grant with `issued_at = tomorrow`, `expires_at = next week` returns `status == "active"` from `inspect_task_grant`, while `resolve_authority` returns `task_grant_not_current`. Operator tooling that trusts inspection will believe authority exists before it begins. **Fix:** compute `not_current` when `now < issued`, and test inspection of future/expired/revoked grants.

---

### 10. MINOR — Test suite contains controls that pass even if the claimed guard is removed
- `tests/test_publication.py:657-678` (`test_exact_binding_invalidates_each_material_mutation`) tests a hand-written 15-key baseline, not the actual `material`/`current_material` dictionaries built by `publish_novel_issue`. Keys such as `policy_validity`, `template_digest`, `template_fields`, `no_template_rule`, `attribution_fields`, `grant_issuer`, `grant_scope`, `grant_expiry`, `transport`, and `investigation_id` are not exercised; omitting them from the binding would still pass.
- `tests/test_publication.py:681-713` only counts POST calls after revocation; it does not assert zero remote reads, so the `_confirmed_result` bug in finding 6 passes.
- `tests/test_publication_properties.py:344-392` revokes/expires before `ensure_issue`/`publish_novel_issue`, always entering the local sealed branch; it does not cover authority loss between checks or during remote calls.
- `tests/test_authority.py:288-360` only tests the default approved verifier with a fresh timestamp; it does not test an unapproved verifier or policy freshness mismatch, so finding 2 passes.
- `tests/test_publication_cli.py` monkeypatches `publication.read_issue` for reuse tests rather than exercising the real subprocess path and grant gating around reads.

**Suggested fix:** add failing controls for mid-flight revoke/expiry, unapproved verifier and stale refresh, renewed-grant reuse, prepared rebind-after-drift, and installed-CLI profile-pattern screening.

---

## SUSPECTED

### 11. MINOR (SPECULATION) — `_repository` accepts path-like repository names used directly in `gh api` endpoints
`src/incedental/authority.py:17-18`

```python
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
```

Unlike `config.REPO_PATTERN` (`config.py:78-79`, which rejects `.`/`..` components), authority accepts values such as `../repo`, `owner/..`, or names starting with `-`. These are stored as canonical destinations and interpolated into `repos/{repo}/issues/...` and `--repo=github.com/{repo}`. I could not verify from source alone whether the pinned `gh`/GitHub client normalizes such a path to a different repository or merely fails; mark as suspected hardening gap. **Fix:** reuse `REPO_PATTERN` plus explicit rejection of `.`/`..` components and leading dashes in `authority._repository`.

### 12. MINOR (SPECULATION) — `record-policy` uncaught database errors can emit a traceback
`src/incedental/cli.py:335-422`

`_run_record_policy` catches only `AuthorityError`; `record_repository_policy` can raise `IntakeDatabaseError` or `sqlite3.Error`. This is not a direct data leak, but an unhandled traceback is less safe than the fixed-code contract expected for CLI routes. **Fix:** catch `(IntakeDatabaseError, sqlite3.Error)` and emit a fixed safe JSON error with validation/runtime exit code.

---

## COVERAGE

Read in full:
- `src/incedental/publication.py` (all 1961 lines), including `fold_duplicate_coverage`, `fold_current_publication`, `discover_duplicate_candidates`, `_production_duplicate_preflight`, `_load_investigation_scope`, `claim_novel_investigation`, `record_publication_verification`, `investigate_novel_issue`, `select_publication_evidence`, `_attribution_status`, `_record_reuse`, `ensure_issue`, `_parse_public_report`, `_validate_public_report_facts`, `render_publication_report`, `_dispatch_snapshot_valid`, `publish_novel_issue`, `_confirmed_result`, `_local_confirmed_result`, `_sealed_pending_result`.
- `src/incedental/authority.py` (all 861 lines): policy recording, grant register/inspect/revoke, `resolve_authority`, `validate_publication_verification`.
- `src/incedental/github.py` (all 532 lines): `prepare_create`, `create_issue`, `reconcile_create`, `list_repository_items`, `read_issue`, `read_pull_request`, `read`, `_run`.
- `src/incedental/intake_db.py` (all 878 lines): schema v1-v4, migration, `open_intake_db`, `open_readonly_intake_db`, `write_transaction`, constraints/indexes.
- `skills/incident-triage/SKILL.md` (all), `README.md` sections 170-340, `REVIEW/09-CONTEXT.md`, `REVIEW/REQUIREMENTS.md`.
- `REVIEW/09-01-PLAN.md` through `09-06-PLAN.md` via targeted reads/grep of must-haves, tasks, tests, and trust boundaries.

Read selectively:
- `src/incedental/cli.py`: parser command definitions, `_strict_json_object`, `_run_record_policy`, `_run_ensure_issue`, `_run_route_authority`, `main` dispatch.
- `src/incedental/pii.py`: `ScanSubject`, `_compile_rules`, `scan_strings`, `scan_input`.
- `src/incedental/config.py`: `REPO_PATTERN` and repository validation.
- Tests: `tests/test_publication.py` (lines 300-1070 targeted), `tests/test_publication_properties.py` (330-392), `tests/test_authority.py` (180-340), `tests/test_publication_cli.py` (120-300), `tests/test_intake_acceptance.py` (1370-1530 targeted).

No files were modified; no GitHub calls were made.
