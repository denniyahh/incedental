# Phase 01 gap closure pattern map

**Scope** · D-02 and D-15 in `01-CONTEXT.md`, grounded in the two failed truths in `01-VERIFICATION.md`.

## File classification

| File | Role | Data flow | Closest tracked analog |
| --- | --- | --- | --- |
| `src/incedental/config.py` | Profile validator | String-to-path transformation | Existing guard and problem accumulation in the same file |
| `tests/test_profile_edge_inputs.py` | CLI regression tests | Child process and temporary profile | Existing empty-HOME and dot-prefixed tilde cases in the same file |
| `tests/test_config_paths.py` | Profile-loader tests | Child process and temporary profile | Existing normalized-path assertions in the same file |

## Pattern assignments

### Profile validation

`src/incedental/config.py:309` appends the existing field-specific error and returns no path when the input remains relative.

```python
if not expanded.is_absolute():
    problems.append(f"{key}: must be an absolute path or start with ~")
    return None
```

The caller at `src/incedental/config.py:334` routes both path fields through the same validator. `src/incedental/cli.py:120` renders profile failures before command dispatch. Route dot-only values through the existing relative-path guard so they retain that flow. The leading-tilde decision at `src/incedental/config.py:300` examines the original input because `Path("./~/x")` drops the leading dot. Use the original input to keep that path relative.

### CLI rejection and opposite controls

`tests/test_profile_edge_inputs.py:33` has a bounded CLI wrapper for `python -m incedental --config <profile> parse`. Its empty-home case at line 55 passes `{**os.environ, "HOME": ""}` directly to the child and checks the exact validation exit and stderr. Use that wrapper for a dot-only profile field and assert exit 2, the field-specific stderr line, and empty stdout. `tests/test_config_paths.py:133` and line 140 provide existing ordinary-relative rejection controls for both fields.

### Root home without live filesystem reads

`tests/test_config_paths.py:40` runs a child that loads the profile and prints the effective paths, with this environment pattern.

```python
env = dict(os.environ)
env["HOME"] = str(home)
```

Reuse this helper and the exact normalized-path assertions from `tests/test_config_paths.py:101` to demonstrate that a root HOME is valid on POSIX without reading from root. The existing ordinary-home loader case and empty-HOME CLI case distinguish successful expansion from rejection. `tests/conftest.py:12` and line 42 supply a valid profile and serialize it under `tmp_path`.

## Shared patterns

- Set HOME per child. Keep fixtures synthetic and temporary.
- Keep the profile diagnostic contract in the existing CLI boundary. A traceback or exit 1 for a dot-only path is a failing reproduction.
