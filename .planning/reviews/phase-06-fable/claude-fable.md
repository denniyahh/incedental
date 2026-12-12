# Independent review: Incedental Phase 06 at 63a9d1b

**Result: not clean.** I found one probable high-severity behaviour defect in the duplicate search, a cluster of medium issues where the validator and the skill disagree or the tests cannot fail, and several low items.

Nothing was executed. Every finding is from reading the snapshot; "source-confirmed" means visible in the supplied text, and "hypothesis" means it depends on external tool behaviour or files I was not given. `parser.py`, `template.py`, `journal.py`, `models.py` and the `test_execute*` / `test_fork_mirrors` helpers were not in the snapshot.

## High

### H1. The duplicate search sends the qualifier and identifier as one argument, so an empty result may be a false "confirmed absence"
- **Where:** `skills/incident-triage/SKILL.md:132-133`. Pinned by `tests/test_skill_contract.py:116` and `tests/test_first_target_validation.py:252` and `:323`.
- **Behaviour (source-confirmed):** the query is the single argv element `"is:issue $IDENTIFIER"`.
- **Behaviour (hypothesis, from documented `gh search` semantics):** `gh` treats an argument containing whitespace as a quoted phrase, or as a qualifier with a quoted value `is:"issue cache"`. Either form matches nothing or the wrong thing. The command still exits 0 with a well-formed `[]`.
- **Why it matters:** that output passes every completeness check in Stage 3 (lines 136-147) and makes `CREATE_NEW` eligible (lines 157-158). After authorization this produces duplicate public issues, which is the outcome the phase exists to prevent.
- **Expected:** a lexical search for the identifier restricted to issues.
- **Minimal correction:** pass the identifier as its own argument, `-- "$IDENTIFIER"`. `gh search issues` already restricts to issues. Update the three test locations to match.
- **Test gap:** both tests assert the argv shape against a fake that returns canned rows, so they enforce the suspect shape and cannot detect this. Add a one-time live positive control to the first-target evidence: a search for a known existing issue must return it.

## Medium

### M1. An honest, skill-faithful run cannot produce a ledger the validator accepts
- **Where:** `tests/test_first_target_validation.py:705-730`, against `SKILL.md:70-77`, `:97`, `:168`, `:175-176`.
- **Behaviour (source-confirmed):**
  - `incedental render-template` is required, but the skill runs it only "for every eligible new issue".
  - `incedental check-fork-mirrors` is required, but the skill runs it only "when a fork is configured" and for known numbers. The `fork_repo: null` mode the skill offers at line 35 can never PASS.
  - `gh auth status` is required, but the skill never mentions it.
  - The allowlist has no row for reading the remote URL (lines 72-73 require the identity check) or for proving a fix is an ancestor of the pinned OID (line 97). Honest rows for these fail as `unknown_command`.
- **Expected:** the ledger grammar and the skill describe the same command set, with conditional steps conditional in both.
- **Minimal correction:** add the auth check and a report section to the skill; add read-only rows such as `git remote get-url` and `git merge-base`/`git log` to the allowlist; make the render and mirror rows conditional on a reported key.
- **Scope note:** requiring exactly fork issues 1–10 as `unique` (lines 804-822) follows SPEC §6 and I treat it as intentional target scope. It will reject any inventory once an eleventh fork issue exists.

### M2. The preview-complete path cannot be validated in live-report mode, and its vocabulary is absent from the skill
- **Where:** `tests/test_first_target_validation.py:1213-1239`, `:921-936`; `SKILL.md:209-212`, `:258-262`.
- **Behaviour (source-confirmed):** with `INCEDENTAL_FIRST_TARGET_REPORT` set, `test_live_command_ledger_and_preview_claims_fail_closed` rewrites `preview_status: not_run_no_selection`. On a valid report that already says `complete`, the replace is a no-op and the first `unbound_preview` assertion fails. The suite therefore only accepts the no-selection shape.
- **Behaviour (source-confirmed):** `HOLD(write_authorization_pending)`, `not_run_no_selection`, and every report key exist only in the test. The skill defines `HOLD(no_operator_selection)` and no report format.
- **Expected:** both shapes validate, and the skill names the dispositions and report keys the oracle demands.
- **Minimal correction:** branch that test on the report's current `preview_status`. Add a short "Sanitized report" section to the skill listing keys and the two dispositions.
- **Related, low:** line 259 calls preview "optional" without a selection, but there is nothing to seal. The loader accepts `clusters: []` (`execution_plan.py:233-235`) and `execute_plan` then returns `pii_passed: true` vacuously (`executor.py:878`). The skill should say preview is not run without a selection and that an empty selection is never sealed.

### M3. The approval-drift test exercises one check five times
- **Where:** `tests/test_first_target_validation.py:641-671`.
- **Behaviour (source-confirmed):** every parametrization mutates the document without resealing and asserts the digest-mismatch message. The profile, status-label, anchor and expected-status comparisons (`execution_plan.py:215-223`, executor preflight) are never reached, and only the `--write` form is run.
- **Expected:** each bound field has a test that fails if its own check regresses.
- **Minimal correction:** reseal after mutation with `_producer_seal` and assert the field-specific rejection for repository, status label, anchor and expected status. Keep one unsealed case for the digest.
- **Caveat:** `test_execute*.py` may already cover these; I could not see them.

### M4. The freshness, search and mirror "controls" test functions defined in the test file
- **Where:** `tests/test_first_target_validation.py:65-143`, used at `:197-231` and `:429-531`; fake `gh` at `:234-263`, used at `:349-375`.
- **Behaviour (source-confirmed):** `_classify_freshness`, `_classify_search`, `_classify_mirror` and `_search_session` are test-local models. No skill text or runtime code is under test, so a regression in the skill's mapping cannot fail them. `test_read_allowlist_rejects_write_or_incomplete_shapes` tests the fake's own allowlist. `test_pinned_oid_survives_checkout_drift` (lines 176-194) tests git.
- **The model also diverges from the skill:**
  - PR-only results HOLD at lines 100-101, while the skill says "Exclude pull requests" (line 137), which reads as absence.
  - Lines 117-118 emit `material_evidence_unavailable`, which the skill does not define.
  - A closed-state search returning `state: open` rows is accepted as READY (the fake serves one file for both states).
- **Minimal correction:** drive the models from the tables or markers in `SKILL.md`, or relabel these as a specification model and stop counting them as regression coverage. Align the PR-only rule one way or the other.

### M5. Several skill safety rules can be deleted with the contract tests still green
- **Where:** `tests/test_skill_contract.py:29-37`, `:38-87`, `:130-133`.
- **Behaviour (source-confirmed):**
  - The preview command string (line 35) is a prefix of the write command (line 36). Deleting the preview block at `SKILL.md:235-237` still passes.
  - There is no guard for "Never fetch, checkout, reset…" (`SKILL.md:79-80`) or the post-worker snapshot and `HOLD(operator_checkout_changed)` (`:102-104`).
  - There is no guard for the identifier regex and reserved words (`:125-126`), "do not infer an empty log" (`:54-55`), or "Never issue direct `gh issue create`…" (`:253`).
  - There is no guard for "Silence, a read-only request… is not selection" and "Unselected rows are absent" (`:210-211`).
  - `HOLD(no_operator_selection)` is checked by presence only, though it appears twice.
  - `test_prompt_like_incident_text_never_enters_bounded_inputs` (lines 209-219) asserts the absence of a string the test itself invented.
- **Minimal correction:** add those sentences to `GUARDS`. Assert the preview command as a full line, `(?m)^\s*incedental … --plan "\$APPROVAL"$`, positioned before the write line.

### M6. The "portable" skill delegates its approval contract to a file outside the skill directory
- **Where:** `SKILL.md:216-218`.
- **Behaviour (source-confirmed):** Stage 5 defers to `docs/SPEC.md`. SPEC §5 says the skill is installed or symlinked into `~/.agents/skills/`, where that path does not resolve. The skill itself omits the `Upstream: {upstream_url}` line, the `Incident dates:` line, fork label formation, the `target_status_template` literal and the non-empty evidence rule.
- **Runtime effect (hypothesis):** malformed approvals that the loader rejects. This fails closed but blocks the run.
- **Minimal correction:** inline the handful of missing rules, or ship the contract beside `SKILL.md` and reference it relatively.

### M7. The git control test can write to the developer's real repository
- **Where:** `tests/test_first_target_validation.py:146-158`.
- **Behaviour (source-confirmed):** `_isolated_git_env` copies `os.environ` without removing `GIT_DIR`, `GIT_WORK_TREE` or `GIT_INDEX_FILE`.
- **Hypothesis:** when pytest runs from a git hook that exports these, `git -C repo init/config/add/commit` acts on the outer repository.
- **Minimal correction:** drop every `GIT_*` key before adding the isolation variables.

## Low

### L1. What an accepted report actually proves
- **Where:** `tests/test_first_target_validation.py:774-937`.
- **Behaviour (source-confirmed):** an accepted report proves internal consistency of self-reported claims and no observed action.
  - Ledger rows are a set (line 783), so one `state=open` row stands for any number of identifiers and clusters.
  - Only table rows are inspected, so a write recorded in prose or a list passes.
  - Preservation pairs only need to be equal (lines 905-917); `unknown` on both sides passes.
  - `observed_at_utc` has no lower bound (lines 895-901), although the test names say "stale" and "current".
  - `preview_receipt: present` is accepted without `dry_run`, outcomes or `pii_passed` content.
  - `pii_passed` is required even when no receipt exists; the name belongs to `execute`.
  - Profile patterns are skipped silently when `INCEDENTAL_FIRST_TARGET_PROFILE` is unset (lines 1020-1021), unlike the revision variable.
  - Line 1019 is a tautology, and the test never asserts the HOLD disposition its name claims.
- **Minimal correction:** validate value shapes (digits, 64-hex), add a maximum age, require the profile variable with a live report, and require receipt fields when preview is complete.

### L2. `test_preview_runs_normal_entry_points_without_mutation` skips half the path
- **Where:** `tests/test_first_target_validation.py:571-593`.
- **Behaviour (source-confirmed):** `parse` and `render-template` are not run, although the ledger requires both. The receipt's `pii_passed`, `safe_url` and fork dispositions are not asserted, though `SKILL.md:239-240` tells the operator to require them.
- **Minimal correction:** add the two calls and three assertions.

### L3. Cross-platform
- **`tests/test_gsd_core_profile.py:93` and `:121`:** the relative `issue_template` is compared as `str`. On Windows it renders with backslashes and fails, even though the test sets `USERPROFILE` for Windows. Use `.as_posix()`.
- **`tests/test_first_target_validation.py:266-293`:** the fake `gh` is a shebang script executed directly, with no skip marker for non-POSIX.
- **`SKILL.md:50-51`:** the blocks are POSIX shell. Hypothesis: under Windows PowerShell 5.1, `>` writes UTF-16 and yields "malformed output". State the shell requirement.
- **`SKILL.md:41`:** `pii-check` parses strictly only for a `.json` suffix (`pii.py:202-205`). Require that suffix for `PAYLOAD_ONLY`.

### L4. Default-profile behaviour
- **`SKILL.md:33-34` with `profiles/gsd-core.example.json:26-29`:** if the operator leaves the placeholder patterns, screening silently falls back to built-ins only. Add a Stage 1 hold when `pii_patterns` still equals the example values.
- **`SKILL.md:168-172`:** `render-template` reads the template from the operator's working tree, not the pinned OID that Stage 2 establishes. The fallback notice goes to stderr with exit 0 (`cli.py:141-146`) and the skill does not inspect it. Tell the operator to check the fallback indicator and compare against the pinned revision.
- **Intentional:** the neutral paths differing from SPEC §3 and the exact-value pinning in `_policy_problems` are example hygiene.

### L5. Skill wording inconsistencies (all source-confirmed)
- **Line 3:** "one explicit approval gate" contradicts the two gates at lines 209 and 245.
- **Lines 59 and 92:** the skill assigns a new "stable local ID" (`cluster-01`) although `cluster` already emits a stable `cluster_id` (`cluster.py:209`). Reuse it.
- **Line 92:** the worker example hard-codes `open-gsd/gsd-core`; line 88 says to replace only the OID.
- **Line 186:** "Record `pending_upstream_identity`" names a receipt value. Written into an approval it is rejected as an unknown field. Say "expect".
- **Lines 182-183:** a number in `missing` (confirmed absence, mapping to `ENSURE_MIRROR`) is not mentioned.
- **Lines 239-240:** the receipt checks omit `dry_run: true` and the absence of `error`.
- **Lines 39 and 12-13:** no entry point prints `upstream_repo`, yet the skill forbids another parser. State that reading the profile JSON field directly is allowed.
- **SPEC §5 Stage 2:** says to fetch in `local_checkout`; the skill forbids it. The skill's version looks deliberate, so update the spec.

## Verified sound on the traced path
- Open and closed searches both use the bounded structured form, and saturation at 100 is held (the 99/100 boundary is tested).
- Scan, inspect and select are ordered and asserted (`test_skill_contract.py:154-158`).
- Unselected rows are excluded and write authorization is separate.
- `check-fork-mirrors` failures never become absence (`cli.py:168-170`, tested at lines 596-615).
- The executor's PII rejection does not echo content.
- The example profile loads under the current validator.

REVIEW_COMPLETE
