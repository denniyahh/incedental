# Phase 04: Issue Template Renderer & Fail-Closed PII Guard - Pattern Map

**Mapped:** 2026-12-10
**Files analyzed:** 6 new/modified files
**Analogs found:** 6 / 6

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `src/incedental/template.py` | service | file-I/O, transform | `src/incedental/parser.py` | role + flow |
| `src/incedental/pii.py` | service | transform, file-I/O | `src/incedental/config.py` | flow + security pattern |
| `src/incedental/cli.py` | controller | request-response, file-I/O | `src/incedental/cli.py` | exact, modify in place |
| `tests/test_template.py` | test | file-I/O, transform | `tests/test_profile_hardening.py` | role + security flow |
| `tests/test_pii.py` | test | transform, file-I/O | `tests/test_profile_hardening.py` | role + security flow |
| `tests/test_cli.py` | test | request-response | `tests/test_cli.py` | exact, modify in place |

`src/incedental/models.py` is not a planned edit: research says to put a contract there only if it is genuinely shared beyond one module. Keep renderer and scanner-only dataclasses in their owning modules.

## Pattern Assignments

### `src/incedental/template.py` (service; file-I/O, transform)

**Primary analog:** `src/incedental/parser.py`

**Imports and typed state pattern** (`src/incedental/parser.py:12-18`, `276-305`):

```python
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from incedental.config import Profile, _json_type_name, _ProfileObject, _read_capped

@dataclass(slots=True)
class _Field:
    label: str
    line: int
    parts: list[str]
```

Copy the local typed-state approach: private slotted dataclasses for parser state, module constants for limits and fixed diagnostics, and public functions with typed return values. Do not add a parser framework or runtime dependency.

**Read/validation error split** (`src/incedental/parser.py:101-132`):

```python
class InputError(Exception):
    def __init__(self, problems: tuple[str, ...]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems

class InputReadError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason

def read_input(path: Path, cap: int) -> bytes:
    try:
        data = _read_capped(path, cap)
    except OSError as exc:
        raise InputReadError(exc.strerror or str(exc)) from exc
    if len(data) > cap:
        raise InputError((OVERSIZED_INPUT_PROBLEM.format(cap=cap),))
    return data
```

Use the same distinction for template access: inaccessible checkout, escape, non-file, or read failure is runtime; readable but unsupported form syntax returns the complete fallback result. Resolve the checkout and target strictly, verify `target.is_relative_to(checkout)`, then read the resolved target.

**Whole-input state-machine verdict** (`src/incedental/parser.py:439-467`, `470-509`):

```python
headings, fences, problems = _scan_entries(texts)
entries: list[IncidentEntry] = []
for (start, anchor), end in zip(headings, ends, strict=False):
    entry, entry_problems = _entry(texts, start, end, anchor, label_roles, fences, repo)
    entries.append(entry)
    problems.extend(entry_problems)
if problems:
    raise InputError(tuple(text for _, text in sorted(problems, key=lambda problem: problem[0])))
return ParseResult(lines=lines, entries=tuple(entries))
```

Parse into a typed intermediate form and decide accepted form versus complete fallback only after the final line. Copy the explicit fence/block state shape; never emit a successfully parsed prefix after an unsupported or malformed construct.

**Output construction** (`src/incedental/parser.py:532-539`):

```python
return {
    "schema_version": SCHEMA_VERSION,
    "log_path": str(log_path),
    "entry_count": len(result.entries),
    "entries": [_entry_output(entry) for entry in result.entries],
}
```

Build one ordered versioned dictionary in the module. The renderer should return data; the CLI owns serialization and streams.

---

### `src/incedental/pii.py` (service; transform, file-I/O)

**Primary analog:** `src/incedental/config.py`; reuse `read_input` from `src/incedental/parser.py` for the file adapter.

**Frozen public contract and private decoded type** (`src/incedental/config.py:17-31`, `95-105`):

```python
@dataclass(frozen=True, slots=True)
class Profile:
    pii_patterns: tuple[str, ...]

class _ProfileObject(dict[str, object]):
    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: dict[str, None] = {}
        for key, value in pairs:
            if key in self:
                duplicates[key] = None
            self[key] = value
        self.duplicate_keys = tuple(duplicates)
```

Use frozen, slotted dataclasses for scanner subjects/findings/results. Preserve duplicate JSON members with an ordered pairs type, and scan both keys and string values so overwritten duplicates cannot bypass scanning.

**Privacy-safe regex compilation** (`src/incedental/config.py:233-262`):

```python
def _regex_problem(pattern: str) -> str | None:
    with warnings.catch_warnings(action="error", category=FutureWarning):
        re.purge()
        try:
            re.compile(pattern)
        except re.error as exc:
            return "" if exc.pos is None else f" at position {exc.pos}"
        except OverflowError, RecursionError, ValueError:
            return ""
        except FutureWarning:
            return " (ambiguous syntax)"
    return None
```

Compile profile expressions exactly as supplied. Diagnostics identify only the profile index/rule id and safe position; never include the pattern, `match.group()`, adjacent text, or an exception message that may contain source. Reject empty-matching profile patterns before scanning.

**Strict JSON decode and fail-closed mapping** (`src/incedental/config.py:421-442`):

```python
document = json.loads(
    text, object_pairs_hook=_ProfileObject, parse_constant=_reject_constant
)
...
except json.JSONDecodeError as exc:
    raise ProfileError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
except RecursionError as exc:
    raise ProfileError((f"{ROOT_PATH}: JSON nesting is too deep",)) from exc
...
if problems:
    raise ProfileError(tuple(problems))
```

Decode `.json` inputs before traversal; malformed JSON, invalid UTF-8, recursion, matching, or traversal failure must raise a typed failure and must not return `passed: true`. Plain-text files become one subject. The reusable core accepts already-rendered `(location, text)` subjects so Phase 5 can call it without file serialization.

**Bounded input** (`src/incedental/config.py:389-398`, `src/incedental/parser.py:117-132`): read only `cap + 1`, then reject oversize. Do not use `Path.read_text()` for the command input.

---

### `src/incedental/cli.py` (controller; request-response, file-I/O)

**Analog:** modify the existing file in place.

**Argument registration** (`src/incedental/cli.py:60-68`):

```python
commands = {name: subparsers.add_parser(name, color=False) for name in SUBCOMMANDS}
commands["apply-status"].add_argument("--updates", required=True, metavar="PATH")
commands["apply-status"].add_argument("--write", action="store_true")
```

Add the required positional file only to `commands["pii-check"]`; `render-template` takes no extra argument.

**Thin adapter and exit routing** (`src/incedental/cli.py:81-102`):

```python
def _run_parse(profile: Profile, *, cluster: bool = False) -> int:
    try:
        result = parse_log(read_input(profile.log_path, MAX_LOG_BYTES), profile)
    except (InputError, InputReadError) as error:
        return _report_input_failure("log", str(profile.log_path), error)
    sys.stdout.write(json.dumps(output, ensure_ascii=True) + "\n")
    return ExitCode.OK
```

Create one `_run_*` adapter per command. It loads/decodes, calls the module function, prints exactly one ASCII JSON line only when the contract allows it, and maps typed failures to `RUNTIME` or `VALIDATION`. A PII hit is `VALIDATION`; a scanner exception is nonzero with no passing verdict.

**Dispatch seam** (`src/incedental/cli.py:126-138`): add explicit branches for both commands before the remaining stub. Keep profile loading ahead of dispatch.

---

### `tests/test_template.py` (test; file-I/O, transform)

**Analog:** `tests/test_profile_hardening.py`

**Exact diagnostic helper** (`tests/test_profile_hardening.py:50-72`):

```python
def _problem_lines(result: subprocess.CompletedProcess[str], count: int) -> list[str]:
    assert result.returncode == VALIDATION_EXIT
    assert "Traceback" not in result.stdout + result.stderr
    assert result.stderr.count("\n") == count
    lines = result.stderr.splitlines()
    assert len(lines) == count
    return lines
```

Build focused fixture helpers for a representative Issue Form, then pair each must-fallback/must-error input with a supported must-render form. Assert complete fallback rather than missing individual fields. For symlink containment, pair an escaping symlink with a real file strictly inside the resolved checkout.

**Boundary pair pattern** (`tests/test_profile_hardening.py:196-218`): test just over the cap, exactly at the cap, and an unbounded input. Apply the same shape to template reads.

---

### `tests/test_pii.py` (test; transform, file-I/O)

**Analog:** `tests/test_profile_hardening.py`

**Sensitive-input privacy assertion** (`tests/test_profile_hardening.py:137-160`):

```python
valid_profile_dict["pii_patterns"] = [pattern]
...
assert "Traceback" not in result.stderr
assert json.loads(result.stdout) == [expected, expected, expected]
```

For every built-in detector, configured regex, encoding, and outbound JSON surface, pair a planted must-trip case with a clean must-pass case. On a hit or injected scanner/traversal failure, assert the intended rule/diagnostic and assert the planted value is absent from both stdout and stderr. Also assert the fixed `<REDACTED>` marker and opaque target, not source snippets.

Use subprocess tests only for process/resource behavior; use direct scanner calls for detector matrices and injected failures. Patch the narrow matching/traversal seam, then run the same subject through the unpatched path as the opposite control.

---

### `tests/test_cli.py` (test; request-response)

**Analog:** modify the existing file in place.

**Real process helper and success contract** (`tests/test_cli.py:44-52`, `130-145`):

```python
def _run(command: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False,
                          timeout=STUB_TIMEOUT_SECONDS, env=env)

assert result.returncode == 0
assert result.stderr == ""
assert result.stdout.endswith("}\n")
assert json.loads(result.stdout) == expected
```

Replace only `render-template` and `pii-check` in the stub parametrization at `tests/test_cli.py:575-590`; keep `check-fork-mirrors` and `execute` as stubs. Add command-specific success, hit/fallback, malformed input, missing input, and privacy assertions. Keep the existing malformed-profile-before-dispatch control at `tests/test_cli.py:593-602`.

**Failure contract** (`tests/test_cli.py:548-561`, `717-730`): assert exact exit code, empty stdout where no result is allowed, no traceback, and absence of the sensitive marker from stderr.

## Shared Patterns

### Read failure versus validation failure

**Sources:** `src/incedental/parser.py:101-132`, `src/incedental/cli.py:71-88`

Unreadable paths map to runtime exit 1; readable but invalid/unsafe content and PII hits map to validation exit 2. Preserve typed exceptions until the CLI boundary.

### Fixed, escaped diagnostics

**Sources:** `src/incedental/config.py:233-262`, `src/incedental/cli.py:41-49`, `71-88`

Diagnostics are one line, control characters are escaped, and regex/source content is excluded. PII output may contain rule id, logical location, line/column, opaque target, and exactly `<REDACTED>`—nothing derived from the match.

### Deterministic versioned JSON

**Sources:** `src/incedental/parser.py:512-539`, `src/incedental/cli.py:91-102`

Construct dictionaries in contract order in the service module, serialize once at the CLI with `ensure_ascii=True`, append one newline, and keep diagnostics on stderr.

### Paired safety controls

**Sources:** `tests/test_profile_hardening.py:123-160`, `196-218`; `tests/test_cli.py:350-385`

Every must-trip case needs the same path through a must-pass input. Assert the specific rule/diagnostic and the absence of planted text; an exit code alone is insufficient.

### Existing SAFE-03 regression targets

Run, but do not modify unless a regression requires it: `tests/test_parser_entries.py`, `tests/test_atomic_write.py`, and `tests/test_write_guards.py`. Their parser fence and atomic-write controls remain the established patterns.

## No Analog Found

No planned file lacks a usable repository analog. The exact Issue Form YAML subset, built-in PII detector catalog, scaffold JSON shape, and stable rule/fallback identifiers have no existing implementation; take those contracts from `04-RESEARCH.md` and the locked D-42 through D-47 decisions rather than inventing behavior from an analog.

## Metadata

**Analog search scope:** `src/incedental/`, `tests/`; Graphify query first, then five tracked analog files.
**Tracked-source gate:** all named analogs were confirmed by `git ls-files`.
**Files scanned:** 5 analog files plus phase context and research.
**Pattern extraction date:** 2026-12-10
