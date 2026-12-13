# incedental
An automated GitHub project issue tracker and creator.

See [docs/SPEC.md](docs/SPEC.md) for the full design, profile schema, CLI interface, and development plan.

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
