# incedental
An automated GitHub project issue tracker and creator.

See [docs/SPEC.md](docs/SPEC.md) for the full design, profile schema, CLI interface, and development plan.

## Local SQLite intake

`incedental log` accepts one JSON report and commits a local observation before it prints a
machine-readable receipt. A report requires a caller-owned `submission_key`, a `target` object or
explicit `null`, a `title`, and `observed_behavior`. It can also include `operation`,
`expected_behavior`, `reproduction`, structured `diagnostic` data, `workaround`,
`external_links`, dependency version and revision, agent provenance, reporting-project
provenance, an existing `issue_ref`, and deliberately supplied `publishable_text`.

With no `--input`, the command reads standard input. `--input FILE` reads a file and `--input -`
selects standard input explicitly. `--db PATH` selects a private store. Without it, Linux uses
`$XDG_DATA_HOME/incedental/intake.sqlite3` or `~/.local/share/incedental/intake.sqlite3`; macOS
uses `~/Library/Application Support/incedental/intake.sqlite3`. A global `--config PROFILE`
before `log` is optional and adds that profile's screening rules.

```sh
generate-report | incedental log --db ./private/intake.sqlite3
incedental log --db ./private/intake.sqlite3 --input observation.json
generate-report | incedental log --db ./private/intake.sqlite3 --input -
incedental --config profile.json log --db ./private/intake.sqlite3 --input observation.json
```

### Confirmed synthetic report

<!-- incedental-log-confirmed -->
```json
{
  "submission_key": "readme-confirmed",
  "target": {"name": "example-lib", "ecosystem": "python"},
  "title": "Synthetic dependency lookup failed",
  "observed_behavior": "the synthetic resolver returned no package",
  "expected_behavior": "the synthetic resolver returns the package",
  "reproduction": "run the synthetic resolver once",
  "operation": "install",
  "diagnostic": {
    "component": "resolver",
    "condition": "dependency lookup failed",
    "code": "E_RESOLVE",
    "text": "private synthetic diagnostic"
  },
  "workaround": "use the stable synthetic mirror",
  "external_links": ["https://example.invalid/synthetic"],
  "dependency_version": "1.2.3",
  "dependency_revision": "dependency-revision",
  "agent": "readme-agent",
  "project": {
    "name": "sample-project",
    "repository": "example/project",
    "revision": "project-head"
  },
  "publishable_text": "The synthetic resolver returned no package."
}
```

### Explicit-unknown pending report

<!-- incedental-log-pending -->
```json
{
  "submission_key": "readme-pending",
  "target": null,
  "title": "Unknown dependency command failed",
  "observed_behavior": "the synthetic command exited before identifying its dependency",
  "operation": "install",
  "diagnostic": {
    "component": "launcher",
    "condition": "target was not identified",
    "code": "E_UNKNOWN_TARGET",
    "text": "private synthetic launcher detail"
  },
  "agent": "readme-agent",
  "project": {"name": "sample-project", "revision": "project-head"},
  "publishable_text": "The synthetic command could not identify its dependency."
}
```

Keep the same `submission_key` when retrying the same occurrence. An exact retry returns the
original receipt; changed evidence under that key returns `submission_key_conflict`. A pending
receipt includes its stable `observation_id`, a safe reason, bounded candidate IDs, and
`next_action: "reconcile_observation"`; use that observation ID for later reconciliation rather
than submitting a new occurrence key. Safe errors distinguish invalid input, screening rejection,
key conflict, unsupported/foreign schema, busy storage, and unavailable input or database without
echoing rejected values.

Private diagnostics remain in the local observation. `publishable_text` is optional, explicitly
supplied, stored separately, and screened separately; it is not an automatic public draft. A
successful `log` call has committed the local observation before returning. The existing Markdown
incident workflow remains authoritative for that legacy workflow until the planned coordinated
cutover; local intake does not edit the Markdown ledger.

## Local lookup and sourced history

Use the local commands before substantial diagnosis when a dependency and concrete clue are known.
`brief` is optional session context; it does not replace `check` and neither command records an
occurrence. `match`, `candidates`, `no_match`, and `unavailable` are distinct outcomes. Guidance is
actionable only when the returned policy is applicable. An unavailable or uninitialized store is a
safe nonzero result; continue local diagnosis and do not reinterpret it as no match.

The examples below are executable against an installed wheel. Set `DB` to a private store and
materialize the marked JSON documents as `DEPENDENCIES`, `CHECK`, `DECISION`, and `OBSERVATION`.
Use the stable IDs emitted by the preceding commands for `ISSUE_ID`, `OBSERVATION_ID`, and
`DECISION_ID`. JSON is required for paging so `next_cursor` can be passed unchanged to
`--decision-after`.

<!-- incedental-lookup-brief -->
```json
{
  "project": {"repository": "example/project", "revision": "project-head"},
  "dependencies": [
    {
      "target": {"name": "example-lib", "ecosystem": "python"},
      "dependency_version": "1.2.3",
      "dependency_revision": "dependency-revision"
    }
  ]
}
```

<!-- incedental-lookup-check -->
```json
{
  "target": {"name": "example-lib", "ecosystem": "python"},
  "operation": "install",
  "diagnostic": {
    "component": "resolver",
    "condition": "dependency lookup failed",
    "code": "E_RESOLVE"
  },
  "dependency_version": "1.2.3",
  "dependency_revision": "dependency-revision"
}
```

<!-- incedental-lookup-decision -->
```json
{
  "issue_id": "ISSUE_ID",
  "source_ref": "https://github.com/example/project/issues/41#issuecomment-900",
  "decision_date": "2026-12-14",
  "disposition": "intended_behavior",
  "rationale": "The maintainer confirmed the installed resolver contract.",
  "attribution": "maintainer_statement",
  "maintainer_attested": true,
  "use_issue_coordinates": true,
  "guidance": {
    "text": "Keep the stable installed resolver configuration.",
    "use_issue_coordinates": true
  }
}
```

<!-- incedental-lookup-commands:start -->
```sh
incedental brief --db "$DB" --input "$DEPENDENCIES" --format json
incedental check --db "$DB" --input "$CHECK" --format json
incedental list --db "$DB" --resource issues --limit 10 --format json
incedental search --db "$DB" --query example-lib --limit 10 --format json
incedental show --db "$DB" "$ISSUE_ID" --decision-limit 10 --format json
incedental show --db "$DB" "$OBSERVATION_ID" --format json
incedental show --db "$DB" "$DECISION_ID" --format json
incedental record-decision --db "$DB" --input "$DECISION" --format json
incedental log --db "$DB" --input "$OBSERVATION"
```
<!-- incedental-lookup-commands:end -->

Only call `log` after a failure was actually observed, including when a workaround later succeeds.
Keep the successful receipt's `observation_id`. Do not add lookup status or private diagnostic
fields to the observation JSON. Rejected input is screened before persistence and safe errors omit
the rejected value. These local commands authorize no network, GitHub, or other remote action.

## Immediate-fix authority and publication

This workflow separates the operator-controlled Python process from the ordinary agent CLI. The
operator verifies the current task, records repository policy, and manages a finite scoped grant.
The agent can consume that state but cannot issue, select, revoke, extend, or revive a grant.
Caller actor/reference fields are audit data only. An actor able to run arbitrary operator code or
write the private SQLite file already controls this trust boundary.

First record the benign observation offline and retain its returned `issue_id` as `ISSUE_ID`:

<!-- incedental-phase09-public-evidence -->
```json
{
  "submission_key": "installed-immediate-fix",
  "target": {"name": "example-lib", "ecosystem": "python"},
  "title": "Private local title",
  "observed_behavior": "private local diagnostic",
  "operation": "build",
  "diagnostic": {"component": "resolver", "condition": "artifact missing"},
  "dependency_version": "1.2.3",
  "publishable_text": "Title: Benign resolver artifact failure\nAffected: version=1.2.3\nSteps: Run the synthetic resolver once\nExpected: artifact resolves\nActual: artifact remains missing\nAttribution:\nIntroduced by: example-author\n"
}
```

The labeled public text is deliberate disclosure. `Title`, `Affected`, `Steps`, `Expected`,
`Actual`, and required attribution must agree with the trusted verification. Private titles,
diagnostics, paths, caller JSON, and unselected observations are never fallback report content.

Record policy and the unique destination with `incedental --config "$PROFILE" record-policy`.
Ownership, filing, commenting, and remediation permissions remain independent. Use an explicit
no-template rule or a current pinned template profile, digest, and field mapping.

The global `--config` pins that profile's `pii_patterns` in the policy revision. A new issue is
posted only when `ensure-issue` is given the same set of patterns: a policy recorded without
`--config` returns `screening_patterns_unpinned`, and another set returns
`screening_patterns_mismatch`. Changing the patterns therefore needs a new policy revision.

Pointing an issue at a different policy revision revokes its unrevoked task grants, because each
grant was issued under the policy the operator saw. They report `task_grant_policy_changed` until
the operator issues a new grant; recording the revision the issue already uses changes nothing.

<!-- incedental-phase09-operator:start -->
Run grant lifecycle operations only in the operator-controlled installed interpreter:

```python
from datetime import UTC, datetime, timedelta
from pathlib import Path

from incedental.authority import (
    inspect_task_grant,
    register_task_grant,
    revoke_task_grant,
)

DB = Path("./private/intake.sqlite3")
ISSUE_ID = "replace-with-offline-intake-issue-id"
now = datetime.now(UTC)
grant = register_task_grant(
    DB,
    issue_id=ISSUE_ID,
    repository="example/project",
    action="immediate_remediation",
    issuer="operator:confirmed-session",
    task_ref="operator-confirmed-task-reference",
    policy_revision="replace-with-the-reviewed-rule-revision",
    issued_at=(now - timedelta(minutes=1)).isoformat(),
    expires_at=(now + timedelta(hours=1)).isoformat(),
)
print(inspect_task_grant(DB, grant_id=grant.grant_id))
print(
    revoke_task_grant(
        DB,
        grant_id=grant.grant_id,
        issuer="operator:confirmed-session",
        reason_code="task_complete",
    )
)
print(inspect_task_grant(DB, grant_id=grant.grant_id))
```
<!-- incedental-phase09-operator:end -->

`policy_revision` is the `rule_revision` the operator reviewed. The grant is issued only while the
issue still points at that revision (otherwise `policy_revision_mismatch`) and authorizes nothing
under any other one. A grant with no recorded revision, such as one issued before this rule
existed, authorizes nothing and reports `task_grant_policy_changed`; revoke it and issue a new one.

Exact issuance replay returns the original grant and never revives a revoked grant. A replacement
needs a new operator-confirmed task reference. The normal agent entry point is consumption-only:

```sh
incedental --config "$PROFILE" ensure-issue "$ISSUE_ID" --db "$DB" \
  --caller-actor "agent:audit-only" --caller-reference "task:audit-only"
```

The global `--config` supplies the operator profile whose `pii_patterns` screen every subject of
a new issue alongside the built-in rules. Preparing or sending a new issue without it returns
`screening_profile_required` and `provide_profile_config`, and nothing is recorded or posted.
Reusing a linked issue, reconciling an uncertain send, and reading a confirmed effect send nothing
new and work without a profile.

For an unlinked issue this command performs the current authority, decision-history, and complete
typed issue/PR inventory preflight. A complete novel result without trusted proof returns
`verification_required` and `run_trusted_verification`; it does not accept a caller-provided
novelty assertion. The operator-controlled producer then passes the approved callable itself to
`investigate_novel_issue` (as shown below), and the same `ensure-issue` command is retried:

```python
from incedental.publication import TrustedVerifier, investigate_novel_issue

# reproduce_benign_failure is an operator-controlled callable. Duplicate inventory
# and current policy are rechecked independently by the production adapter.
finding = investigate_novel_issue(
    DB,
    issue_id=ISSUE_ID,
    verifier=TrustedVerifier("trusted-verifier"),
    reproduce=reproduce_benign_failure,
)
print(finding)
```

The verifier must be named in the current repository policy's `verification_sources` (by default
only `trusted-verifier`), and each
result must be no older than that policy's `verification_freshness_seconds`. An unapproved verifier
returns `verification_source_unapproved` before the callable runs. Both rules are checked again when
the proof is selected and in the dispatch transaction. Outdated proof returns
`verification_required`; running the same investigation again keeps the old record as history and
verifies the material afresh.

If validation fails, the callable raises (`verification_callback_failed`), or the verifier reports
`not_reproduced` (`verification_not_reproduced`), the
material generation is durably `abandoned` and unchanged retries return
the safe `investigation_abandoned` hold; they never restart automatically. After the operator adds
materially changed explicit public evidence or coordinates, the new material generation may claim
one fresh investigation through the same production preflight, and so may a new policy revision or
destination. A claim whose preflight fails, before
or after the callable runs, is released without recording proof, so it can be retried.

The retry uses the production inventory adapter again immediately before dispatch. Existing
prepared/dispatching actions are loaded first; uncertain actions reconcile their original marker
and can never reopen POST. A duplicate found by that last check stops the create, returns the matching
issue with `review_duplicate_evidence`, and is kept with the retired action.

A remote issue or pull request counts as a possible duplicate when its title or body contains every
word of the recorded diagnostic code, of the component, or of the package name. The package name is
left out when the destination repository has the same name, unless nothing else is recorded. An
open match stops at `confirmed_open_issue` and is never linked automatically. If it is the same
problem, name it explicitly:

```sh
incedental link-issue "$ISSUE_ID" --number 55 --db "$DB" \
  --caller-actor "agent:audit-only" --caller-reference "task:audit-only"
```

If the match is a different problem, only the operator can rule it out, in the operator-controlled
interpreter. There is no agent command for this:

```python
from incedental.authority import dismiss_duplicate_match

dismiss_duplicate_match(
    DB,
    issue_id=ISSUE_ID,
    repository="example-org/example-repo",
    number=55,
    actor="operator:example",
    reason="different-failure",
)
```

Duplicate checks for that local issue, including the last one before dispatch, then ignore that
issue or pull request number. Any other match still holds the post, and a dismissal does not apply
to other local issues. `link-issue` refuses a dismissed number with `match_dismissed`, and an issue
that is already linked cannot be dismissed (`issue_already_linked`). While a create for the local
issue is unreconciled, a dismissal is refused with `pending_reconciliation`, because the uncertain
issue may be the one named.

`link-issue` posts nothing and needs the same current grant. It reads that issue in the policy's
destination and links it only when it is open, is not a pull request, names one of those recorded
identifiers (otherwise `issue_does_not_match`), and carries the required attribution. It never replaces an existing link (`issue_already_linked`), retires an unsent prepared
create, and refuses while an earlier send is unreconciled.

A prepared action is the only state that proves nothing was sent. When its bound grant, policy,
proof or payload no longer matches current state, for example after a grant renewal, that call
creates nothing: it moves the action to `publication_invalidations`, and returns its reason (such
as `action_binding_changed`) with `retry_publication`. The next call validates from the start and
may prepare a new action. A linked issue stays reusable under a renewed grant; each grant adds its
own confirmed reuse record and the issue keeps a single effect. A linked or created issue that is now
closed returns `closed_issue_requires_policy` and never authorizes remediation.

Proceed only when the result contains a verified issue number and URL, accepted attribution, and
`"remediation_authorized": true`. Every invalid grant, queued/deferred route, verification hold,
or pending reconciliation means no immediate-fix authority.

Sealed state remains visible without current authority and never causes a remote read. A confirmed
effect returns its stored issue identity with `remediation_authorized: false`; renew authority only
if remediation is still intended. A dispatching or pending-reconciliation action returns
`renew_task_grant_to_reconcile_no_repost`: renewing the scoped grant permits reconciliation of the
recorded repository/operation marker and can never reopen POST. Prepared or new sends remain fully
authority-gated. A grant that is revoked or expires while a call is running ends GitHub contact as
soon as the request in progress returns. A create whose receipt was not read stays pending until a
renewed grant reconciles it; a stored effect is reported without a further read and without
permission to remediate. Duplicate discovery also rechecks the grant before
each `gh` call; one listing call can fetch several pages and is not interrupted between them. `inspect_task_grant` reports a grant whose
`issued_at` is still in the future as `not_current`.

For novel work, the installed trusted producer passes its callable to
`investigate_novel_issue`; it never supplies a precomputed assertion. Only the committed winner
invokes the benign reproduction and control. Publication then uses selected public rows, refreshes
complete duplicate coverage, commits the dispatch claim, and creates once or reconciles forever.
Standing filing policy needs no second approval but never grants comment or remediation permission.

`overnight` and `deferred` are local outcomes, not scheduled work. Phase 10 owns scheduling,
Phase 11 owns morning review and Jev, and Phase 12 owns legacy migration and cutover.

## Staged secret scanning

Install [Gitleaks 8.30.1](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1)
and make `gitleaks` available on `PATH`. The repository hook scans staged
changes and stops the commit if it detects a possible secret or cannot complete
the scan.

From the repository root, check the active hooks configuration:

```sh
git config --show-origin --get core.hooksPath
```

If the command prints no setting, Git uses its standard hooks directory. Find it
with `git rev-parse --path-format=absolute --git-path hooks`. If that directory
has no `pre-commit` file, create a file named `pre-commit` there with the
following contents and make it executable with `chmod +x`. Other hook files
stay in place.

```sh
#!/bin/sh
root=$(git rev-parse --show-toplevel) || exit 1
"$root/.githooks/pre-commit"
```

If there is already a `pre-commit` hook, including in a configured
`core.hooksPath` directory, add the following lines on its success path before
its final successful exit. For a shared hooks directory, put the call inside
the existing hook's Incedental-specific branch so it only applies to this
repository. Keep the existing checks and their exit handling.

```sh
root=$(git rev-parse --show-toplevel) || exit 1
"$root/.githooks/pre-commit" || exit $?
```
