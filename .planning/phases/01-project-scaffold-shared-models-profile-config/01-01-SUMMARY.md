---
phase: 01-project-scaffold-shared-models-profile-config
plan: 01
subsystem: packaging
status: complete
tags: [python, uv, ruff, mypy, pytest, supply-chain]
requires: []
provides:
  - "pyproject.toml with dependencies = [], requires-python >=3.15, uv_build backend, console script incedental = incedental.cli:main"
  - "uv.lock (PyPI-only) and an installed dev toolchain: ruff 0.17.6, mypy 2.4.1, pytest 9.2.0"
  - "incedental.models: ExitCode (OK=0, RUNTIME=1, VALIDATION=2), FieldRole (7 roles)"
  - "tests/test_packaging.py: zero-runtime-dependency and stdlib-only import gates with must-trip controls"
affects: [01-02, 01-03, 01-04]
tech-stack:
  added: [uv_build, ruff 0.17.6, mypy 2.4.1, pytest 9.2.0]
  patterns: [src layout, StrEnum/IntEnum closed vocabularies, ast import scan against sys.stdlib_module_names]
key-files:
  created:
    - pyproject.toml
    - .python-version
    - uv.lock
    - src/incedental/__init__.py
    - src/incedental/py.typed
    - src/incedental/models.py
    - tests/test_packaging.py
  modified:
    - .gitignore
decisions:
  - "Ruff excludes .planning/: ruff 0.17 formats Python blocks inside Markdown, which put GSD planning docs under the `ruff format --check .` code gate"
metrics:
  duration: "~1h (Task 1 commit 18:01 local; operator checkpoint in between; Task 3 18:08)"
  completed: 2026-12-04
  tasks: 3
  files: 8
actuals:
  tokens: 11650
  tasks: 3
  commits: 2
plan_head_before: 8c305210f5b060ddc49b3a38d3ecf28f5027f303
plan_head_after: 1085a1aa648ec70354a46c97ba0109b191becedb
---

# Phase 1 Plan 01: Toolchain pin, vetted install and package skeleton Summary

Python 3.15 / uv_build package with `dependencies = []`, an operator-vetted PyPI-only dev lock (ruff 0.17.6, mypy 2.4.1, pytest 9.2.0), the shared `ExitCode`/`FieldRole` vocabularies, and packaging tests that fail on any declared runtime dependency or non-stdlib import.

## Tasks

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Pin the toolchain in pyproject.toml and resolve uv.lock without installing anything | 3e5f65e | pyproject.toml, .python-version, .gitignore, uv.lock |
| 2 | Operator vets the locked dev-toolchain packages (checkpoint:human-verify, gate=blocking-human) | none | none |
| 3 | Install the vetted toolchain and prove the four quality gates on the package skeleton | 1085a1a | src/incedental/{__init__.py,py.typed,models.py}, tests/test_packaging.py, pyproject.toml |

## Checkpoint resolution (Task 2)

Blocking-human gate answered "approved" by the operator (denniyahh) through devflow_ask. Approved set: ruff 0.17.6, mypy 2.4.1, pytest 9.2.0 and 10 transitive packages (ast-serialize, colorama, iniconfig, librt, mypy-extensions, packaging, pathspec, pluggy, pygments, typing-extensions), all from https://pypi.org/simple. Before install, `uv.lock` was confirmed to hold exactly that set. `uv sync --locked` then installed 12 of them plus the editable project. colorama was skipped because of its `sys_platform == 'win32'` marker. The SHA-256 of uv.lock was the same before and after sync, so the approved lock was not rewritten.

## Verification

- `uv sync --locked && uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src tests && uv run pytest -q` exited 0 (8 passed; mypy "Success: no issues found in 3 source files").
- `ExitCode` prints `0 1 2`. `sorted(str(r) for r in FieldRole)` prints `['artifact', 'component', 'evidence', 'recurrence', 'status', 'summary', 'version']`.
- `.venv/bin/incedental` is executable. The `incedental.cli` it targets arrives in Plan 02.
- Negative control: planting `src/incedental/_planted.py` containing `import yaml` made `test_package_imports_only_stdlib_modules` fail with `{'src/incedental/_planted.py': ['yaml']}`. The planted file was then removed and the suite returned to 8 passed.
- Negative control: with `.planning` not excluded, `ruff format --check .` exited 1 on 01-RESEARCH.md. With the exclude in place it exited 0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] ruff format reached into GSD planning Markdown**
- **Found during:** Task 3
- **Issue:** ruff 0.17 formats Python code blocks inside `.md` files. `uv run ruff format .` rewrote 01-RESEARCH.md, and `ruff format --check .` would fail whenever a planning doc held an unformatted snippet. That ties the code gate to GSD documents.
- **Fix:** restored 01-RESEARCH.md with `git checkout --` and added `extend-exclude = [".planning"]` under `[tool.ruff]` in pyproject.toml, which is a Task 1 file. README.md, GEMINI.md and docs/SPEC.md are still formatted by ruff and pass today.
- **Files modified:** pyproject.toml
- **Commit:** 1085a1a

**2. [Plan text] FieldRole acceptance command prints enum reprs**
- **Found during:** Task 3
- **Issue:** the plan expects `print(sorted(FieldRole))` to print bare strings. A list prints its members' repr (`<FieldRole.ARTIFACT: 'artifact'>`), so the expected text cannot match a correct StrEnum.
- **Fix:** none needed in code. Values were confirmed with `sorted(str(r) for r in FieldRole)`.

## Known Stubs

None. The console script targets `incedental.cli:main`, which does not exist yet. That is by plan design: Plan 02 adds cli.py.

## Self-Check: PASSED

- FOUND: pyproject.toml, .python-version, uv.lock, src/incedental/__init__.py, src/incedental/py.typed, src/incedental/models.py, tests/test_packaging.py
- FOUND: 3e5f65e, 1085a1a (ancestors of HEAD)
