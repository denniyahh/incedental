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
