# Phase 05 — GitHub CLI Wrapper, Plan Executor & Unified CLI Pattern Map

- **Mapped** 2026-12-10
- **Source revision** `08fdd913`, matching the Graphify index
- **Files classified** 9
- **Files with an analog** 8 of 9

## File Classification

Proposed paths follow the Phase 05 research. The planner can keep the approved-plan reader and execution journal in the executor module until their responsibilities warrant separate files.

| File | Role | Data flow | Closest tracked analog | Match |
| --- | --- | --- | --- | --- |
| `src/incedental/cli.py` | Controller | Request-response | `src/incedental/cli.py` | Exact |
| `src/incedental/github.py` | Service | Request-response | `scripts/audit-dependencies.py`, `src/incedental/parser.py` | Partial |
| `src/incedental/executor.py` | Service | Batch and file I/O | `src/incedental/parser.py`, `src/incedental/pii.py` | Partial |
| Journal storage, if a separate `src/incedental/journal.py` is warranted | Utility | File I/O | `src/incedental/parser.py` | Partial for replacement |
| `tests/test_github.py` | Test | Request-response | `tests/test_cli.py` | Partial for subprocess coverage |
| `tests/test_execute.py` | Test | Batch and file I/O | `tests/test_atomic_write.py`, `tests/test_pii.py` | Partial |
| `tests/test_execute_recovery.py` | Test | Batch and file I/O | None for an ambiguous remote effect or a cross-process approval lock | New |
| `tests/test_cli_github.py` | Test | Request-response | `tests/test_cli.py`, `tests/conftest.py` | Exact for CLI setup and assertions |
| `docs/SPEC.md` | Documentation | Command and input contract | `docs/SPEC.md` | Exact |

## Pattern Assignments

### CLI wiring and receipt status

`src/incedental/cli.py:62-71` configures flags after creating the named subparsers. Follow the explicit write opt-in and the loaded-profile handler dispatch at `src/incedental/cli.py:162-183`.

```python
commands["apply-status"].add_argument("--updates", required=True, metavar="PATH")
commands["apply-status"].add_argument("--write", action="store_true")
```

`src/incedental/cli.py:143-159` demonstrates safe error text, JSON stdout, and nonzero results for findings or a scanner failure. Use `ExitCode` from `src/incedental/models.py:8-18` for the process exit while preserving a structured receipt for execution failures. `tests/test_cli.py:760-787` exercises the two current stubs and malformed-profile ordering. Replace the stub expectations as the commands land and supply the new required arguments to the existing malformed-profile cases. Both normal entry points share the same dispatch through `pyproject.toml:9-10` and `src/incedental/__main__.py`.

### GitHub subprocess and issue-reference matching

`scripts/audit-dependencies.py:19-33` resolves a named executable, captures its output, bounds execution, and translates start/timeout errors without emitting raw subprocess arguments.

```python
return subprocess.run(  # noqa: S603 - fixed tools and arguments
    [executable, *args],
    capture_output=True,
    encoding="utf-8",
    check=False,
    timeout=timeout,
)
```

Keep the argument list and timeout for `gh`. Add non-interactive behavior, explicit host and repository targets, exact stdin for `--body-file -`, strict read/response validation and a distinct ambiguous-write state. The audit runner has no operation journal and its generic timeout cannot prove a GitHub post failed.

`src/incedental/parser.py:222-241` is the existing syntax analog for repository-specific references. It builds case-insensitive patterns for `https://github.com/{repo}/issues/{ISSUE_NUMBER}` and `owner/name#{ISSUE_NUMBER}`, then deduplicates numeric matches. Mirror candidates need their own validated fork issue identity and every supported legacy title form must have explicit scope and digit boundaries. Verify the existing reference cases before factoring shared code. `src/incedental/config.py:210-214` enforces `owner/name` and rejects special repo path segments.

### Approved-plan inputs and outbound scan

Reuse `read_input` at `src/incedental/parser.py:117-132` with a plan byte cap and `require_regular=True`, as `pii-check` does at `src/incedental/cli.py:143-153`. The updates loader provides the shape pattern for strict UTF-8, duplicate keys and non-JSON constants in `src/incedental/parser.py:550-570`, then validates the decoded object before constructing typed records in `src/incedental/parser.py:623-646`.

```python
return json.loads(
    text, object_pairs_hook=_ProfileObject, parse_constant=_reject_updates_constant
)
```

Use the validated `Profile` fields at `src/incedental/config.py:18-32` and `src/incedental/config.py:447-463`. Strict plan validation needs action-specific fields and cross-cluster uniqueness checks. Use the public `ScanSubject(location, text)` and `scan_strings(subjects, profile.pii_patterns)` contracts at `src/incedental/pii.py:104-121` and `src/incedental/pii.py:180-191`. Construct subjects from the concrete outbound arguments or bodies, with opaque location names. Treat a finding and a `ScanError` as stops. For a mirror of an issue created in the same run, scan the approved shape during preflight and its resolved strings before the mirror post.

### Per-cluster status checkpoints and recovery storage

Use `StatusUpdate` at `src/incedental/models.py:80-86`. Use `plan_status_updates` at `src/incedental/parser.py:710-731` for in-memory CAS checks and `apply_status_updates` at `src/incedental/parser.py:835-870` for each final cluster checkpoint. The latter rereads, reparses, checks all requested lines, and writes only when the bytes change.

```python
data = read_input(profile.log_path, MAX_LOG_BYTES)
result = parse_log(data, profile)
new_lines, conflicts = plan_status_updates(result, updates)
```

`src/incedental/parser.py:795-832` supplies the same-directory temp, sync, replace, and directory-sync sequence. Its `write_atomically` function assumes an existing log with expected bytes and mode. Plan first creation and validation of a private journal independently. A lock must remain on a stable local object while journal and log inodes are replaced. Record intent and a validated recovery marker before sending; retain pending state if an uncertain attempt cannot be verified. Preserve the distinction signaled by `LogWriteError.replaced` at `src/incedental/parser.py:747-759` when checkpoint bytes are visible but directory sync failed.

### Offline seams and operator documentation

`tests/conftest.py:12-28` and `tests/conftest.py:42-89` provide a neutral profile, JSON writers, a temporary log and a synthetic fixture. Use the bounded `subprocess.run` test helper shape at `tests/test_cli.py:45-53` for real-process entry-point coverage and a fake executable that can count effects across invocations. Use an injected runner for the precise argv, stdin and page-decoding cases. No existing test double simulates a successful remote post followed by a lost response.

`tests/test_atomic_write.py:161-175` injects replacement failure; `tests/test_write_guards.py:90-105` changes only the underlying log between read and replace. `tests/test_pii.py:189-200` restores the scanner after a deliberate traversal failure and then checks the same clean input. Apply that one-variable control pattern to journal persistence, zero or multiple recovery matches, scanner failure and bounded lock contention. Verify the remote effect count, log bytes, checkpoint receipts and unattempted actions.

`docs/SPEC.md:45-51` and `docs/SPEC.md:99-123` supply the existing dry-run, approval and mutation vocabulary. Document the approved-plan example and receipts next to the CLI contract so Phase 06 can use the same authority and recovery inputs.

## Shared Patterns

- Load the profile once through the normal CLI, validate bound destinations against it, and keep host selection explicit in the adapter.
- Preserve the order of approved clusters and use the existing status updater as the only writer of the incident log.
- Serialize diagnostics using fixed messages, rule IDs, opaque locations and validated remote identities. Keep raw draft text, subprocess output and local path identity out of outbound content and failure receipts.

## No Analog Found

No tracked feature implements exhaustive GitHub pagination, verifies a remote operation after an ambiguous write, or locks execution by approval across processes. Use `05-RESEARCH.md` for those contracts and use fake `gh` tests to establish their behavior before any live target validation.
