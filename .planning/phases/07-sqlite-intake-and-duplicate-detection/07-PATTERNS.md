# Phase 07 — Existing Patterns

Graph baseline `d646139b` differs from the planning head only in `.planning/STATE.md`. The structural graph resolves `scan_strings` callers and the `cli.py` dispatch outline. The generated API surface contained zero symbols, so source reads are authoritative.

| Planned work | Existing analog | What to carry forward |
|---|---|---|
| `log` argument dispatch and receipts | `src/incedental/cli.py` · `build_parser`, `main`, `_run_pii_check` | Argument parsing, stable exit categories, stdout result and safe diagnostics |
| Bounded JSON and safe labels | `src/incedental/config.py` · `load_profile` and `src/incedental/pii.py` · `ScanSubject`, `scan_strings` | Reject invalid decoded input and duplicate keys. Supply trusted field locations and fail closed on incomplete screening. |
| Local artifact protection | `src/incedental/journal.py` · `_require_private_file`, `_check_metadata` | Validate type, owner, permissions and link count before accessing private artifacts. Use SQLite transactions for durable state. |
| Match candidates | `src/incedental/cluster.py` · `cluster_output` | Use target-scoped evidence and deterministic results. Legacy similarity heuristics are advisory. |
| CLI and failure tests | `tests/test_cli.py`, `tests/test_pii.py`, `tests/test_execute.py`, `tests/test_write_guards.py` | Use representative entry points, paired controls, isolated local fixtures and durable state assertions. |
