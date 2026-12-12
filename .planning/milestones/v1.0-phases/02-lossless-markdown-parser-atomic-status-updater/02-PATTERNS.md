# Phase 2: Lossless Markdown Parser & Atomic Status Updater - Pattern Map

**Mapped:** 2026-12-06
**Files analyzed:** 11 (3 source, 8 test)
**Analogs found:** 9 / 11 with a usable in-repo analog; 2 pieces (atomic write, stdout JSON emission) have none and use RESEARCH.md patterns

All analogs below are git-tracked (`git ls-files` lists every one). Line numbers are against HEAD `a0ca0cc`.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/incedental/models.py` (modify) | model | n/a (vocabulary + records) | `src/incedental/models.py` L19-28 (`FieldRole`), `src/incedental/config.py` L17-31 (`Profile`) | exact |
| `src/incedental/parser.py` (new) | service | file-I/O + transform (read bytes → entries; plan → diff → atomic write) | `src/incedental/config.py` (`load_profile` pipeline, error classes, `_ProfileObject`) | role-match (read/validate half); write half has no analog |
| `src/incedental/cli.py` (modify) | controller | request-response | `src/incedental/cli.py` L45-73 | exact (self) |
| `tests/conftest.py` (modify) | test fixture | n/a | `tests/conftest.py` L10-54 | exact |
| `tests/test_cli.py` (modify, Pitfall 10) | test | request-response | itself L15, L79-121 | exact |
| `tests/test_parser_lines.py` (new) | test | transform | `tests/test_profile_edge_inputs.py` | role-match |
| `tests/test_parser_entries.py` (new) | test | transform | `tests/test_profile_edge_inputs.py` | role-match |
| `tests/test_parser_fields.py` (new) | test | transform | `tests/test_profile_edge_inputs.py` | role-match |
| `tests/test_apply_status.py` (new) | test | request-response (updates JSON in, JSON out) | `tests/test_cli.py` (in-process `main` + capsys) | role-match |
| `tests/test_atomic_write.py` (new) | test | file-I/O | `tests/test_cli.py` L317-336 (monkeypatch seams), `tests/test_profile_edge_inputs.py` L92-97 (real fs object in `tmp_path`) | partial |
| `tests/test_cli_parse.py` (new) | test | request-response (subprocess) | `tests/test_cli.py` L32-40, L79-93, L224-233 | exact |

## Pattern Assignments

### `src/incedental/models.py` (model)

**Analog:** same file, L1-28. Add `StatusKind` and `ConflictReason` (D-21, D-34) as `StrEnum` exactly like `FieldRole`:
```python
from enum import IntEnum, StrEnum

class FieldRole(StrEnum):
    """Canonical roles a profile's ``fields`` mapping assigns log labels to."""

    STATUS = "status"
    VERSION = "version"
```
Hyphenated value: `WONT_FIX = "wont-fix"`. Docstring per class; members upper-case.

**Record dataclasses** (`IncidentEntry`, `ParseResult`, `StatusUpdate`, `Conflict`, `ApplyResult` — names are discretion) copy `config.py` L17-31:
```python
@dataclass(frozen=True, slots=True)
class Profile:
    """One project's validated configuration."""

    name: str
    fields: Mapping[FieldRole, str]
    fork_repo: str | None
    pii_patterns: tuple[str, ...]
```
Conventions to keep: `tuple[...]` not `list` for sequences, `Mapping` wrapped in `MappingProxyType` for dicts (config.py L416-418; immutability is tested in `tests/test_profile_edge_inputs.py` L114-122), `X | None` for optional. `extra_fields` (D-19) → `Mapping[str, str]` built with `MappingProxyType`.

---

### `src/incedental/parser.py` (service, file-I/O + transform)

**Analog:** `src/incedental/config.py`

**Module header + imports** (L1-14): one-line module docstring, stdlib imports sorted (ruff `I`), then `from incedental.models import ...`. Parser needs `hashlib`, `json`, `os`, `re`, `stat`, `tempfile`, `unicodedata`, `difflib`, `dataclasses`, `pathlib.Path`.

**Error classes** (L34-50) — copy the two-class split for log reading vs content validation:
```python
class ProfileError(Exception):
    """The profile was read but is malformed or invalid.

    Each entry in ``problems`` has the form ``{key path}: {problem}``.
    """

    def __init__(self, problems: tuple[str, ...]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class ProfileReadError(Exception):
    """The profile file could not be read at all."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
```
Map: unreadable `log_path` / `--updates` → `*ReadError` → exit 1 (D-09, D-33); D-17 heading, D-20 duplicate label, D-31 unclosed fence, non-UTF-8 log, bad `--updates` shape → problems-tuple error → exit 2. Problem strings name the line number (D-17/D-20/D-31) or byte offset (D-25).

**Module constants** (L53-90): named, typed, upper-case; regexes precompiled with `re.Pattern[str]` annotation and a comment saying what they match:
```python
# GitHub owners: 1-39 characters, hyphens only between alphanumerics.
REPO_PATTERN: re.Pattern[str] = re.compile(
    r"(?=[A-Za-z0-9-]{1,39}/)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/[A-Za-z0-9._-]{1,100}"
)
VERSION_PATTERN: re.Pattern[str] = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
```
`VERSION_PATTERN` is `fullmatch`-only (L189); D-22 needs a `search`-style variant for `@org/pkg 1.23.0` — define a new constant rather than changing this one. `REPO_PATTERN` is reusable for the `owner/name#N` shorthand in D-23 (escape `profile.upstream_repo` with `re.escape` instead).

**Read + decode with byte offset** (L358-364, L378-390):
```python
    try:
        raw = _read_capped(path)
    except OSError as exc:
        raise ProfileReadError(exc.strerror or str(exc)) from exc
    except ValueError as exc:
        # The path holds a NUL byte.
        raise ProfileReadError(str(exc)) from exc
    ...
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProfileError((f"(root): not valid UTF-8 at byte {exc.start}",)) from exc
```
Same shape for the log (D-25: `exc.start` is the byte offset) and for `--updates`. `_read_capped` (non-blocking open so a FIFO does not hang, size cap) is the model for reading `--updates`; whether the log also gets a cap is discretion (not decided in CONTEXT).

**Hostile JSON for `--updates`** (L95-105, L391-401) — reuse, per RESEARCH "Don't Hand-Roll":
```python
class _ProfileObject(dict[str, object]):
    """A decoded JSON object that remembers keys it saw more than once."""

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: dict[str, None] = {}
        for key, value in pairs:
            if key in self:
                duplicates[key] = None
            self[key] = value
        self.duplicate_keys: tuple[str, ...] = tuple(duplicates)
```
```python
    try:
        document = json.loads(
            text, object_pairs_hook=_ProfileObject, parse_constant=_reject_constant
        )
    except json.JSONDecodeError as exc:
        raise ProfileError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
    except RecursionError as exc:
        raise ProfileError((f"{ROOT_PATH}: JSON nesting is too deep",)) from exc
    except ValueError as exc:
        # The int-string digit limit (sys.int_info.default_max_str_digits).
        raise ProfileError((f"{ROOT_PATH}: integer literal is too long",)) from exc
```
`_ProfileObject`, `_reject_constant` (L354-355) and `_json_type_name` (L108-119) are private to `config.py`: either import them (they are underscore-private — planner's call) or promote them; do not copy-paste. The same `RecursionError`/`ValueError` guard applies to the D-22 backtick-JSON version value (RESEARCH Pitfall 6).

**Shape checks, collect-all** (L122-133, L343-351): checkers append `f"{path}: expected a string, got {_json_type_name(value)}"` to a shared `problems: list[str]`; never raise on first problem. Use paths like `updates[3].anchor` for D-33 stderr lines. Per-update semantic problems (D-27/D-34) are `Conflict` records, not stderr problems.

**Backstop** (L402-408): unexpected `ValueError`/`RecursionError`/`Warning` inside validation becomes one problem, not a traceback:
```python
    try:
        problems = list(_schema_problems(document))
        ...
    except (ValueError, RecursionError, Warning) as exc:
        raise ProfileError((UNVALIDATED_PROBLEM,)) from exc
    if problems:
        raise ProfileError(tuple(problems))
```

**int() digit-limit guard** (L188-197) — copy into `version_norm` parsing if it ever converts to int (D-22 emits a string, so likely unneeded):
```python
    try:
        major, minor, patch = (int(part) for part in match.groups())
    except ValueError:
        # int() refuses more digits than sys.get_int_max_str_digits() allows.
        return None
```

**Core parse / anchor / fields / version / URL / diff logic:** no in-repo analog. Use RESEARCH.md Patterns 1-7 (lines 156-245): `split_lines` (L156-172), fence state (L174-190), anchor + golden vector `a4eba87b` (L192-203), fields (L205-213), version shapes (L215-229), URLs (L231-238), rewrite/diff + no-EOL fix (L240-244, Pitfall 3 L298-299).

**Atomic write:** no analog (nothing in the repo writes files). Use RESEARCH.md Pattern 8 (L246-271) verbatim as the starting point, plus D-32 `st_nlink > 1` refusal before `mkstemp`.

---

### `src/incedental/cli.py` (controller, request-response)

**Analog:** same file.

**Subparser registration** (L45-52) — today every subcommand is registered bare in a loop; `apply-status` needs its own arguments, so keep the loop and add arguments to the returned subparser:
```python
def build_parser() -> argparse.ArgumentParser:
    """Build the top-level parser with its required ``--config`` and subcommands."""
    parser = _Parser(prog="incedental", color=False)
    parser.add_argument("--config", required=True, metavar="PATH")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in SUBCOMMANDS:
        subparsers.add_parser(name, color=False)
    return parser
```
`--updates` → `required=True, metavar="PATH"` (same style as `--config`); `--write` → `action="store_true"`. Subparsers must keep `color=False` (tested at `tests/test_cli.py` L350-354) and inherit `_Parser` so usage errors exit 1 (check: `add_subparsers` uses the parent's class by default).

**Failure reporting** (L55-62) — copy for log/updates errors:
```python
def _report_profile_failure(config: str, error: ProfileError | ProfileReadError) -> int:
    prefix = f"incedental: profile {_escaped(config)}"
    if isinstance(error, ProfileReadError):
        sys.stderr.write(f"{prefix}: cannot read: {_escaped(error.reason)}\n")
        return ExitCode.RUNTIME
    for problem in error.problems:
        sys.stderr.write(f"{prefix}: {_escaped(problem)}\n")
    return ExitCode.VALIDATION
```
Every log-derived string written to stderr goes through `_escaped` (L27-34); headings are untrusted.

**Dispatch** (L65-73) — replace the stub line for `parse`/`apply-status` only; other subcommands keep the stub:
```python
    args = build_parser().parse_args(argv)
    try:
        load_profile(Path(args.config))
    except (ProfileError, ProfileReadError) as error:
        return _report_profile_failure(args.config, error)
    sys.stderr.write(f"incedental: {args.command}: not implemented yet\n")
    return ExitCode.RUNTIME
```
Keep the returned `Profile` (currently discarded). Return `ExitCode` members, never bare ints.

**Stdout JSON:** no analog — no command prints to stdout yet. Emit one `json.dumps(obj)` + `"\n"` with default `ensure_ascii=True` (RESEARCH Pitfall 9, L314-315) and `"schema_version": 1` first (D-05, D-28).

---

### `tests/conftest.py` (fixture)

**Analog:** same file L10-54. The profile's `log_path` is already `tmp_path / "incidents.md"` (L14) and `fields` already maps the seven roles (L28-36), so a new fixture only needs to write log bytes there:
```python
@pytest.fixture
def write_profile(tmp_path: Path) -> Callable[[object], Path]:
    def _write(data: object) -> Path:
        path = tmp_path / "profile.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    return _write
```
New fixture copies this factory shape (`write_log(data: bytes) -> Path` using `write_bytes`), plus a synthetic sample-log constant (D-30: no real-log text). CRLF variant: `.replace(b"\n", b"\r\n")` (RESEARCH Wave 0). Note `upstream_repo` is `example-org/example-repo` (L15) — D-23 fixtures must use that repo in issue URLs.

---

### `tests/test_cli.py` (modify)

Retarget the stub tests (RESEARCH Pitfall 10): `PARSE_STUB_LINE` (L15), `test_parse_stub_reached_through_module_entrypoint` (L79-85), `..._console_script` (L88-93), `..._not_reached_when_profile_is_missing` (L96-100), and drop `"parse"`/`"apply-status"` from the parametrize list at L103-114 (or retarget to `cluster`). Many other tests pass `"parse"` only as a vehicle to reach profile loading (L160-347); those still work because profile errors exit before dispatch — leave them. `test_stub_not_reached_when_profile_is_malformed` (L124-130) iterates `SUBCOMMANDS`; with `apply-status --updates` required, invoking it bare becomes a usage error (exit 1, not 2) — this test will break and needs `--updates` supplied or `apply-status` handled separately.

---

### `tests/test_parser_lines.py`, `tests/test_parser_entries.py`, `tests/test_parser_fields.py` (test, transform)

**Analog:** `tests/test_profile_edge_inputs.py`

**Header** (L1-20): one-line module docstring naming the concern; named constants for every expected diagnostic string and exit code:
```python
"""Profile inputs at the edges of the path, JSON and regex rules."""

import os
...
import pytest

from incedental.cli import main
from incedental.config import ProfileError, load_profile

CHILD_TIMEOUT_SECONDS = 30
VALIDATION_EXIT = 2
RUNTIME_EXIT = 1
REPO_PROBLEM = "upstream_repo: must be in owner/name form"
```

**Exact-diagnostic assertion** (L100-111) — assert the full problem text, and that it is one line:
```python
@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_standard_json_constant_is_a_syntax_problem(tmp_path: Path, constant: str) -> None:
    path = tmp_path / "profile.json"
    path.write_text(f'{{"name": {constant}}}', encoding="utf-8")
    assert _problems(path) == (f"(root): {constant} is not valid JSON",)


def test_nul_in_config_path_is_a_read_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", "a\x00b", "parse"]) == RUNTIME_EXIT
    err = capsys.readouterr().err
    assert err.startswith("incedental: profile a\\x00b: cannot read: ")
    assert err.count("\n") == 1
```
**Immutability check** (L114-122) — reuse for `IncidentEntry` (`FrozenInstanceError`, `not hasattr(x, "__dict__")`).

Losslessness test body: RESEARCH.md "Code Examples" (L320-334). Must-trip/must-pass pairs per guard: RESEARCH.md Validation table (L383-405). Test names describe behaviour (user rule), one scenario per test.

---

### `tests/test_apply_status.py` (test, request-response)

**Analog:** `tests/test_cli.py` — in-process `main([...])` with `capsys` (L115-121, L158-163):
```python
def test_missing_profile_file_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "absent.json"
    assert main(["--config", str(path), "parse"]) == 1
    captured = capsys.readouterr()
    assert captured.err == f"incedental: profile {path}: cannot read: No such file or directory\n"
    assert captured.out == ""
```
For JSON output: `json.loads(captured.out)` and assert `conflicts[i]["reason"]` against the `ConflictReason` value (D-34), plus file bytes unchanged (all-or-nothing, D-27). Hostile-`--updates` cases (nesting depth, lone surrogate) copy the "no traceback" shape at L236-242:
```python
    result = _run([sys.executable, "-m", "incedental", "--config", str(path), "parse"])
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: (root): JSON nesting is too deep\n"
    assert "Traceback" not in result.stderr
```
`JSON_NESTING_DEPTH = 200_000` constant at L19.

---

### `tests/test_atomic_write.py` (test, file-I/O)

**Partial analogs.** Seam patching with `monkeypatch.setattr("<module>.<name>", ...)` and a raiser factory (`tests/test_cli.py` L62-66, L317-336):
```python
def _raiser(error: type[Exception]) -> Callable[..., NoReturn]:
    def raise_error(*_args: object) -> NoReturn:
        raise error(BACKSTOP_SENTINEL)

    return raise_error
...
    monkeypatch.setattr(target, _raiser(error))
```
Use for `os.replace` raising `OSError` (temp cleanup), a spy on `os.fsync` that appends to the target (stale_file), and a spy on `tempfile.mkstemp` asserting `dir == target.parent` (RESEARCH Pitfall 8). Patch `incedental.parser.os.replace` style targets only if `parser.py` imports modules (`import os`), not names — keep `import os` / `import tempfile` in `parser.py` so these seams exist.

Real filesystem objects in `tmp_path` (`tests/test_profile_edge_inputs.py` L92-97 uses `os.mkfifo`): same approach for `symlink_to`, `os.link` (D-32 hard_links), `chmod(0o640)`. Root-skip for the `0o444` dry-run case: no analog; use `pytest.mark.skipif(os.geteuid() == 0, reason=...)`.

---

### `tests/test_cli_parse.py` (test, subprocess)

**Analog:** `tests/test_cli.py` L32-40 and L79-93:
```python
def _run(command: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=STUB_TIMEOUT_SECONDS,
        env=env,
    )
```
```python
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "parse"]
    )
    assert result.returncode == 1
    assert result.stdout == ""
```
Change the expectations to exit 0 with `json.loads(result.stdout)["schema_version"] == 1`. Env changes go on the subprocess (`env=`), never `os.environ` (L43-59 helpers show the pattern).

## Shared Patterns

### Collect-all problems, one stderr line each
**Source:** `src/incedental/config.py` L122-133, L329-351; `src/incedental/cli.py` L55-62
**Apply to:** parse errors (D-17, D-20, D-31 — decide whether a parse stops at the first or collects all; CONTEXT only mandates collect-all for `conflicts[]`), `--updates` shape errors (D-33), `conflicts[]` (D-27).

### Hostile input exits 2, never a traceback
**Source:** `src/incedental/config.py` L391-408; tests `tests/test_cli.py` L224-314 (each asserts `"Traceback" not in result.stderr`)
**Apply to:** log decode, `--updates` JSON, backtick-JSON version values, `new_status` with lone surrogates.

### Stderr escaping
**Source:** `src/incedental/cli.py` L22-34 (`_escaped`, `UNSAFE_CHAR_CATEGORIES`)
**Apply to:** every stderr line that quotes a heading, anchor, label or path.

### Exit codes
**Source:** `src/incedental/models.py` L6-16 (`ExitCode.OK/RUNTIME/VALIDATION`)
**Apply to:** all CLI return paths; read errors → `RUNTIME`, validation/conflict → `VALIDATION`.

### Lint/type gates
**Source:** `pyproject.toml` L19-39 — ruff line-length 100, rules `E F I UP B SIM PTH RUF S ANN` (tests ignore `S101 S603 ANN`), mypy `strict` + `warn_unreachable`. `PTH` means `pathlib` over `os.path` except where no Path API exists (`os.replace`, `os.fsync`, `os.open` are fine). Python 3.15: `except A, B:` unparenthesised form is used in `config.py` L220, L278.

## No Analog Found

| File / piece | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `parser.py` write half (`write_atomically`) | service | file-I/O (write) | Nothing in the repo writes files; use RESEARCH.md Pattern 8 (L246-271) |
| `parser.py` line state machine, anchors, diff | service | transform | No Markdown/text processing exists; use RESEARCH.md Patterns 1-7 (L156-245) |
| CLI stdout JSON emission | controller | request-response | No subcommand prints stdout yet; use `json.dumps` default `ensure_ascii=True` (RESEARCH Pitfall 9) |

## Metadata

**Analog search scope:** `src/incedental/`, `tests/`, `pyproject.toml` (all tracked Python in the repo: 13 files, 1,998 lines)
**Files scanned:** 5 read in full (cli.py, models.py, config.py, conftest.py, test_cli.py), 2 in excerpts (test_profile_edge_inputs.py, pyproject.toml), 3 grepped for test names only
**Pattern extraction date:** 2026-12-06
