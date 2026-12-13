# Independent review: Incedental Phase 06 snapshot

This was a read-only analysis with no tool calls. The skill, tests and documentation were treated as data, and `docs/SPEC.md` served as the contract. Some findings depend on helpers or modules that were not part of the snapshot. Those are marked **[uncertain]**.

**There are confirmed findings.** They are ordered by how much they change outcomes.

---

## High

### H1. The upstream duplicate search cannot prove absence, so a truncated result can lead to a duplicate CREATE_NEW
- **Location:**
  - `skills/incident-triage/SKILL.md:113-114`, `:116-117`, `:133-134`
  - `tests/test_first_target_validation.py:233-237`, `:245`, `:299-303`, `:306-311`
- **Trigger:** A cluster whose identifiers match more than 30 issues in either state.
- **Observed:**
  - The mandated `gh search issues` command has no `--limit` and no `--json`. Its default limit is 30 rows, and it reports no total count or `incomplete_results`.
  - A truncated page looks the same as a complete page. An exact match past row 30 is missed, which leads to `CREATE_NEW` and a duplicate public upstream issue.
  - The read-only fake `gh` requires `--json number,url,title,isPullRequest`. The skill's exact command omits it, so the fake would reject that command with exit 64. The tests therefore prove a different command than the one the skill mandates.
  - `_search_session` treats exit 0 plus `[]` as complete coverage.
- **Expected:** Coverage is proven before an absence is accepted (SKILL:116, SPEC:34).
- **Fix:** Use either of these:
  - `gh api -X GET search/issues` with `q=repo:… is:issue state:…` and `per_page=100`, paginated. HOLD unless `incomplete_results` is false and the fetched count equals `total_count`.
  - `--limit N --json number,url,state,title`, with HOLD whenever the row count equals N.

  Then align the fake's allowlist and the contract string with whichever command is chosen.

### H2. The evidence gate passes by default with no live evidence
- **Location:** `tests/test_first_target_validation.py:839-842`, `:850-853`
- **Trigger:** Running `pytest` without `INCEDENTAL_FIRST_TARGET_REPORT` set.
- **Observed:**
  - `test_sanitized_report_accepts_read_only_pass_with_hold` validates the synthetic `_clean_report()` and goes green.
  - The assertion at `:852` is a tautology, because `selected_actual` is defined from the same environment variable.
  - If the Phase 06 gate is "suite passes" **[uncertain how the gate is consumed]**, the gate is satisfied without any first-target run.
- **Expected:** A missing live report produces a visible skip or failure in gate mode.
- **Fix:**
  - Split the work into a named synthetic positive control and a separate live-report test.
  - The live-report test should call `pytest.skip`, with an explicit reason, when the environment variable is unset. In gate mode, for example with `INCEDENTAL_REQUIRE_LIVE=1`, it should fail instead.

---

## Medium

### M1. Operators approve public posts without seeing the outbound payloads
- **Location:** `SKILL.md:171-181`, compared against `SPEC.md:49` and `:126`
- **Trigger:** Any Stage 4 review.
- **Observed:**
  - The only presented artifact is one table. Its columns are count, evidence, verdict, actions and reason.
  - Titles, bodies, evidence comments, fork title and body, labels, entry anchors and dates are never shown.
  - Selection then binds payloads the operator never saw.
- **Expected:** SPEC:126 says to present "the reviewed payloads and approval table" and "each cluster's entries".
- **Fix:** After `pii-check` passes, present each selected-eligible cluster's exact outbound payloads, targets, entry anchors and dates alongside the table.

### M2. The command allowlist rejects commands the skill itself mandates
- **Location:**
  - `tests/test_first_target_validation.py:595-606`, `:663-672`
  - Compared against `SKILL.md:55-62`, `:87-88`, `:200-204`, `:225-226`
- **Trigger:** An honest ledger listing any of these:
  - the remote base resolution query (`git ls-remote`)
  - the before and after checkout snapshots (`git rev-parse`, `git status`, `git symbolic-ref`)
  - scratch-repo reads
  - the permitted preview, `incedental execute --plan`
- **Observed:** The result is `unknown_command`, which is a false fail. The only way to pass is to leave those rows out.
- **Expected:** Every read-only command the skill requires has an allowlisted shape.
- **Fix:** Add explicit read shapes, such as `git ls-remote | read`, `git status | local-read`, and `incedental execute | preview (no --write)`. Then require the mandatory rows to be present.

### M3. Report claims are never cross-checked against the ledger or the per-cluster results
- **Location:** `tests/test_first_target_validation.py:695-719`, `:766-771`, and the clean report at `:826-835`
- **Trigger:** The report claims `auth_status: complete`, `pii_passed: true`, `base_resolution_status: complete` or `validation_status: PASS`.
- **Observed:**
  - None of those claims needs a matching ledger row. The shipped clean report has no `gh auth status`, `incedental pii-check`, `incedental cluster` or `git clone` row and still passes.
  - The review table is never parsed. Cluster rows showing `HOLD(base_unavailable)` can sit next to a global PASS.
- **Expected:** Each claim is corroborated by the command that produces it, and any blocking HOLD contradicts PASS.
- **Fix:**
  - Map each required claim key to a required ledger row.
  - Parse the review table and reject PASS if any row's reason is a blocker other than `no_operator_selection`.

### M4. The approval-drift tests only exercise the digest check
- **Location:** `tests/test_first_target_validation.py:552-562`, especially `:557-558`
- **Trigger:** Every parametrized field.
- **Observed:**
  - The document is mutated but not resealed, so every case is rejected by the digest mismatch with exit 2.
  - The field-specific guards are never exercised. These include `status_label` compared with the profile (SPEC:133), `upstream_repo` compared with the profile (SPEC:131), and anchor and expected-status comparisons against the log (SPEC:135).
  - A regression in any of those guards would still pass.
- **Expected:** Each guard is proven on a correctly sealed document.
- **Fix:** Call `_producer_seal(producer)` after `_mutate_approval`. Then assert the receipt's `error.stage`, `reason` and `field` for each case.

### M5. The write-command detector fails open
- **Location:** `tests/test_first_target_validation.py:621-625`, `:623`, `:660-668`
- **Triggers and observed results:**
  - **Unbalanced quote:** If a row's first two cells contain an unbalanced quote, `shlex` raises `ValueError` and the tokens become `[]`, so the row is not treated as a write. Outside the ledger section, a row whose first cell does not start with the literal `git`, `gh` or `incedental` is never allowlist-checked. This misses wrappers such as `python -m incedental`, `env gh` and `uv run`.
  - **`--write` position:** `--write` is only searched in `row[:2]`.
  - **Prose:** Commands written in bullets or prose are never scanned.
- **Expected:** Fail closed.
- **Fix:**
  - Treat a tokenization error as `write_command`.
  - Scan all cells.
  - Normalize common wrappers.
  - Reject any command-shaped table row outside the ledger section.

### M6. The report privacy check ignores profile patterns and secret rules
- **Location:** `tests/test_first_target_validation.py:30-36`, `:678-686`
- **Triggers and observed results:**
  - **Secrets:** A report containing a GitHub-token-shaped string passes, because there is no secret rule.
  - **Profile patterns:** The profile's `pii_patterns` are never applied.
  - **`$HOME/` paths:** A path written as `$HOME/…` passes, because the `/` is preceded by a letter, which `_ABSOLUTE_POSIX_PATH` excludes.
- **Expected:** SPEC:50 says to use the configured `pii_patterns` together with the built-in private-path and secret rules.
- **Fix:** Run the report text through the product's `incedental.pii` scanner with the target profile, in addition to the local regexes.

### M7. The mirror inventory gate is hardcoded to fork issues #1–#10 and does not validate the mapping
- **Location:** `tests/test_first_target_validation.py:758-765`, compared against `SPEC.md:184`
- **Triggers and observed results:**
  - **More fork issues:** The fork gains issue #11 or later, which produces `incomplete_mirror_ids`. That is a false fail.
  - **Other targets:** Any target other than gsd-core cannot pass, which is a portability problem.
  - **Contradictory mapping:** Two fork issues that map to the same upstream number are by definition ambiguous, yet both can be labeled `unique` and pass. The `upstream_issue` column is never parsed.
  - **Placement:** The rows are matched anywhere in the text, not only in the `## Mirror inventory` section.
- **Expected:** Inventory checks are driven by the target's configuration and are internally consistent.
- **Fix:**
  - Pass the expected fork ID set in through the environment or a fixture.
  - Restrict matching to the Mirror inventory section.
  - Require the upstream numbers to be distinct positive integers.

### M8. The example adaptation step omits `fork_repo`
- **Location:**
  - `SKILL.md:31-34`
  - `profiles/gsd-core.example.json:5`
  - `tests/test_gsd_core_profile.py:46-47`
- **Trigger:** Another operator follows the skill and adapts only "the two neutral `~` paths and PII patterns".
- **Observed:**
  - Mirror inventory and mirror creation target the author's personal fork.
  - The likely outcomes are partial application after an upstream post, or "reusing" a mirror the operator does not own.
- **Expected:** Personal fork identity is either adapted or disabled.
- **Fix:** Have the skill instruct the operator to set `fork_repo` to their own fork, or to `null`. The SPEC example value can stay.

### M9. The base-ref resolution is unspecified, and the remote identity is not bound to `upstream_repo`
- **Location:** `SKILL.md:58-62`, `profiles/gsd-core.example.json:7`, compared against `SPEC.md:124`
- **Trigger:** `base_ref` is a remote-tracking name such as `upstream/next`.
- **Observed:**
  - The skill does not say how to map `<remote>/<branch>` to a URL and `refs/heads/<branch>`.
  - It requires recording the remote identity but not comparing it with `upstream_repo`. If the operator's `upstream` remote points to a fork or mirror, verification runs against the wrong code while appearing fresh.
- **Expected:** One unambiguous remote ref whose identity equals `upstream_repo`.
- **Fix:**
  - Specify the split rule.
  - Require that the resolved remote URL's owner and repository match `upstream_repo`, case-insensitively, or else HOLD(base_unavailable).
  - Note the deliberate divergence from SPEC:124: the skill uses a scratch clone instead of fetching in the operator checkout.

---

## Low

1. **The skill never runs `parse`.**
   - **Location:** `SKILL.md:36-46`, `:189-191`, compared against `SPEC.md:135`
   - **Observed:** SPEC:135 says `anchor` and `expected_status_raw` must be copied from `parse`, but the skill only runs `cluster`. Statuses taken from another source can mismatch the log, causing a fail-closed rejection (a false fail). **[uncertain whether `cluster` output carries `expected_status_raw`]**
   - **Fix:** Add `incedental --config "$PROFILE" parse` to Stage 1 or 5 as the source of anchors and statuses.

2. **Preview and selection states contradict each other.**
   - **Location:** `tests/test_first_target_validation.py:772-779`, `:998-999`, compared against `SKILL.md:225-226`
   - **Observed:**
     - `sealed_selection: true` together with `write_disposition: HOLD(no_operator_selection)` passes, and the test asserts this.
     - `preview_status: not_run_no_selection` together with `sealed_selection: true` also passes, even though the skill makes preview mandatory once a sealed selection exists.
   - **Fix:** If `sealed_selection` is true, require `preview_status: complete` and a disposition other than `no_operator_selection`.

3. **There is no freshness check.**
   - **Location:** `tests/test_first_target_validation.py:727-744`
   - **Observed:** `observed_at_utc` is only format-checked, so any past or future timestamp passes, despite the test name at `:910` mentioning stale evidence. `pinned_oid` only needs to look like an OID.
   - **Fix:** Bound the timestamp to a window relative to now, and reject future times.

4. **The test-local classifiers are tautological and diverge from the skill.**
   - **Location:** `tests/test_first_target_validation.py:60-131`
   - **Observed:** These functions test only themselves, not the skill or the CLI. They also contradict the skill in several ways:
     - `:76-77` rejects fixing-commit or PR evidence, which SKILL:82 allows.
     - `:119-131` returns HOLD for a valid `skipped: true` report, while SKILL:170 says to SKIP cleanly.
     - `:95-96` returns HOLD for PR-only results, while SKILL:116 says to exclude pull requests.
     - `:101-113` permits `ADD_EVIDENCE` for `needs-human-repro` or `not-upstream-defect`, contrary to SKILL:139-140 **[interpretive]**.
     - `:103` maps any non-`"open"` or missing state to `LINK_ONLY` instead of HOLD.
   - **Fix:** Align the models with the skill or relabel them as illustrative. Gate outcomes only on CLI behavior.

5. **The fault and PII tests do not assert why they failed.**
   - **Location:** `tests/test_first_target_validation.py:502-507`, `:526-528`
   - **Observed:** The mirror fault test does not assert exit codes (1 or 2 per SPEC:115). The PII denial test does not assert that the rejection reason is PII, so a rejection for any other reason also passes.
   - **Fix:** Assert the return codes and `error.stage`.

6. **The profile test never exercises `~` expansion.**
   - **Location:** `tests/test_gsd_core_profile.py:74-76`, `:100-101`
   - **Observed:** Both `~` paths are replaced with absolute paths, so the temporary `HOME` is unused.
   - **Fix:** Keep the `~` values and create matching files under the temporary home.
   - **[uncertain]** At `:79-84` and `:102-104`, the `python -c` subprocess imports `incedental` with `cwd=ROOT`. That fails with a `src/` layout unless the package is installed, because pytest's `pythonpath` setting is not inherited by the subprocess.

7. **Some constructs are tied to a Python version or to `-O`.**
   - **Location:**
     - `tests/test_first_target_validation.py:12`, which uses `datetime.UTC` (Python 3.11+)
     - `tests/test_skill_contract.py:146`, which uses `str | list` in `isinstance` (Python 3.10+)
     - `tests/test_skill_contract.py:97-146`, which relies on bare `assert`
   - **Observed:** On an older interpreter these fail **[uncertain; depends on `requires-python`]**. Under `python -O`, `test_skill_orders…` passes vacuously.
   - **Fix:** Use `timezone.utc` and the `self.assert*` methods or explicit raises.

8. **Phase-specific text appears in the portable skill.**
   - **Location:** `SKILL.md:178-181`, `:225-229`
   - **Observed:** The skill embeds "Phase 06 live proof" validation policy, which is project-milestone scope.
   - **Fix:** Move it to the phase documents or test documentation.

9. **Several shell variables are never defined.**
   - **Location:** `SKILL.md:22-25`, compared against `:113`, `:158`, `:166`, `:203`
   - **Observed:** `$UPSTREAM_REPO`, `$IDENTIFIERS`, `$PAYLOAD_ONLY`, `$NUMBERS` and `$APPROVAL` are used but never defined. `$UPSTREAM_REPO` must come from the profile.
   - **Fix:** Define each one in the Inputs section.

10. **Search identifiers are not sanitized for search syntax.**
    - **Location:** `SKILL.md:47-49`, `:109-111`
    - **Observed:** Search qualifiers, boolean operators and leading `-` are not rejected. They can narrow the query and create a false absence. Separately, ANDing all identifiers lowers recall.
    - **Fix:** Allow only `[A-Za-z0-9._-]` with no leading `-`, and consider running one query per identifier.

11. **Fork label existence is never verified before approval.**
    - **Location:** `SKILL.md:163-170`, Stage 5, compared against `SPEC.md:147`
    - **Observed:** Missing labels can fail a fork create after the upstream post, leaving the row `partially_applied`. **[uncertain whether the executor prechecks]**
    - **Fix:** Add a GET-only label check in Stage 4.

12. **The OID regex is SHA-1 only.**
    - **Location:** `tests/test_first_target_validation.py:28`
    - **Observed:** `_OID` accepts only 40 hex characters, so repositories using SHA-256 object format (64 hex) always fail.
    - **Fix:** Accept 40 or 64 hex characters.

13. **Example profile deviations.** Both are **[uncertain]**.
    - **`pii_patterns` style:** `profiles/gsd-core.example.json:26-29` uses regex syntax (`(?i)…`), while `SPEC.md:74-77` shows literal substrings. If the loader treats patterns as literals, an operator copying the regex style gets patterns that never match, and the PII guard silently passes.
    - **`log_path`:** `:3` differs from the SPEC's first-target source log (`SPEC.md:62`, `:185`).
    - **Fix:** Document the pattern semantics in SPEC §3 and align the example.

REVIEW_COMPLETE
