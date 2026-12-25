## CONFIRMED

### 1. BLOCKER — An operator-dismissed issue can still authorize remediation

**`src/incedental/publication.py:339–341, 1479–1494, 1580–1590`**

Discovery respects dismissals:

```python
if item.number not in dismissed and _candidate_matches(item, terms)
```

Explicit linking independently checks:

```python
if not _candidate_matches(issue, identifiers):
    return _blocked(
        issue_id,
        "issue_does_not_match",
```

It subsequently returns:

```python
outcome="reused",
remediation_authorized=True,
```

**Failure scenario**

1. Local `issue-1` has diagnostic code `E_MISSING` and a current grant.
2. Upstream issue #55 mentions `E_MISSING` and contains the required attribution, but concerns another problem.
3. The operator calls `dismiss_duplicate_match(..., number=55, reason="different-failure")`.
4. The agent runs `incedental link-issue issue-1 --number 55 --db "$DB"`.

The command accepts #55, persists the link, and authorizes remediation. Subsequent `ensure-issue` calls reuse it. The operator's durable determination that these are different problems has been bypassed entirely through the agent CLI.

There is also a concurrent variant. The operator can dismiss #55 while `_reuse_issue` is reading it. `_record_reuse` checks authority inside its transaction but never checks the dismissal.

**Suggested fix:** Reject dismissed identities before linking and recheck inside `_record_reuse`'s write transaction. Prevent dismissal of an already-linked identity unless an explicit operator resolution workflow handles that conflict. Test both operation orders and dismissal during the remote read.

### 2. BLOCKER — Policy revocation does not protect grants inherited from earlier schema-4 stores

**`src/incedental/intake_db.py:714–728, 915–922`**  
**`src/incedental/authority.py:357–358, 778–786, 955–960`**

The grant schema contains no policy revision:

```python
grant_id TEXT PRIMARY KEY,
issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
repository TEXT NOT NULL,
action TEXT NOT NULL CHECK (action = 'immediate_remediation'),
```

The new revocation only runs on a subsequently observed change:

```python
if destinations and str(destinations[0][1]) != revision:
    _revoke_for_policy_change(connection, local_issue, canonical, recorded_at)
```

Migration creates missing tables without invalidating existing grants:

```python
for table, statement in _V4_LATE_TABLES.items():
    if table in tables:
        continue
    statement_number += 1
    connection.execute(statement)
```

Resolution accepts any temporally current, unrevoked grant for the matching issue, repository and action.

**Failure scenario**

Using the implementation immediately preceding `latest.diff`:

1. Record revision A with mandatory attribution and issue grant G.
2. Change the issue to revision B with `attribution_exempt=True`. The preceding implementation leaves G active.
3. Upgrade to the reviewed implementation.
4. Run `link-issue` against an open matching issue with no attribution.

Opening the old store adds the late tables. G survives and authorizes reuse under B. The missing screening pin prevents a new POST but does nothing to prevent this remediation handoff.

Replaying B through the updated `record-policy` also leaves G untouched.

**Suggested fix:** Persist the issuing policy revision with every grant and require equality during resolution. Introduce an auditable migration that invalidates legacy grants whose issuing revision cannot be established. Do not backfill their revision from the *current* destination, since that assumes the very fact being verified.

Add an upgrade fixture containing a populated pre-change schema-4 store with a policy change and an outstanding grant.

### 3. BLOCKER — A policy change can win the race immediately before grant registration

**`src/incedental/authority.py:497–507, 522–530, 581–588`**

The registrar accepts an issue and repository but no expected policy revision:

```python
destinations = connection.execute(
    "SELECT repository FROM issue_destinations WHERE issue_id = ? ORDER BY repository",
    (local_issue,),
).fetchall()
```

It then inserts the grant using only that scope:

```python
INSERT INTO task_grants (
    grant_id, issue_id, repository, action, issuer, task_ref,
    issued_at, expires_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
```

**Failure scenario**

1. The operator reviews revision A, which requires attribution and pins a restrictive screening profile.
2. Before the operator's registrar call acquires its write transaction, an agent records revision B for the same repository, with attribution exempt and a weaker screening profile.
3. B's revocation transaction finds no outstanding grant.
4. The operator's already-prepared registration request commits successfully.
5. An agent consumes that grant under B.

No grant survives a revision change in SQLite's serialization order. Nevertheless, the operator has authorized a different policy from the one reviewed. This defeats the stated reason that leaving `record-policy` in the agent CLI is safe.

**Suggested fix:** Require the trusted registrar to supply the reviewed policy revision or immutable policy fingerprint. Compare it with the destination inside the same `BEGIN IMMEDIATE` transaction that issues the grant, reject drift, and persist the binding. Include this binding in exact issuance replay checks.

The current sequential property test at `tests/test_publication_properties.py:712–753` cannot detect this ordering.

### 4. MAJOR — Contradictory attribution policy silently disables mandatory attribution

**`src/incedental/authority.py:208–215`**  
**`src/incedental/publication.py:1090–1092`**

Policy validation permits both an exemption and mandatory fields:

```python
if not attribution_exempt and (section is None or not normalized_fields):
    _fail("attribution_required", "attribution_fields")
```

Remote verification then short-circuits:

```python
if authority.attribution_exempt:
    return "exempt"
```

**Failure scenario**

Submit this attribution object in an otherwise valid policy:

```json
{
  "section": "## Attribution",
  "fields": {
    "Introduced by": "example-author",
    "Missed safeguard": "regression test"
  },
  "exempt": true
}
```

Issue a current grant and explicitly link a matching open issue with an empty body.

The result authorizes remediation with `attribution_status="exempt"`, ignoring every supplied requirement. Plans 09-01 and 09-02 require contradictory rules to block.

The latest test actually constructs this contradictory configuration in `tests/test_publication_recovery.py:1966` through `_record_revision`, whose defaults retain the section and fields.

**Suggested fix:** Require mutually exclusive policy representations. An exemption must have no section and no mandatory fields. A non-exemption must have both. Reject contradictions during registration and fail closed when resolving previously stored contradictory policies.

### 5. MAJOR — Attribution can be sourced from a different Markdown section

**`src/incedental/publication.py:1102–1111`**

```python
heading = re.fullmatch(r"(#{1,6})\s+.+", line.strip())
if heading is not None and (
    configured_level is None or len(heading[1]) <= configured_level
):
    break
scoped.append(line.strip())
```

Only ATX headings terminate the attribution section.

**Failure scenario**

The policy requires `## Attribution` and `Introduced by: example-author`. A matching open issue contains:

```markdown
## Attribution

Unknown.

Unrelated example
-----------------

Introduced by: example-author
```

`Unrelated example` is a level-two Setext heading. The required field belongs to that subsequent section. The implementation continues accumulating lines through it and returns `verified`.

The agent receives remediation authority despite the actual attribution section containing no required evidence.

`tests/test_publication_recovery.py:1658–1680` covers comments, fenced code and indented code, but misses this section-boundary case.

**Suggested fix:** Recognize Setext headings when determining section boundaries or restrict accepted attribution blocks to a conservative, explicitly bounded grammar. Add a failing control with the same field moved above the Setext heading.

### 6. MAJOR — Verification accepts a reproduction whose expected and actual outcomes are identical after normalization

**`src/incedental/authority.py:1045–1048`**  
**`src/incedental/publication.py:1676–1681`**

Verification compares raw strings:

```python
if not isinstance(expected, str) or not isinstance(actual, str) or expected == actual:
    return VerificationResult(False, "reproduction_not_distinct")
```

Publication compares stripped strings:

```python
expected = {str(row[3]).strip() for row in represented}
actual = {str(row[4]).strip() for row in represented}
```

**Failure scenario**

A trusted verifier returns:

```python
expected = "artifact resolves"
actual = "artifact resolves\n"
verdict = "reproduced"
```

The explicit public evidence contains:

```text
Expected: artifact resolves
Actual: artifact resolves
```

The verifier accepts the strings as distinct. The renderer strips both, matches both public fields, and allows publication. The resulting issue contains no demonstrated difference between expected and observed behavior.

This requires no unauthorized database manipulation or forged verifier identity. A verifier capturing an ordinary trailing newline is sufficient.

**Suggested fix:** Define one canonical representation for expected and actual outcomes. Require nonempty, distinct canonical values during validation and use the same representation during rendering. Add generated cases varying whitespace, line endings and empty values.

### 7. MAJOR — Policy input and CLI output bypass the promised privacy screening

**`src/incedental/cli.py:407–438, 452–459`**  
**`src/incedental/authority.py:91–101, 206–207`**

`record-policy` loads the profile solely to compute its digest:

```python
screening_digest=(
    None if config is None else patterns_digest(load_profile(Path(config)).pii_patterns)
),
```

Policy text validation checks length and control characters. The CLI then echoes the revision:

```python
"policy_revision": result.policy_revision,
```

**Failure scenario**

Use a valid profile containing:

```json
{"pii_patterns": ["PRIVATE-CANARY-921"]}
```

Supply `rule_revision="PRIVATE-CANARY-921"` in an otherwise valid policy document.

The command stores the forbidden string and prints it in the success JSON. A private home-directory path used as the revision likewise passes `_safe_text`.

The screening pin protects subsequent publication subjects, but does not satisfy Plan 09-02's separate requirement to screen policy JSON before opening a writer.

There is a similar output problem at `publication.py:72–76`, where grant issuer and task reference are returned verbatim.

**Suggested fix:** Screen applicable policy metadata before mutation, reject sensitive values using fixed errors, and limit returned provenance to safe identifiers. Treat local template paths separately so legitimate private filesystem references remain local. Add tests asserting that a synthetic forbidden string appears in neither output stream and that the rejected policy creates no rows.

### 8. MINOR — The binding property test can pass with broken dispatch enforcement

**`tests/test_publication_properties.py:667–680`**

```python
field = sorted(material)[index % len(material)]
value = material[field]
material[field] = [*value, suffix] if isinstance(value, list) else [value, suffix]

assert publication_module.publication_action_binding(material) != digest
```

The corresponding example at `tests/test_publication.py:746–748` has the same limitation.

**Failure scenario**

Remove the current-material comparison from `publication.py:2479–2481`, leaving the stored-material digest check intact.

Both named binding tests still pass. Neither resumes a prepared action after changing an authoritative input. They establish that changing serialized data changes its digest, without establishing that dispatch consumes and enforces that digest.

The latest screening property at `tests/test_publication_properties.py:767–777` also rewrites a pin directly under an existing revision, bypassing the production immutability and grant-revocation behavior.

**Suggested fix:** Generate valid changes in authoritative state, resume through `ensure_issue`, and assert zero POSTs, the expected retirement or hold, and preserved audit evidence. Include a mutation control that removes the dispatch comparison and confirm the property fails. Exercise policy changes through the production registrar separately from database-corruption tests.

## SUSPECTED

### 9. MAJOR — SPECULATION — Repository transfer or rename may redirect a create outside the configured destination

**`src/incedental/github.py:212–225, 479–482`**

```python
fields = [("repo", f"github.com/{repo}"), ("title", title)]
```

```python
url = _run(post.argv, post.body).rstrip("\r\n")
if hold() is not None:
    raise GitHubError("receipt_read_held")
return reconcile_create(repo, operation_id, url)
```

The code establishes destination identity through repository names and returned URLs. It does not pin an immutable repository ID.

**Potential failure scenario:** A repository is transferred after the final inventory read. If the installed `gh issue create` resolves the old repository name through a redirect, the screened payload could reach the new owner. Receipt validation would reject the resulting URL only after disclosure.

I could not establish the installed `gh` redirect behavior from this snapshot, so this remains speculative.

**Suggested fix:** Verify transport behavior against a controlled redirect fixture. If redirects are followed, bind the policy to an immutable repository identity and use a creation transport that can enforce that identity.

## COVERAGE

**Review method:** Static, read-only source inspection and control-flow tracing. No files modified, no GitHub contact, no test execution. The confirmed findings are established from source. Their runtime reproductions remain unexecuted.

| File | Functions or sections inspected |
|---|---|
| `REVIEW/latest.diff` | Policy revocation, screening pins, dismissal handling, migration additions, documentation and test changes |
| `REVIEW/phase-09.diff` | Changed-file inventory, implementation hunks and selected documentation/test changes, cross-checked against post-change files |
| `REVIEW/09-CONTEXT.md` | D-01 through D-14 |
| `REVIEW/09-01-PLAN.md` through `09-06-PLAN.md` | Implementation actions, authority boundaries, migration, duplicate handling, verification, publication, recovery and acceptance predicates |
| `REVIEW/REQUIREMENTS.md` | OWN-01–04, DUP-04, BAT-04 |
| `src/incedental/authority.py` | Policy validation and recording, `_revoke_for_policy_change`, `dismiss_duplicate_match`, grant registration/inspection/revocation, `_read_authority`, `_fold_authority`, both authority resolvers, verification validation |
| `src/incedental/publication.py` | Duplicate matching and folding, production preflight, scope generation, investigation claims and completion, evidence selection, attribution, explicit linking, reuse recording, report rendering, binding, retirement, adoption, confirmed and pending results, dispatch validation, `publish_novel_issue` |
| `src/incedental/github.py` | Identity parsing, argument preparation, subprocess execution, paginated reads, issue and PR parsing, inventory, marker reconciliation, creation and receipt checking |
| `src/incedental/intake_db.py` | Private path handling, connection initialization, transaction handling, schema capabilities, schema-4 definitions, late tables, migration ladder |
| `src/incedental/pii.py` | Built-in rules, JSON subjects, pattern compilation, scanning, finding limits, `patterns_digest` |
| `src/incedental/cli.py` | Profile loading, strict policy JSON, policy recording, issue handoff, authority routing and command dispatch |
| `src/incedental/parser.py` | Fence detection and `markdown_prose_lines` |
| `src/incedental/template.py` | Template path handling, fallback, `render_template`, `template_output` |
| `src/incedental/config.py` | Relevant profile and repository field definitions |
| `src/incedental/execution_plan.py` | `has_operation_marker` |
| `src/incedental/intake_store.py` | Issue identity generation and link lookup references |
| `README.md`, `skills/incident-triage/SKILL.md` | Immediate-fix handoff, trust boundary, grant lifecycle, policy pins, dismissals, verification and recovery instructions |
| `tests/test_authority.py`, `tests/test_decisions.py`, `tests/test_publication_cli.py` | Selected routing, legacy migration, preservation and policy controls |
| `tests/test_publication.py`, `tests/test_publication_properties.py`, `tests/test_publication_recovery.py` | Selected binding, screening, dismissal, revocation, attribution, verification, interruption and renewal controls |
| `tests/conftest.py`, `tests/test_intake_db.py`, `tests/test_intake_acceptance.py` | Selected fixture definitions, migration test inventory and changed acceptance hunks |

The complete legacy executor suite, every individual test body, and unrelated generated project documentation were not exhaustively reviewed.
