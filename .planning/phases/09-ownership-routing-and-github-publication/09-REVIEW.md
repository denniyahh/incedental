---
phase: 09-ownership-routing-and-github-publication
reviewed: 2026-12-24T01:41:12Z
depth: deep
reviewed_head: 21fe114d08be903776b4059120a373e56aab2103
diff_base: 8d3df513f5580cff3914f615de21f42fe96c508a
scope_source: explicit-base-head
files_reviewed: 17
files_reviewed_list:
  - README.md
  - skills/incident-triage/SKILL.md
  - src/incedental/authority.py
  - src/incedental/cli.py
  - src/incedental/github.py
  - src/incedental/intake_db.py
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
findings:
  critical: 6
  warning: 2
  info: 0
  total: 8
  necessity: 1
status: issues_found
---

# Phase 09: Code Review Report

**Reviewed:** 2026-12-24T01:41:12Z
**Depth:** deep
**Files Reviewed:** 17
**Status:** issues_found

## Summary

Deep adversarial review of the exact committed range `8d3df513f5580cff3914f615de21f42fe96c508a..21fe114d08be903776b4059120a373e56aab2103` found six blockers and two warnings. The GSD evaluation-scope resolver was degraded (`no-task-commit-rows`), so this report uses the operator-supplied base/head and reviews every changed source, test, and operational-document file outside `.planning/`. No external reviewer lane was used.

The dominant risks are recovery and evidence integrity: the normal `ensure-issue` entry point cannot adopt a sealed remote effect after authority expires, publication does not prove that outbound `Affected`/`Expected`/`Actual` facts agree with the trusted verification record, and failed verification transitions are rolled back instead of becoming abandoned. Reuse auditing can also silently collide across two local issues that share one remote issue, attribution parsing can accept required fields from outside the configured section, and a closed issue with an applicable released-fix decision is misclassified.

Independent checks at the reviewed head:

- `.venv/bin/python -m pytest tests/test_authority.py tests/test_publication.py tests/test_publication_cli.py -q`: **63 passed**.
- `.venv/bin/ruff check` over the 15 changed Python files: **passed**.
- `.venv/bin/mypy --strict src/incedental`: **passed** across 21 source files.
- `tests/test_publication_properties.py` was **not run** because the base environment lacks Hypothesis; collection failed with `ModuleNotFoundError: hypothesis`.
- `git diff --check 8d3df51..21fe114`: **passed**.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: Normal `ensure-issue` blocks sealed recovery and confirmed effects after grant loss

**Classification:** BLOCKER
**File:** `src/incedental/publication.py:985-1029`
**Issue:** `ensure_issue` resolves current authority and returns immediately for an expired or revoked grant before it loads any existing create action. Even direct `publish_novel_issue` repeats the same ordering at lines 1532-1569: it checks `authority.status` before reconciling a `dispatching` or `pending_reconciliation` action. Therefore a POST that succeeded before its reply was lost can never be adopted once the grant expires, and even an already confirmed durable effect is hidden by the normal CLI. This contradicts the documented recovery order and leaves a possibly-created remote issue permanently detached from its local effect/link record unless the operator grants new send authority for an operation that must never send again.
**Fix:** Load the sealed create action before the send-authority gate. For `confirmed`, return `_confirmed_result`; for `dispatching`/`pending_reconciliation`, reconcile only the stored repository/operation marker and atomically adopt the effect without requiring new filing authority. Re-resolve authority afterward solely to set `remediation_authorized`. Keep current authority mandatory only for preparing or claiming a new send.

### CR-02: Outbound factual claims are never compared with trusted verification facts

**Classification:** BLOCKER
**File:** `src/incedental/publication.py:1174-1244`
**Issue:** `record_publication_verification` stores the trusted callback's `expected` and `actual` values in `verification_records` (lines 698-715), but `render_publication_report` only checks that public text contains non-empty `Affected`, `Steps`, `Expected`, and `Actual` fields. It never reads the stored verification rows or checks `Affected` against the verified coordinate. An explicitly publishable row can therefore claim a different version, expected result, or actual result from what the verifier reproduced and still be screened, sealed, and posted as “verified.” The README explicitly says those public facts must agree with trusted verification.
**Fix:** At verification completion, parse and validate each selected public report against the corresponding coordinate and `ReproductionResult`, then persist a canonical verified-report digest; or join the completed claim's `verification_records` during rendering and compare normalized `Affected`, `Expected`, and `Actual` values before constructing a `PublicReport`. Add failing controls for each mismatched field and for multi-coordinate reports.

### CR-03: Failed verification abandonment is rolled back with the error

**Classification:** BLOCKER
**File:** `src/incedental/publication.py:640-694`
**Issue:** On incomplete scope, changed sources, or invalid reproduction, the code calls `_abandon_claim` and immediately raises `PublicationError` inside `write_transaction`. The transaction manager rolls back on every `BaseException` (`src/incedental/intake_db.py:346-350`), undoing the `status='abandoned'` update. The claim remains `claimed`; the unique `(issue_id, material_generation)` constraint then makes every retry return `investigation_in_progress` for the unchanged evidence. The advertised state transition is therefore impossible and a validation failure can poison the issue indefinitely.
**Fix:** Commit the abandoned transition before surfacing the error. One safe pattern is to record a pending error code, exit the transaction normally after updating the claim, then raise outside the context. Add a regression that asserts the persisted status is `abandoned` and defines the operator-owned retry/reconciliation path.

### CR-04: Reusing one remote issue for two local issues silently loses the second audit record

**Classification:** BLOCKER
**File:** `src/incedental/publication.py:918-969`
**Issue:** Reuse `action_id` and `effect_id` are UUIDv5 values derived only from `issue.url`. The schema intentionally allows the same `(repository, issue_number)` to be linked to multiple local issue IDs (`src/incedental/intake_db.py:464-471`), so two local incidents can legitimately reuse the same canonical GitHub issue. The second call collides with the first action/effect IDs; both inserts use `INSERT OR IGNORE`, no stored row is verified, and `_record_reuse` returns success. `ensure_issue` then reports `outcome='reused'` and remediation authority although no action/effect was recorded for the second local issue.
**Fix:** Include the local `authority.issue_id` in both deterministic IDs (or use fresh IDs plus a local-issue uniqueness rule), replace blanket `OR IGNORE` with an exact-replay comparison, and fail on any conflicting stored identity. Add a two-local-issues/one-remote-issue regression that requires one confirmed action and effect per local issue.

### CR-05: Attribution fields outside the configured Markdown section can authorize remediation

**Classification:** BLOCKER
**File:** `src/incedental/publication.py:873-892`
**Issue:** `_attribution_status` starts at the configured heading but stops only at a later `### ` heading. If the configured section is `### Attribution`, a following `## Details` or `# Summary` does not end the scope, so matching `Introduced by`/`Commit` fields elsewhere in the issue body are treated as attribution. Duplicate keys are also silently last-wins. A remote issue that lacks the required fields in its Attribution section can therefore receive `attribution_status='verified'` and immediate remediation authority.
**Fix:** Parse Markdown heading levels and stop at the next heading whose level is less than or equal to the configured heading. Reject duplicate required keys and malformed section declarations. Add controls for `#`, `##`, and same-level boundaries plus duplicate keys.

### CR-06: Applicable released-fix policy is ignored when the candidate is a closed issue

**Classification:** BLOCKER
**File:** `src/incedental/publication.py:272-289`
**Issue:** `fold_current_publication` recognizes `fixed_coverage` for a merged pull request and, later, for all-fixed policy with no candidates. But `if issue_candidates` returns `closed_issue_requires_policy` before the general all-fixed branch. Consequently a closed issue plus a current, applicable sourced `fixed` decision with a fixed version/revision remains pending instead of being classified as released fix coverage. This is precisely the live-decision case that must distinguish closure from current policy.
**Fix:** Evaluate the all-coordinate applicable fixed policy before the generic closed-issue fallback, regardless of whether the supporting candidate is a closed issue or merged PR. Add closed-issue fixed-version and fixed-revision cases, including mixed/uncovered coordinates.

## Warnings

### WR-01: Installed-effect tests do not enforce the executable they claim to allow

**Classification:** WARNING
**File:** `tests/test_intake_acceptance.py:1326-1353`
**Issue:** `_installed_behavior` copies the fake `gh` to `root/gh` and configures the offline guard to allow that path, but sets `PATH` to `fake_gh`, so the OS actually executes `fake_gh/gh`. The guard compares `realpath('gh')` relative to the working directory and therefore approves `root/gh` without resolving the executable through `PATH`. The installed tests can pass while executing a different file from the one the guard attested, weakening the claimed child-execution boundary.
**Fix:** Put only `root` on `PATH` and execute the copied `root/gh`, or teach the guard to resolve bare program names with `shutil.which(..., path=env['PATH'])` and set `INCEDENTAL_TEST_ALLOWED_EXECUTABLE` to the exact resolved fake executable. Assert the fake records its own resolved path.

### WR-02: Generality without instantiation — `TrustedVerifier.preflight` is a public but ignored seam

**Classification:** WARNING
**Category:** necessity
**File:** `src/incedental/publication.py:151-156`
**Issue:** The `preflight` callback is accepted and test helpers construct it, but production code never reads or calls `verifier.preflight`; the only consumed member is `verifier.name`. Repository-wide caller inspection confirms there is no `.preflight` access. The production-owned inventory rule also makes this callback intentionally incapable of influencing the preflight. This is provable unused generality that misleadingly suggests callers can supply a preflight policy.
**Fix:** Remove the field and construct `TrustedVerifier` from its stable identity only. If a future diagnostic callback is genuinely required, introduce it with an explicit non-authoritative contract and a consuming call site at that time.

---

_Reviewed: 2026-12-24T01:41:12Z_
_Reviewer: Codex (gsd-code-reviewer)_
_Depth: deep_
