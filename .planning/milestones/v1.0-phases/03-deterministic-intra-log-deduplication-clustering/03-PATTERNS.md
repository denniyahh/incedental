# Phase 03: Deterministic Intra-Log Deduplication & Clustering - Pattern Map

**Mapped:** 2026-12-09  
**Files analyzed:** 4 planned source and test files  
**Analogs found:** 4 / 4

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `src/incedental/cluster.py` (new, inferred name) | service | transform | `src/incedental/parser.py` | role-match for normalization and output |
| `src/incedental/cli.py` (modify) | controller | request-response | `src/incedental/cli.py` | exact |
| `tests/test_cluster.py` (new) | test | transform | `tests/test_parser_values.py` | exact |
| `tests/test_cli.py` (modify) | test | request-response | `tests/test_cli.py` | exact |

## Pattern Assignments

### `src/incedental/cluster.py`

Use absolute `incedental.*` imports and the existing typed entry contract. `src/incedental/models.py:21–64,109–114` defines the role and status enums, frozen entries, and `ParseResult.entries`. `src/incedental/parser.py:419–434` supplies mapped optional fields, sorted repository-scoped `upstream_refs`, normalized version, date and heading line. `src/incedental/config.py:17–31` supplies the optional numeric version tuple.

Copy the pure normalization and fingerprint structure from `src/incedental/parser.py:147–155`.

```python
return " ".join(unicodedata.normalize("NFC", text).split())
# In heading_hash:
digest = hashlib.sha256(normalize_heading(text).encode("utf-8")).hexdigest()
```

Adapt the explicit, versioned payload pattern in `src/incedental/parser.py:532–539`.

```python
return {
    "schema_version": SCHEMA_VERSION,
    "log_path": str(log_path),
    "entry_count": len(result.entries),
    "entries": [_entry_output(entry) for entry in result.entries],
}
```

Use the cluster-specific payload from `.planning/research/ARCHITECTURE.md:157–192` and the membership digest in `03-RESEARCH.md` § Code Examples. Use parsed references before status checks and convert a present, parser-normalized version to a numeric triple, following the tuple pattern at `src/incedental/config.py:216–225`.

### `src/incedental/cli.py`

Follow the explicit package import block at `src/incedental/cli.py:11–25` and the `parse` branch after profile loading at lines 120–130. `cluster` is already registered at lines 27–35. The read, parse, error and output pattern at lines 90–96 is directly reusable with the cluster payload.

```python
try:
    result = parse_log(read_input(profile.log_path, MAX_LOG_BYTES), profile)
except (InputError, InputReadError) as error:
    return _report_input_failure("log", str(profile.log_path), error)
sys.stdout.write(json.dumps(parse_output(profile.log_path, result)) + "\n")
return ExitCode.OK
```

### `tests/test_cluster.py`

Follow the typed imports and inline synthetic Markdown factory at `tests/test_parser_values.py:3–5,20–25`. Feed multiple entries through the parser, then pass its entry tuple to the pure clusterer.

```python
def _log(*lines: bytes) -> bytes:
    return b"\n".join(lines) + b"\n"


def _entry(profile: Profile, *lines: bytes, heading: bytes = HEADING) -> IncidentEntry:
    return parse_log(_log(heading, *lines), profile).entries[0]
```

Copy the matched-repo and foreign-repo control structure at `tests/test_parser_values.py:156–179`. Use exact group membership for the recurrence, unrelated same-artifact pair and bridge controls from the phase research. Use `loaded_profile` for the fixture's `1.22.0` threshold and synthetic Markdown for per-entry versions.

### `tests/test_cli.py`

Use the inline JSON snapshot pattern from `tests/test_cli.py:92–129` and the bounded subprocess entry points at lines 39–47 and 132–150.

```python
assert result.returncode == 0
assert result.stderr == ""
assert result.stdout.endswith("}\n")
assert json.loads(result.stdout) == _tracer_payload(log_path)
```

Use the `main([...])` and `capsys` assertions at lines 153–179 for in-process error and local-only cases. The invalid UTF-8 subprocess case at lines 182–195 checks the exact diagnostic, empty stdout and no traceback. Lines 470–480 demonstrate that a Unicode separator is escaped on the wire and preserved after decoding. Remove `cluster` from the stub parameter list at lines 209–218 and retain coverage through the `SUBCOMMANDS` malformed-profile parametrization at lines 228–237.

## Shared Patterns

- **Profile and log validation.** `src/incedental/cli.py:40–48,70–87,120–126` escapes diagnostics and routes read errors to exit 1 and validation failures to exit 2. `src/incedental/parser.py:117–132` bounds the read and translates I/O errors. `src/incedental/parser.py:439–467` performs UTF-8 and Markdown validation before any payload is emitted.
- **Synthetic fixtures.** `tests/conftest.py:12–39,62–85` provides the neutral profile, `write_log` and `loaded_profile`. The writer uses `log_path.write_bytes(data)` and returns the configured path, so CLI tests can check bytes and metadata on that same fixture.

## No Analog Found

| File | Role | Data Flow | Behavior to take from research |
|---|---|---|---|
| `src/incedental/cluster.py` | service | transform | Candidate partition, pair scoring and Union-Find are new. Use the proposed recipes and synthetic controls in `03-RESEARCH.md` §§ Partition and grouping, Code Examples and Validation Architecture. |

## Metadata

**Analog search scope:** Checkout Graphify query and tracked sources under `src/incedental/` and `tests/`.  
**Pattern extraction date:** 2026-12-09
