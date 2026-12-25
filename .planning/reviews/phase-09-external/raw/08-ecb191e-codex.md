## CONFIRMED

### 1. BLOCKER — A policy change during rendering can produce a post authorized under different rules

**`src/incedental/publication.py:1679, 2223–2229, 2285–2294, 2315–2328, 2392–2405`**

```python
authority = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
```

```python
selection = select_publication_evidence(db_path, issue_id=issue_id)
report = render_publication_report(db_path, issue_id=issue_id, selection=selection)
```

```python
"labels": list(report.labels),
"policy_revision": authority.policy_revision,
```

The renderer independently resolves authority. Its result carries no identity identifying which policy produced the report. Both binding calculations combine the renderer's output with the outer invocation's policy.

**Failure scenario**

1. Policy A requires a pinned template and permits only `bug`.
2. Publication resolves A and selects completed evidence for A.
3. Another operator invocation activates policy B, which permits the standard layout and authorizes `urgent`.
4. Rendering resolves B and produces the standard layout with `urgent`.
5. The operator restores A before `_load_investigation_scope` runs.
6. The generation matches A again. Both binding calculations use the same B-rendered report with A's policy metadata.

The dispatch transaction checks A's metadata but never establishes that A authorized the rendered layout and labels. The final authority comparison also sees A. The resulting POST violates the current contribution policy.

The immutable policy records do not prevent this sequence. `authority.py:328–337` permits selecting an earlier recorded revision again.

**Suggested fix:** Pass the original resolved authority into rendering and return its identity with the rendered report. Require that identity, policy-specific labels, template requirements and attribution rules to match the dispatch snapshot. Add a deterministic A → B → A race test around rendering.

### 2. BLOCKER — A caller can substitute a different screening profile

**`src/incedental/cli.py:163–167, 470–475`**, **`src/incedental/publication.py:2307–2314, 2420–2425`**, **`src/incedental/config.py:450–461`**

```python
return load_profile(Path(config)).pii_patterns
```

```python
None if args.config is None else _optional_profile_patterns(args.config)
```

```python
screened = scan_strings(post.subjects, profile_patterns)
```

The CLI discards the profile identity and repository, retaining only its patterns. Neither the authority record nor the prepared binding identifies the required screening profile.

**Failure scenario:** The operator's profile for `example/project` prohibits `internal-customer-42`. A verified public report includes that string. An agent supplies another valid profile for `example/other` with an empty `pii_patterns` array. The built-in rules do not recognize that synthetic customer identifier. Both scans pass and publication uses the destination from the authority record.

This requires neither changing SQLite nor obtaining another grant. Requiring `--config` establishes that a profile was supplied, without establishing that it was the operator's profile for this action.

**Suggested fix:** Bind the operator-approved screening configuration or its canonical digest to repository policy. Validate the supplied profile against that binding and include it in prepared-action revalidation. Test substitution with two valid profiles whose screening outcomes differ.

### 3. MAJOR — Malformed policy validity values silently become effectively unlimited authority

**`src/incedental/cli.py:418–419`**, **`src/incedental/authority.py:198–202`**

```python
valid_from=cast(str | None, document.get("valid_from")),
valid_until=cast(str | None, document.get("valid_until")),
```

```python
valid_from_text, valid_from_time = _instant(valid_from or "1970-01-01T00:00:00Z", "valid_from")
valid_until_text, valid_until_time = _instant(
    valid_until or "9999-12-31T23:59:59Z", "valid_until"
)
```

`cast` performs no runtime validation. The fallback accepts every false-valued input.

**Failure scenario:** An otherwise valid policy document contains `"valid_until": false`, `"valid_until": 0`, or `"valid_until": ""` because its expiry was incorrectly serialized. Registration succeeds with an expiry in year 9999. A current task grant can then authorize a post under a policy whose supplied expiry was invalid.

This contradicts Plan 09-02's strict input and policy-validity requirements.

**Suggested fix:** Apply defaults exclusively to omitted fields. Reject explicitly supplied invalid types, empty timestamps and malformed intervals before opening the writer. Exercise each false-valued JSON type independently.

### 4. MAJOR — The verifier can start after its grant is revoked during preflight

**`src/incedental/publication.py:538–567, 596–602, 907–919`**

```python
coverage, disposition, scope = _production_duplicate_preflight(
    db_path, issue_id, authority.repository
)
if disposition.disposition != "novel":
    raise PublicationError(disposition.reason_code)
return authority, scope, coverage
```

```python
_authority, scope, _coverage = _trusted_investigation_preflight(db_path, issue_id)
```

```python
results = tuple(reproduce(scope))
```

The inventory adapter checks authority before a remote read. A successful empty listing returns without a subsequent authority check. The claim transaction checks generation alone, and the second preflight returns the authority captured before its inventory request.

**Failure scenario:** Start an eligible investigation. During the second inventory request, revoke the grant and return a complete empty inventory. The generation remains unchanged because grants are deliberately excluded. The callback runs after revocation. Completion subsequently refuses the proof, but the expensive reproduction has already occurred.

The README promises that ineligible work does not start the callable. Plan 09-04 also requires current eligibility inside the claim transaction.

**Suggested fix:** Resolve current remediation authority inside the claim transaction and again after the final inventory returns, immediately before invoking the callback. Recheck verifier approval and outstanding links/actions at that boundary. Add a test that revokes during the second listing and asserts zero callback invocations.

### 5. MAJOR — A valid completed investigation can become permanently unreachable after a policy rollback

**`src/incedental/publication.py:602–637, 948–955, 2296–2301`**

```python
WHERE issue_id=? AND material_generation=?
```

```python
WHERE issue_id=? AND status='completed'
ORDER BY completed_at DESC LIMIT 1
```

```python
or scope.generation != selection.generation
```

Claim reuse selects by current material generation. Evidence selection selects by completion time across every generation.

**Failure scenario**

1. Complete investigation A under policy revision A.
2. Activate revision B with the same verifier and freshness rules. Complete investigation B.
3. Restore revision A while both proofs remain fresh.
4. `investigate_novel_issue` finds A and returns `shared`.
5. `select_publication_evidence` selects the newer B record.
6. Publication rejects B with `verification_required`.

Repeating the prescribed investigation and publication workflow reproduces the same mismatch. The current proof exists but cannot be selected.

**Suggested fix:** Obtain the current material generation and select the completed claim matching that generation in a consistent read transaction. Add an A → B → A regression test with both proofs fresh.

### 6. MAJOR — Identical public recurrences trigger another investigation

**`src/incedental/publication.py:467–495`**, **`src/incedental/intake_store.py:1016, 1098–1100, 1215–1219`**

```python
{"observation_id": source.observation_id, "digest": source.text_digest}
```

```python
"sources": source_projection,
```

The generation incorporates every public observation ID. Plan 09-04 explicitly separates distinct public evidence from frozen source identities and excludes recurrence counts from material identity.

**Failure scenario:** Complete verification for a resolver failure on version `1.0.0`. Log another confirmed occurrence with a new submission key, identical coordinates and byte-identical `publishable_text`. Intake generates a new observation ID and attaches its public row to the same issue.

The generation changes, the existing completed claim no longer matches, and the next investigation starts the callback again. Each identical public recurrence can repeat the expensive work. It can also invalidate an investigation in progress.

**Suggested fix:** Derive the material generation from distinct coordinate-and-content-digest pairs. Preserve selected observation IDs separately as frozen provenance. Define how later identical occurrences inherit the existing finding without silently expanding its verified source set.

### 7. MAJOR — The dispatch binding omits mutable verification results and provenance

**`src/incedental/publication.py:721–736, 1637–1642, 2180–2208, 2315–2342`**, **`src/incedental/intake_db.py:756–769`**

```python
"SELECT verifier, verified_at FROM verification_records WHERE claim_id=?"
```

```python
"SELECT observation_id FROM verification_records WHERE claim_id=?"
```

```python
"investigation_id": selection.claim_id,
"investigation_generation": selection.generation,
"observation_ids": list(selection.observation_ids),
"text_digests": list(selection.text_digests),
```

Rendering checks expected and actual results. Dispatch subsequently checks verifier approval, freshness, claim status, observation IDs and public text. The binding omits verification IDs, run references, recorded results and verification timestamps. The schema provides no immutability constraint on those records.

**Failure scenario:** Use the existing final-search mutation fixture from `tests/test_publication_recovery.py:1570–1572`, replacing deletion with an update to the verified observation's `actual` value from `artifact remains missing` to `artifact is corrupt`. Leave the verifier, timestamp and observation ID unchanged.

The report has already passed fact validation. The transaction still accepts the proof, and the original report is dispatched despite disagreement with the recorded result.

This is a drift-detection failure under the same mutation model already exercised by the tests. It does not require treating arbitrary database access as an independent privilege escalation.

**Suggested fix:** Make verification records immutable and bind a canonical projection containing every material verification field required by Plan 09-05. Recompute that projection inside the dispatch transaction. Add independent mutations of each proof field.

### 8. MAJOR — Explicit linking accepts an unrelated issue through a partial diagnostic identifier

**`src/incedental/publication.py:209–218, 229–236, 1440–1455`**

```python
token for token in re.findall(r"[a-z0-9]+", identifier.casefold()) if len(token) >= 2
```

```python
return any(wanted and wanted <= words for wanted in map(_identifier_words, terms))
```

The same permissive predicate governs duplicate discovery and qualification of an explicitly named issue. It drops meaningful one-character components.

**Failure scenario:** Use the existing fixture's diagnostic code `E_MISSING`, component `resolver`, and target `example-lib`. Name an unrelated open issue titled `Missing documentation` with the required attribution.

`E_MISSING` becomes the singleton word set `{"missing"}`. The unrelated issue qualifies, the link is persisted, and remediation is authorized. Neither `resolver`, `example-lib`, nor the actual diagnostic code appears remotely.

This is distinct from the accepted explicit-linking decision. The new link validation itself accepts an issue that does not contain the recorded diagnostic identifier.

**Suggested fix:** Separate broad discovery matching from link qualification. Preserve short diagnostic-code segments and require an intact normalized identifier or appropriately corroborated evidence for linking. Use this example as a negative control alongside a genuine `E_MISSING` match.

### 9. MAJOR — The policy input size limit is applied after an unbounded file read

**`src/incedental/cli.py:310–333`**

```python
sys.stdin.buffer.read(64 * 1024 + 1)
if input_path in {None, "-"}
else Path(input_path).read_bytes()
```

```python
if len(raw) > 64 * 1024:
    raise AuthorityError("policy_input_too_large", field="input")
```

**Failure scenario:** Supply a multi-gigabyte file through `record-policy --input`. The process attempts to allocate and read the entire file before evaluating the 64 KiB limit. A nonterminating special file can prevent the check from being reached.

Separately, deeply nested JSON within the limit can raise `RecursionError`, which the adjacent exception handler omits.

**Suggested fix:** Use a bounded binary read for files and standard input, reject unsuitable file types, and translate excessive JSON nesting into a fixed validation error. The repository already has a capped read implementation in `config.py:390–403`.

### 10. MAJOR — The installed acceptance tests bypass the documented publication workflow

**`tests/test_intake_acceptance.py:1361–1424, 1426–1453, 1509–1547`**, **`tests/test_publication.py:322–393, 675–692`**

```python
"from test_publication import _filing_db,_post_calls,_screening_profile; "
```

```python
"case.mkdir(exist_ok=True); db=_filing_db(case); "
```

```python
initial_coverage=publication.fold_duplicate_coverage(()),
final_search=lambda _scope: final or publication.fold_duplicate_coverage(()),
```

The installed publication scenarios import checkout test helpers, construct synthetic database rows directly, and in some cases supply a synthetic duplicate result. The lifecycle test checks for a README delimiter and executes a separately maintained script.

**Failure scenario:** Break the production transition from an offline intake receipt to trusted verification, or change the README verifier example to an unapproved verifier. `_filing_db` still supplies its own rows and approved verifier, so the publication acceptance test can remain green.

There is already a concrete discrepancy. `README.md:275` uses `TrustedVerifier("operator-verifier")`, while `cli.py:421–423` defaults the policy to `["trusted-verifier"]`. The documented example requires an additional policy setting that the acceptance fixture does not exercise.

**Suggested fix:** Run one installed end-to-end scenario using the documented JSON, public `log` and `record-policy` commands, separate installed operator and verifier processes, the actual console executable, and fake GitHub. Assert the initial verification hold, successful publication, remediation result and recovery. Remove checkout test helpers from that acceptance path.

### 11. MINOR — The ambiguous-recovery test never supplies two matching markers

**`tests/test_publication.py:30–39, 1018–1025`**

```python
for rows in ([], [_issue(88), _issue(89)]):
```

```python
"body": "The parser drops a required field",
```

Both iterations exercise zero matching operation markers. Neither synthetic issue contains the prepared operation's marker.

**Failure scenario:** Change `github.py:465` to reject only an empty match list and adopt the first of multiple matching issues. This test still passes.

**Suggested fix:** Read the persisted operation ID and put its exact standalone marker into both issue bodies. Assert pending reconciliation, zero new POSTs, zero effects and zero links. Include exactly one matching issue as the positive control.

## SUSPECTED

### SPECULATION — Markdown attribution can remain invisible despite the new visibility filter

**`src/incedental/publication.py:1043–1048, 1058–1085`**

```python
prose = "\n".join(markdown_prose_lines(body))
shown = re.sub(r"<!--.*?(?:-->|\Z)", "|", prose, flags=re.DOTALL)
```

The filter removes comments, fenced code and indented lines. It does not establish that Markdown renders a line as visible prose.

A candidate counterexample is a multiline reference-definition title containing the required attribution:

```markdown
The resolver fails.

[unused]: https://example.invalid "internal
Attribution:
Introduced by: example-author
end"
```

The local predicate accepts the attribution lines. Whether GitHub's current renderer suppresses this exact construct was not independently verified under the snapshot-only restriction.

**Suggested fix:** Add rendered-Markdown fixtures for reference definitions and other non-prose contexts. Restrict qualifying attribution to a documented, conservatively parsed structure.

## COVERAGE

Read-only source review. No files modified, GitHub contacted, tests executed or operator databases opened. Confirmed findings are established by source inspection and control-flow tracing. Runtime reproduction remains unverified.

- **Review artifacts:** `REVIEW/phase-09.diff`, `REVIEW/fixes.diff` — change inventory, affected hunks and test additions. `09-CONTEXT.md`, `09-01-PLAN.md` through `09-06-PLAN.md`, and `REQUIREMENTS.md` — applicable decisions, implementation actions and acceptance requirements.
- **`src/incedental/publication.py`** — duplicate identification and inventory, policy folding, investigation scope and generation, claim acquisition and abandonment, verification recording and selection, attribution parsing, linking and reuse, `ensure_issue`, report rendering, checkbox validation, preparation, retirement, adoption, confirmed results, authority identity, dispatch validation and `publish_novel_issue`.
- **`src/incedental/authority.py`** — input validation, repository policy recording, grant registration, inspection and revocation, authority snapshot reads and folding, transaction-scoped resolution and verification validation.
- **`src/incedental/github.py`** — argument preparation, subprocess transport, identity parsing, inventory pagination, issue and PR reads, marker verification, creation and reconciliation.
- **`src/incedental/intake_db.py`** — schema capability sets, writer opening, transaction handling, schema identity, migration ladder and publication tables/indexes.
- **`src/incedental/cli.py`** — profile-pattern loading, strict policy JSON, policy registration, issue handoff, authority routing and command dispatch.
- **Supporting source, selected sections:** `config.py`, `pii.py`, `template.py`, `parser.py`, `execution_plan.py`, `intake_store.py`, `intake_match.py` — profile fields, screening rules, form choices, fence handling, marker matching, observation attachment and coordinate applicability.
- **Tests, selected fixtures and cases:** `test_publication.py`, `test_publication_recovery.py`, `test_publication_properties.py`, `test_publication_cli.py`, `test_intake_acceptance.py`, plus migration and authority test changes in the diff.
- **Documentation:** `README.md` immediate-fix workflow and `skills/incident-triage/SKILL.md` immediate personal fix instructions.

The review did not establish an independent double-POST path or a v1–v3 migration data-loss path. Those properties remain unverified dynamically.
