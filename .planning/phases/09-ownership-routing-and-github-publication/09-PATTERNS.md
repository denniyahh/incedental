# Phase 09: Ownership Routing and GitHub Publication - Pattern Map

**Mapped:** 2026-12-23
**Source head:** `474dd2a346ad785224500f7b705413aaab7a967e`
**Files classified:** 13
**Analogs found:** 13 / 13

## File Classification

| New/Modified File | Role | Data Flow | Closest Tracked Analog | Match Quality |
|---|---|---|---|---|
| `src/incedental/authority.py` | service/config | transform, CRUD | `src/incedental/decisions.py` | role + policy-flow match |
| `src/incedental/publication.py` | service | request-response, CRUD | `src/incedental/executor.py` | exact state-machine match |
| `src/incedental/intake_db.py` | migration/model | CRUD | `src/incedental/intake_db.py` | exact extension |
| `src/incedental/github.py` | service | request-response | `src/incedental/github.py` | exact extension |
| `src/incedental/cli.py` | controller | request-response | `src/incedental/cli.py` | exact extension |
| `skills/incident-triage/SKILL.md` | config | request-response | `skills/incident-triage/SKILL.md` | exact extension |
| `tests/test_authority.py` | test | transform | `tests/test_intake_decision_properties.py` | role + invariant match |
| `tests/test_publication.py` | test | request-response, CRUD | `tests/test_execute_remote.py` | exact recovery-flow match |
| `tests/test_publication_cli.py` | test | request-response | `tests/test_intake_acceptance.py` | role-match |
| `tests/test_publication_properties.py` | test | event-driven, transform | `tests/test_intake_decision_properties.py` | exact property-test match |
| `tests/test_execute_remote.py` | test | request-response | `tests/test_execute_remote.py` | exact extension |
| `tests/test_intake_db.py` | test | CRUD | `tests/test_intake_db.py` | exact extension |
| `tests/test_intake_acceptance.py` | test | file-I/O, request-response | `tests/test_intake_acceptance.py` | exact extension |

Planner note: `tests/test_github.py` does not exist. Extend the tracked `tests/test_execute_remote.py` transport fixture as recommended by research; do not invent a second fake-`gh` harness.

## Pattern Assignments

### `src/incedental/authority.py` (service/config, transform + CRUD)

**Analog:** `src/incedental/decisions.py`

Copy the strict, safe-code boundary: immutable result objects, explicit `as_dict()`, and validation/storage exceptions that emit only fixed fields.

**Safe structured error** (`src/incedental/decisions.py:100-120`):

```python
class DecisionError(Exception):
    def __init__(self, code: str, *, field: str | None = None,
                 rule: str | None = None, exit_code: int = ExitCode.VALIDATION) -> None:
        super().__init__(code)
        self.code = code
        self.field = field
        self.rule = rule
        self.exit_code = exit_code
```

**Deterministic policy result** (`src/incedental/decisions.py:253-296`):

```python
@dataclass(frozen=True, slots=True)
class PolicyResult:
    state: str
    suppress: bool
    applicable: bool
    reason: str
    next_action: str = "continue_local_diagnosis"

    def as_dict(self) -> dict[str, object]:
        result = {
            "state": self.state,
            "suppress": self.suppress,
            "applicable": self.applicable,
            "reason": self.reason,
            "next_action": self.next_action,
        }
        return result
```

Why it fits: authority resolution is another fail-closed fold over explicit stored facts. Return a typed routing result (`immediate`, `overnight`, `deferred`) with a fixed reason and next action; never infer ownership from cwd, reporting repository, or fork, and never infer current-task authority from caller prose. Immediate remediation requires a fresh operator-registrar grant with exact issue/repository/action scope; the ordinary CLI exposes no grant writer.

---

### `src/incedental/publication.py` (service, request-response + CRUD)

**Analog:** `src/incedental/executor.py`

Use the executor's ordering, but replace its file journal with one SQLite transaction per state transition.

**Reconcile before preflight/write** (`src/incedental/executor.py:431-479`, `557-576`):

```python
if number is None:
    issue = github.reconcile_create(plan.upstream_repo, operation, recorded)
    effect_url = issue.url
else:
    issue = github.read_issue(plan.upstream_repo, number)
...
progress.effects[operation] = effect_url
if write and recorded is None:
    _persist(plan, progress, index, reason="confirmation_not_saved")
```

```python
def _reconcile_then_preflight(...):
    _reconcile_remote(plan, prepared, progress, outcomes, write=write)
    return _preflight(profile, plan, prepared, progress, outcomes)
```

**Intent before remote effect** (`src/incedental/executor.py:748-780`):

```python
progress.checkpoints.append("pending")
progress.effects[operation] = None
_persist(plan, progress, index, reason="intent_not_saved")
issue = github.create_issue(checkpoint.post, plan.upstream_repo, operation)
progress.effects[operation] = issue.url
_persist(plan, progress, index, reason="confirmation_not_saved")
```

**Exact outbound screening** (`src/incedental/executor.py:307-343`):

```python
post = github.prepare_create(repo, title, body, labels)
_scan_outbound(profile, plan.log_path, post.subjects, index)
```

Reuse URL and marker verification from this example. Phase 09 stores an unsent `prepared` action in SQLite with screened bytes, policy, verified grant, public source IDs, verification provenance and caller audit fields. After the final complete inventory, bind that generation and claim `dispatching` in a committed conditional update. Only its winner sends. On retry, recover `dispatching` and `pending_reconciliation` by URL or exact marker and atomically confirm the effect and link. Never take a null URL as evidence that the action was unsent.

---

### `src/incedental/intake_db.py` (migration/model, CRUD)

**Analog:** this file's v1→v3 migration and transaction helper.

**Bounded writer transaction** (`src/incedental/intake_db.py:315-341`):

```python
@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    else:
        connection.execute("COMMIT")
```

**Ordered, rollback-safe migration** (`src/incedental/intake_db.py:627-665`):

```python
if version == 2:
    for statement in _V3_STATEMENTS:
        statement_number += 1
        connection.execute(statement)
        if after_statement is not None:
            after_statement(statement_number)
    connection.execute("PRAGMA user_version = 3")
```

Why it fits: add v4 tables/statements and capability checks using the same ordered migration seam. Keep receipt schema `SCHEMA_VERSION = 1`; only advance `DATABASE_SCHEMA_VERSION`. Store policy, explicit issue destination, duplicate evidence/generation, exact action binding, prepared intent, single dispatch claim, pending reconciliation or confirmed effect, and issue link under foreign keys and uniqueness constraints.

---

### `src/incedental/github.py` (service, request-response)

**Analog:** this file's typed transport and compatibility wrappers.

**Frozen transport identity** (`src/incedental/github.py:57-85`):

```python
@dataclass(frozen=True, slots=True)
class Issue:
    repo: str
    number: int
    state: str
    title: str
    body: str

@dataclass(frozen=True, slots=True)
class Post:
    argv: tuple[bytes, ...]
    body: bytes
    subjects: tuple[ScanSubject, ...]
```

**Complete pagination with conflicting-sighting rejection** (`src/incedental/github.py:286-296`):

```python
records = _records(_read(f"repos/{repo}/issues?state=all&per_page=100", pages=True))
for record in records:
    issue = _parse_issue(record, repo)
    if issue is not None:
        prior = items.setdefault(issue.number, issue)
        if prior != issue:
            raise GitHubError("gh_conflicting_listing")
```

**Scoped reconciliation** (`src/incedental/github.py:357-379`):

```python
if url is not None:
    return _verify_issue_marker(read_issue(repo, issue_number(url, repo)), operation_id)
matches = [issue for issue in list_issues(repo)
           if has_operation_marker(issue.body, operation_id)]
if len(matches) != 1:
    raise GitHubError("operation_not_found" if not matches else "operation_ambiguous")
```

Why it fits: add a frozen tagged repository-item/PR type and `list_repository_items()`, then retain `list_issues()` as an issue-only compatibility wrapper. Validate number, canonical URL, state, title/body and item kind before returning anything. Incomplete pages, malformed PR discriminators, or conflicting sightings remain hard failures.

---

### `src/incedental/cli.py` (controller, request-response)

**Analog:** this file's profile-optional local decision/lookup dispatch.

**Dispatch before profile-required commands** (`src/incedental/cli.py:585-605`):

```python
return _run_record_decision(
    input_path=args.input,
    db_path=None if args.db is None else Path(args.db),
    profile_patterns=decision_patterns,
)
if args.command in {"list", "search", "show"}:
    ...
    return _run_inspection(args, inspection_patterns)
if args.config is None:
    parser.error("the following arguments are required: --config")
```

Why it fits: parse `ensure-issue ISSUE_ID` and any local policy writer in `build_parser()`, then dispatch them before the legacy `--config` requirement. Keep business rules in `authority.py`/`publication.py`; the CLI converts typed outcomes/errors to one JSON object and exit code.

---

### `skills/incident-triage/SKILL.md` (config, request-response)

**Analog:** this skill's existing public-entry-point and recovery rules.

**Public CLI boundary** (`skills/incident-triage/SKILL.md:12-15`):

```markdown
Run the installed `incedental` CLI through its public entry points. Do not implement another
parser, GitHub client, approval format, payload scanner, or status writer.
```

**Retry rule** (`skills/incident-triage/SKILL.md:289-298`):

```markdown
Let `execute` preflight the entire batch, checkpoint selected clusters in order, and reconcile
operation markers through its journal. Stop on the first failure and retry only with the identical
approval while intent is unresolved.
```

Why it fits: add the immediate-fix handoff using the installed `ensure-issue` route. Document that a verified issue number/URL and attribution status are required before editing, and that deferred/third-party/unknown outcomes authorize no daytime write.

---

### `tests/test_authority.py` (test, transform)

**Analog:** `tests/test_intake_decision_properties.py`.

Copy the causal-control structure: generate one coordinate/policy variation, assert the covered branch, then change only the material authority input and assert the safe branch (`tests/test_intake_decision_properties.py:12-51`). Keep observation/reporting/fork identity and caller audit text fixed while toggling only the operator registry row or registrar grant; separately vary filing, commenting, remediation, grant issue/repository/action scope, expiry, and revocation/freshness.

---

### `tests/test_publication.py` (test, request-response + CRUD)

**Analog:** `tests/test_execute_remote.py`.

**Post-success interruption and retry** (`tests/test_execute_remote.py:371-415`):

```python
issue = create_issue(post, repo, operation)
raise github.GitHubError("gh_timeout")
...
assert second["reason"] == "operation_not_found"
assert _journal_file(remote_approval).read_bytes() == progress
```

**Intent failure proves zero remote calls** (`tests/test_execute_remote.py:653-673`):

```python
monkeypatch.setattr(executor, "commit_state", fail)
assert main(remote_approval.argv(write=True)) != 0
assert "intent_not_saved" in output.err
assert _calls(fake_gh) == []
```

**Ambiguous evidence never reposts** (`tests/test_execute_remote.py:960-1005`): assert zero/multiple/incomplete marker evidence remains a reconcile error and `len(_posts(fake_gh)) == 1` across retries.

Why it fits: reuse the fake `gh` fixture and causal injected faults. Add duplicate inventory (open/closed issue, open/merged PR, page partition), final-search race, policy drift, payload drift, and atomic link-adoption cases. Crash before and after dispatch commit. Resume only unsent preparation. Use real competing connections on the same file and assert one successful claim and one remote create across operation IDs.

---

### `tests/test_publication_cli.py` (test, request-response)

**Analog:** the installed runner in `tests/test_intake_acceptance.py:310-332`.

```python
result = subprocess.run(
    [str(harness.console), *arguments],
    input=None if payload is None else json.dumps(payload).encode(),
    capture_output=True,
    check=False,
    timeout=30,
    cwd=root,
    env=environment,
)
```

At unit scope call `main([...])` and capture JSON; at acceptance scope use the installed console. Assert exact fields: local issue ID, disposition, verified number/URL when eligible, attribution state, `created`/`reused`/`reconciled`, safe reason, and next action.

---

### `tests/test_publication_properties.py` (test, event-driven + transform)

**Analog:** `tests/test_intake_decision_properties.py`.

**Project collection/import pattern** (`tests/test_intake_decision_properties.py:1-18`):

```python
from hypothesis import given
from hypothesis import strategies as st

@given(
    release=st.integers(min_value=1, max_value=999),
    revision=st.integers(min_value=1, max_value=0xFFFFFF),
)
def test_suppression_requires_matching_decision_coordinates(...):
```

Create properties for routing non-inference, registrar-grant scope/expiry/revocation, one-field action-binding mutation, at-most-one create/link across crash points, inventory partition/order invariance, and coordinate-scoped policy. Keep this filename so the existing property workflow collects it.

---

### `tests/test_execute_remote.py` (test, request-response)

**Analog:** its current fail-closed transport controls.

Extend the existing fixture rather than creating a second transport harness. Preserve these assertions:

- scanner fault: fixed public reason, planted diagnostic absent, zero calls (`607-634`);
- pending effect: unusable reply leaves the local log unchanged and retry posts once (`676-697`);
- marker ambiguity/incomplete listing: reconcile error and no second post (`700-720`, `960-1005`).

Add PR rows to the all-state fixture and prove the old issue-only wrapper remains unchanged while the new typed inventory retains them.

---

### `tests/test_intake_db.py` (test, CRUD)

**Analog:** this file's atomic migration controls.

**Preserve old rows and expose new tables** (`tests/test_intake_db.py:115-141`): verify the new schema version, existing receipt bytes, prior processing state, and the full v4 table set.

**Injected migration rollback** (`tests/test_intake_db.py:144-166`):

```python
with (
    pytest.raises(RuntimeError, match="injected migration fault"),
    intake_db.write_transaction(connection),
):
    intake_db.migrate_schema(connection, after_statement=...)
assert connection.execute("PRAGMA user_version").fetchone() == (1,)
assert "issue_links" not in _tables(connection)
```

Add v3→v4 success and every-statement rollback coverage, plus uniqueness/foreign-key checks for one active action, one verified link, and policy/destination identity.

---

### `tests/test_intake_acceptance.py` (test, file-I/O + request-response)

**Analog:** this file's wheel installation and child-process guards.

**Build the installed artifact** (`tests/test_intake_acceptance.py:218-268`): use offline `uv build`, create a fresh venv, and install the produced wheel without source-checkout imports.

**Forbidden-effects control** (`tests/test_intake_acceptance.py:61-92`): network calls and child processes are blocked unless the executable is explicitly allowed.

For Phase 09, run the executable operator steps in README.md from the installed wheel on a private disposable database. Use its policy writer and production Python functions `register_task_grant`, `inspect_task_grant` and `revoke_task_grant`. Have the trusted process pass a callback to `investigate_novel_issue`. Count zero starts for blocked cases and one for concurrent eligible recurrences. No direct authority inserts or agent grant writer. Compare the same request before issuance, during validity and after revocation. Only eligible requests may call fake gh. Invalid grants, deferred and queued targets make zero calls. Exercise offline log under its original guard. Run the full acceptance module and require all seven 09-06 scenarios to pass in the fresh JUnit report. Perform no live population.

## Shared Patterns

### Authentication and remote boundary

**Source:** `src/incedental/github.py:29-34`, `201-223`

Use authenticated `gh` with prompting, paging, extensions, and update notices disabled. Pass fixed argv (`shell=False`), stdin bytes for bodies, bounded timeout, and fixed safe error codes. Never read or store tokens.

### Validation and exact-content authorization

**Sources:** `src/incedental/github.py:160-180`; `src/incedental/executor.py:307-343`

Select only the explicitly verified observation IDs and their `publishable_texts` rows. Require current reproduction evidence for each coordinate, the target's required template answers and attribution. Never substitute private text even when PII-clean. Bind source identities, public text hashes, verification provenance, policy revision and template digest to the exact report. Construct the recovery marker first, freeze the exact argv/body with `prepare_create()`, screen every returned `ScanSubject`, and only then compute/store the binding. A change to destination, title, body, labels, marker, filing-policy revision, verified grant ID/provenance/scope/validity/revocation generation, caller audit evidence, or duplicate-search generation invalidates authorization. Recheck grant freshness before remote work and before returning permission to remediate.

### Error handling

**Sources:** `src/incedental/decisions.py:100-120`; `src/incedental/github.py:48-55`

Exceptions cross module boundaries with fixed reason/code and optional fixed field/rule only. Raw SQLite, subprocess, scanner, remote text, paths, and payload content never reach JSON/stdout/stderr.

### Database transactions

**Source:** `src/incedental/intake_db.py:315-341`

Use short `BEGIN IMMEDIATE` transactions, bounded busy handling and rollback on failure. Commit `prepared` before the final refresh, then atomically claim `dispatching` immediately before POST. Keep remote work outside transactions. A restart can revalidate unsent preparation, but a committed claim requires reconciliation even on zero marker matches. Persist `confirmed` with the effect and link atomically.

### Duplicate and decision evidence

**Sources:** `src/incedental/github.py:233-296`; `src/incedental/decisions.py:1122-1344`

Treat the paginated all-state repository inventory as completeness evidence. Preserve issues and PRs as typed candidates. Fold current decision history against every represented version/revision; closure alone is never rejection, and a PR alone never satisfies issue-before-fix.

Before expensive investigation require current decision clearance and complete novel inventory. Commit a unique SQLite claim per canonical issue and material generation before invoking the verifier. Run it outside the transaction. Check durable owner, current scope and source bindings on completion. Reuse findings for private-only recurrences and hold an interrupted owner without restarting it.

### Tests and causal controls

**Sources:** `tests/test_execute_remote.py:607-720`; `tests/test_intake_decision_properties.py:12-75`; `tests/test_intake_db.py:115-166`

Every guard test needs the failing direction and the one-variable control: prove zero remote calls for forged/self-asserted, missing, expired, mismatched, or revoked grants before changing only the registrar record/freshness input, then prove the eligible path. Apply the same discipline to policy, coverage, and screening. Property tests live in `tests/test_*_properties.py` so required CI collects them.

## No Analog Found

No file is without a usable tracked analog. `authority.py` has no exact ownership-registry predecessor, so its schema vocabulary comes from `09-RESEARCH.md`; its validation/result/error shape should still copy `decisions.py`.

## Graph and Source Confirmation

- Queried `graphify-out/graph.json` (4,691 nodes) at the current worktree scan root and head above.
- Graphify connected CLI dispatch, `write_transaction()`, GitHub `prepare_create()`/`list_issues()`/`reconcile_create()`, executor reconciliation, and decision policy; direct source reads confirmed every excerpt.
- The Graphify 0.9.132 CLI warned that installed skill text is 0.9.131. This does not affect the checked graph/source relationships; no graph rebuild or skill installation was performed.
- All analog paths above returned nonempty `git ls-files` output. No `.gsd`/plugin/runtime mirror path is named.

## Metadata

**Search scope:** `src/incedental/`, `tests/`, `skills/incident-triage/`, current Graphify graph
**Strong analog families:** decision policy, SQLite schema/transactions, GitHub transport, remote executor recovery, installed/property tests
**Pattern extraction date:** 2026-12-23
