# Phase 05 — GitHub CLI Wrapper, Plan Executor & Unified CLI Research

- **Researched** 2026-12-10
- **Domain** GitHub issue integration and recoverable local execution
- **Confidence** High for checked repository contracts and installed commands. External API behavior is documented. Live writes were outside the research scope.

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions

The operator delegated these four choices to Codex.

- **D-48 — Recover partial writes.** Before sending a create or comment, persist an intent with a stable opaque operation ID. Include that ID in the approved and PII-scanned outbound body as a recovery marker. Serialize executions for the same approval on the local machine. On retry, verify the recorded remote URL or locate the marker in the intended repository and, for a comment, on its intended issue. A single matching operation permits resumption at the next unfinished step. If a request may have succeeded and its result cannot be established, stop and report the unresolved operation. An empty lookup after a timeout cannot authorize a second post. Record each confirmed remote result before proceeding and use the atomic status updater for the final cluster checkpoint.
- **D-49 — Resolve fork mirrors conservatively.** Collect distinct fork issue URLs across all result pages and states using exact upstream references and digit boundaries. Reuse a unique match. Multiple matches block the cluster and the receipt lists the candidates for operator resolution. A failed or incomplete listing cannot establish that a mirror is missing.
- **D-50 — Bind approval to its targets.** The approved plan identifies the upstream repository, optional fork, and local log destination and binds the selected clusters, actions, outbound payloads and expected entry statuses. Validate against the loaded profile and current entries before the first mutation. A changed destination or material change to the approved action requires renewed approval. Unrelated appended entries are permitted when the selected anchors and expected statuses still match. Keep local path identity out of remote payloads. Scan the exact outbound strings before sending.
- **D-51 — Stop the batch on failure.** Preflight the entire approved batch before the first write. Process clusters in approved order. At the first execution failure, keep earlier checkpoints and report completed, partially applied, failed and unattempted work distinctly, with a nonzero exit. Reconciliation of recorded effects precedes any further writes on retry.

### Deferred Ideas (OUT OF SCOPE)

No additional capabilities were proposed.

</user_constraints>

## Summary

Use one structured pagination and subprocess boundary for GitHub lookups, creates, and comments. Put approval validation, frozen outbound payloads and local recovery in the executor. Keep the status updater as the only writer of log bytes. The first runnable tracer can link one existing upstream issue, skip the optional fork, preview the status change, and write through the existing updater with explicit authorization. Follow it with a fully recovered issue-create slice before adding the comment and fork variants. [VERIFIED: .planning/ROADMAP.md:153-160, docs/SPEC.md:33-51, .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:16-23]

A successful empty listing and an ambiguous attempted write are different states. Use exhaustive listings to establish absence before a first write. After an attempted write, require a unique verified result before advancing, including when GitHub CLI timed out or returned malformed or unusable output. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]

## Architectural Responsibility Map

| Capability | Owner | Boundary |
| --- | --- | --- |
| Parse options, loading, exit and receipt | Local CLI | Feed the same loaded profile to previews and execution, and keep the human approval in the caller's workflow. [VERIFIED: src/incedental/cli.py:162-183, docs/SPEC.md:119-123] |
| Approval validation, outbound scanning, operation sequencing | Local executor | Check current file targets and selected statuses, then resolve and serialize effects from the approved plan. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23] |
| Issue data, pagination, mutations and authentication | GitHub via `gh` | Accept only expected structured read results and validated write identities. [CITED: https://cli.github.com/manual/gh_api] |
| Recovery and status checkpoints | Local storage | Persist operation state, then make a compare-and-swap log update per cluster. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23, src/incedental/parser.py:835-870] |

<phase_requirements>

## Phase Requirements

| ID | Description | Research support |
| --- | --- | --- |
| GHUB-01 | User can run `incedental check-fork-mirrors --upstream-numbers <csv>` to query `fork_repo` via `gh` (paginated/high-limit across `--state all`, digit-bounded `#NNN` matching) and report existing mirrors idempotently; cleanly skipped when `fork_repo` is omitted | Exhaustive structured issue listing and isolated reference matcher. [VERIFIED: .planning/REQUIREMENTS.md:37] |
| GHUB-02 | User can run `incedental execute --plan <approved-plan.json>` in dry-run mode (default) to run pre-flight `pii-check` and preview all planned upstream (`CREATE_NEW`, `ADD_EVIDENCE`, `LINK_ONLY`), fork-mirror, and `apply-status` actions without mutating GitHub or `log_path` | Shared read-only preflight and entirely in-memory preview. [VERIFIED: .planning/REQUIREMENTS.md:38] |
| GHUB-03 | User can pass `--write` to `execute` to enforce unconditional pre-flight `pii-check`, pass bodies safely via `--body-file -` (`shell=False`), execute upstream creates/comments, create/reuse fork mirrors with configured `fork_labels`, and checkpoint `apply-status --write` per cluster so partial failures do not duplicate issues on retry | Marked outbound attempts, durable recovery, verified returned URLs, and CAS checkpoints. [VERIFIED: .planning/REQUIREMENTS.md:39] |

</phase_requirements>

## Project Constraints (from AGENTS.md)

The operator's session instructions require the smallest in-scope change, current-branch graph use, normal-entry-point checks, failing controls for regression and guard claims, secrets kept out of source and output, and bounded execution. Check project gates before a push. Use synthetic inputs and an offline GitHub seam for implementation verification. The Graphify report was built from commit `08fdd913`, matching the checked-out HEAD for this research. [VERIFIED: graphify-out/GRAPH_REPORT.md:14-17 and git rev-parse HEAD]

## Standard Stack

| Tool | Observed contract | Role |
| --- | --- | --- |
| Python stdlib | Project declares `requires-python = ">=3.15"` and `dependencies = []`. [VERIFIED: pyproject.toml:6-7] | Bounded JSON and regular-file input, typed payload construction, subprocess with stdin, and atomic local state. |
| GitHub CLI | Installed `gh version 2.106.1 (2026-12-03)`. Local help confirms pagination, stdin body flags, and prompt disabling. [VERIFIED: gh --version and gh help] | Use argument sequences and explicit approved destinations. |
| uv and pytest | Installed `uv 0.13.10`, `Python 3.15.3` and `pytest 9.2.0`. Project declares `dev = ["mypy>=2.4.1", "pytest>=9.2.0", "ruff>=0.17.4"]`. [VERIFIED: uv --version, .venv/bin/python --version, .venv/bin/pytest --version, pyproject.toml:12-13] | Existing dev environment for local tests and static gates. |

## Architecture Patterns

### Complete GitHub reads and explicit writes

- Use `gh api --hostname github.com --method GET --paginate --slurp 'repos/example-org/example-repo/issues?state=all&per_page=100'` for mirror and uncertain issue recovery reads. Validate all page and item shapes before deriving any missing result, and exclude rows that contain the `pull_request` key. The API lists PRs as issue records, and `--slurp` preserves individual pages in an outer array. A process failure after earlier pages still invalidates the lookup. [CITED: https://cli.github.com/manual/gh_api] [CITED: https://docs.github.com/en/rest/issues/issues?apiVersion=2022-11-28#list-repository-issues]
- For comment recovery use `repos/{owner}/{repo}/issues/{issue_number}/comments` with pagination. Verify the precise approved issue and comment identity, including a literal operation marker, before declaring success. A URL from stdout or the journal never authorizes a read against an arbitrary hostname, repository or issue. [CITED: https://docs.github.com/en/rest/issues/comments?apiVersion=2022-11-28#list-issue-comments] [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20]
- Prefer exact canonical GitHub upstream issue URLs and exact repository-qualified issue references for mirror matching. The example report uses `"[Upstream #4854] init plan-phase slug as phase_name"`. If supporting that legacy title convention, constrain it to the explicit upstream marker position, use numeric boundaries, define precedence for conflicting repository-qualified references, and test both formats. A generic bare issue mention may refer to the fork or a different repository. Deduplicate numerically by validated fork issue identity and emit stable candidate ordering. [VERIFIED: .planning/research/ARCHITECTURE.md:246-265, .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:21]
- Pass titles and labels as separate argument values and send multiline bodies through stdin with `--body-file -`. Pin the host explicitly for reads and writes because the profile repository values use `owner/name` form and `GH_HOST` can supply the hostname when it is missing. Disable prompts via `GH_PROMPT_DISABLED`, use a timeout, and keep raw stderr, argv and outbound text out of errors. Verify `gh` label handling against the bound plan, including label separators and invalid or missing labels. Read existing labels during preflight if needed to ensure the approved set is available. Creating labels and silently dropping labels both change the approved operation. [VERIFIED: src/incedental/config.py:210-214, gh help environment, gh issue create --help] [CITED: https://cli.github.com/manual/gh_issue_create] [CITED: https://cli.github.com/manual/gh_issue_comment] [CITED: https://docs.python.org/3.15/library/subprocess.html]

### Approval binds the action

A strict, versioned plan should capture logical targets, ordered selected clusters, unique anchors, raw expected statuses, the action-specific data including concrete labels, and preallocated opaque identifiers for each intended post. Define how a plan is produced by the existing workflow and how changing targets or payloads obtains renewed approval. A digest over canonical approved data can scope the journal and detect mismatches. Operator approval still comes from explicit workflow confirmation plus `--write`. Prefer canonical resolved-path identity for the log, including equivalently spelled paths and protection against symlink retargeting. Avoid an inode-only binding because the updater replaces the target inode. Use the same approved resolved target when committing. [VERIFIED: docs/SPEC.md:48-51,119-123, src/incedental/parser.py:795-823, .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]

Strictly decode and bound the plan before side effects. Reuse `read_input(path: Path, cap: int, *, require_regular: bool = False)` with regular-file checks. Reject unknown action values, duplicate keys and overlapping anchors. The old architecture example has `"schema_version": 1`, `"profile": "gsd-core"`, a `"clusters"` list, and action literals `"CREATE_NEW" | "ADD_EVIDENCE" | "LINK_ONLY" | "NONE"`, but it predates D-48–D-51. Preserve useful example concepts where supported and require the additional authority and recovery fields. The old `"UPDATE_MIRROR"` suggestion needs a documented interpretation consistent with the phase's approved create or reuse scope. [VERIFIED: src/incedental/parser.py:117-132, .planning/research/ARCHITECTURE.md:296-326, .planning/ROADMAP.md:153-160]

Build the planned titles, bodies, comments, labels and target values in memory and pass them to `scan_strings` as `ScanSubject` instances with opaque locations. The existing `scan_input` is a file-format front end. Use its underlying scanner on the strings that will reach the subprocess, including the operation marker and generated fork content. The scanner can report findings or raise `ScanError`, and either stops the batch. Keep approved local paths and untouched log text out of outbound values and avoid displaying flagged content. [VERIFIED: src/incedental/pii.py:132-149,180-209, src/incedental/cli.py:143-159, .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]

For a fork mirror of a newly created upstream issue, the upstream URL is assigned during execution. Approve the exact body/title shape with only a narrow, typed slot for its validated GitHub issue identity. Preflight the complete template and every concrete string for every cluster, including the operation marker and labels. Resolve only a positive issue number or canonical URL from the validated result for that approved repository. Scan the resulting final strings before the fork post, and report a partial cluster if the resolved strings fail the guard. Avoid general format evaluation, arbitrary response text interpolation and changed destinations. Dry-run should show the dependent action and its unresolved slot without writing a journal, lock file, or log. [VERIFIED: docs/SPEC.md:40-51, .planning/research/ARCHITECTURE.md:308-317, .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]

### Recoverable status checkpoints

1. Validate and scan the batch. Dry-run exits from this read-only path. On write, hold a lock on a stable local identity spanning preflight, remote effects and final status. For Unix, a stable sidecar lock with `fcntl.flock` is a candidate. Locking the replaced log or journal inode breaks the serialization invariant. Keep the sidecar stable while peers may exist. Check that lock scope survives plan copies, relative path aliases, and retry in a fresh process. [CITED: https://docs.python.org/3.15/library/fcntl.html] [VERIFIED: src/incedental/parser.py:795-832, .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]
2. Commit an intent to durable local storage before starting each post. If saving intent fails, block the outbound call. A crash between intent persistence and child launch is indistinguishable from a crash after the launch, so an unverified attempted operation needs attention even if lookup is empty. Use separate operation identities for upstream creation, evidence comment and fork creation. A conclusively pre-launch failure, such as executable missing, can be distinguished if it is recorded durably. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23] [CITED: https://docs.python.org/3.15/library/subprocess.html]
3. Validate the returned identity and persist it before later writes. Otherwise leave the pending attempt unresolved. On restart, verify recorded results and reconcile pending markers before the next outbound call. On the same run, multiple clusters referencing one fork/upstream pair need a refreshed or updated mirror view so an earlier successful create is reused. Report the local guarantee explicitly because remote actors can change results outside the lock. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]
4. Store or derive the exact status checkpoint from verified remote effects. Reuse `StatusUpdate` with `anchor: str`, `expected_status_raw: str`, and `new_status: str`. Reuse `plan_status_updates` to preflight all selected anchors and `apply_status_updates` to re-read and checkpoint each complete cluster. If a process dies after replacement before noting the checkpoint, verify that every targeted anchor is at the exact intended final status and that an associated local intent and remote evidence authorize resumption. Stop on mixed or unexpected states. Treat a `LogWriteError` whose `replaced` flag is true as a visible change with uncertain durability. A repeat invocation with unchanged, verified checkpoints is a no-op. [VERIFIED: src/incedental/models.py:80-86, src/incedental/parser.py:710-731,755-759,778-832,835-870]
5. Stop on the first failure. Distinguish completed checkpoints, verified remote effects without a completed checkpoint, a failure with no established effect, and later unattempted clusters. Include opaque recovery references and validated mirror candidate URLs so an operator can resolve ambiguity. Avoid verbatim GitHub or local-input diagnostics. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]

## Don't Hand-Roll

| Problem | Reuse |
| --- | --- |
| Log decoding and preserving surrounding bytes | `parse_log`, `plan_status_updates` and `apply_status_updates`. The updater already revalidates exact expected status, preserves line endings, detects stale bytes and refuses hard links. Its existing accepted read-to-replace window stays visible in the plan. [VERIFIED: src/incedental/parser.py:650-731,778-870] |
| PII rules or fail-closed reporting | `scan_strings` and the existing location-only finding model. Keep diagnostics free of values on scanner failure. [VERIFIED: src/incedental/pii.py:132-191, src/incedental/cli.py:143-159] |
| Forge pagination and auth | GitHub CLI, with structured response validation at the local trust boundary. [CITED: https://cli.github.com/manual/gh_api] |
| CLI integration and exit convention | The top-level parser lists `"check-fork-mirrors"` and `"execute"` today, and unhandled commands emit `not implemented yet`. The existing enum defines `OK = 0`, `RUNTIME = 1`, `VALIDATION = 2`. [VERIFIED: src/incedental/cli.py:30-38,62-71,162-183, src/incedental/models.py:8-18] |

## Common Pitfalls

- An issue number can be a prefix of another number or exist in another repository. Test `#12` and `#123`, a wrong-repository qualified reference, duplicate sightings of one issue, and distinct matches split across open and closed pages. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:21]
- A subprocess exit, malformed URL, GitHub rate limit or missing marker after an attempted post cannot by itself establish zero remote effect. Keep ambiguous and verified states explicit in the journal. Treat an isolated GitHub response as data and scoped validation evidence. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23]
- A preflight based on original log bytes or a hash of the entire log incorrectly rejects unrelated appended entries. A preflight based only on expected status strings can miss a changed destination or draft. Test both the permitted append and each material change separately. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:22]
- Retrying after a second-cluster failure can violate the approved batch order even when individual posts are idempotent. Verify the full receipt and zero writes for the third cluster, then retry and verify that earlier confirmed operations stay single. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:23,47-49]

## Code Examples

Command sketches with synthetic data. Invocation should use a sequence of arguments directly and feed the approved body through stdin. [CITED: https://cli.github.com/manual/gh_api] [CITED: https://cli.github.com/manual/gh_issue_create] [CITED: https://cli.github.com/manual/gh_issue_comment]

```text
gh api --hostname github.com --method GET --paginate --slurp repos/example-org/example-repo/issues?state=all&per_page=100
gh issue create --repo github.com/example-org/example-repo --title "Approved title" --body-file -
gh issue comment 12 --repo github.com/example-org/example-repo --body-file -
```

## Environment Availability

| Dependency | Observed | How to verify Phase 05 |
| --- | --- | --- |
| `gh` | 2.106.1. Command forms checked using local help. Authentication and write access were outside the research scope. [VERIFIED: gh --version and gh help] | Inject a runner for command-level controls and add a fake executable on PATH for CLI smoke. Keep live-target validation in Phase 6. |
| Python and uv | Python 3.15.3, uv 0.13.10 and project virtual environment available. [VERIFIED: local version commands] | `uv run --locked` for reproducible local checks. |

## Validation Architecture

Use pytest 9.2.0 and the configured `[tool.pytest.ini_options]` in `pyproject.toml`. Existing fixtures include `valid_profile_dict`, `write_profile`, `valid_profile_path`, `write_log` and `sample_log`. Commands below target proposed test files and name planned verification, which should be run during execution. [VERIFIED: pyproject.toml:36-38, tests/conftest.py:12-28,42-49,62-89]

| Req ID | Behavior and failing control | Type | Planned command |
| --- | --- | --- | --- |
| GHUB-01 | Later closed page matches, exact digits and repository scope, same URL deduped, competing URLs ambiguous, malformed or failed later page blocks, optional fork makes zero GitHub calls. A first-page-only adapter loses the match. | Runner and CLI integration | `uv run --locked pytest -q tests/test_github.py tests/test_cli_github.py` |
| GHUB-02 | Preview every supported action with unchanged file bytes and no new sidecar. A PII payload in a second cluster or forced scanner failure blocks even when first cluster is clean. Remove only the leaking payload for a passing control. | Normal entry point | `uv run --locked pytest -q tests/test_execute.py tests/test_cli_github.py` |
| GHUB-03 | Body arrives unchanged over stdin, host/repo and labels match approval, local checkpoint preserves bytes outside Status, retry single-create and single-comment controls, mirror recovery, zero/duplicate markers block, same-approval contention makes at most one post, and second-cluster failure skips the third. Disable intent persistence or reconciliation in a focused negative control to show the tests catch it. | Recovery and process integration | `uv run --locked pytest -q tests/test_execute.py tests/test_execute_recovery.py tests/test_cli_github.py` |

For D-50 include revalidation of changed profile destinations, selected anchors, exact expected statuses, labels and payloads, plus an unrelated append as a passing control. For D-48 inject failure after the remote success but before response persistence, and after log replacement but before the journal checkpoint. Include a fail-before-remote control for journal persistence and a forged or wrong-issue remote identity. Source damage and fake remote effects should be confined to a scratch directory. [VERIFIED: .planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-CONTEXT.md:20-23,47-49]

Run focused tests per task, the full suite per integrated wave, and `uv run --locked pytest -q`, `uv run --locked ruff check`, `uv run --locked ruff format --check`, and `uv run --locked mypy src` before sealing. The project config enables strict mypy and TDD. Establish the new test files with each first red case using the existing framework and fixture layer. [VERIFIED: pyproject.toml:19-38, .planning/config.json:52-58, docs/SPEC.md:45-51]

## Security Domain

ASVS 5.0 categories are references for the controls applicable to this CLI. The configured gate uses `"security_enforcement": true`, `"security_asvs_level": 1`, and `"security_block_on": "high"`. [VERIFIED: .planning/config.json:52-54] [CITED: https://owasp.org/www-project-application-security-verification-standard/]

| ASVS category | Threat | Control to plan |
| --- | --- | --- |
| V1 Encoding and Sanitization | Shell/flag injection and untrusted output | Argument sequence, explicit host and repo, stdin body, bounded structured reads, and redacted diagnostics. [CITED: https://github.com/OWASP/ASVS/blob/master/5.0/en/0x10-V1-Encoding-and-Sanitization.md] |
| V2 Validation and Business Logic | Approval or active-profile drift, interrupted replay, conflicting log edits | Validate immutable inputs and exact targets, exclusive local lock, ordered journal transitions, verified remote recovery, and CAS on each checkpoint. [CITED: https://github.com/OWASP/ASVS/blob/master/5.0/en/0x11-V2-Validation-and-Business-Logic.md] |
| V14 Data Protection | PII in outgoing payloads, local recovery files or receipts | Fail closed on all outbound fields, private local journal permissions, minimal persisted metadata, and output without unscanned body content. [CITED: https://github.com/OWASP/ASVS/blob/master/5.0/en/0x23-V14-Data-Protection.md] |

## Assumptions Log and Open Questions

The tracer order, journal representation, marker syntax, and new test filenames are recommendations for planning. The public approval contract needs to describe the allowed upstream URL substitution and its preview so Phase 6 can produce the approved form. Live GitHub authorization and real fork mirror shapes are unverified in this research. Phase 6 owns the read-only validation against the actual fork and incident log. [VERIFIED: .planning/ROADMAP.md:163-170]

## Sources

- Repository evidence was checked on `08fdd913`. The Graphify index helped find the status and scanner seams, which were verified in source.
- Context7 GitHub CLI manual `/websites/cli_github_manual`. Pagination and stdin body notes were cross-checked against the installed CLI and the official public documentation.
- [GitHub CLI API manual](https://cli.github.com/manual/gh_api), [create](https://cli.github.com/manual/gh_issue_create), [comment](https://cli.github.com/manual/gh_issue_comment), [environment](https://cli.github.com/manual/gh_environment).
- [GitHub REST issues](https://docs.github.com/en/rest/issues/issues?apiVersion=2022-11-28) and [issue comments](https://docs.github.com/en/rest/issues/comments?apiVersion=2022-11-28).
- [Python subprocess](https://docs.python.org/3.15/library/subprocess.html) and [fcntl](https://docs.python.org/3.15/library/fcntl.html).
