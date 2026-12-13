# Phase 07 — Research

**Date** 2026-12-13

**Scope** AGT-03, DUP-01, DUP-02, DUP-03, DB-01

## Current repository evidence

- The installed entry point is `incedental.cli:main` in `pyproject.toml`. `src/incedental/__main__.py` uses the same dispatch. `build_parser` makes global `--config` required and `main` calls `load_profile` before dispatch. Give `log` an optional profile while preserving existing subcommands' profile requirement and error convention.
- `pii.scan_strings` scans decoded logical strings and raises `ScanError` if it cannot complete. `ScanSubject.location` is caller-provided metadata, so intake must supply fixed schema paths and list indices rather than echo user-supplied keys. The scanner is already used at the executor boundary. `journal.py` demonstrates regular-file, owner and mode checks. SQLite owns recovery for the new store.
- `cluster.py` is designed for heuristic grouping of legacy Markdown. Preserve target namespaces and operations and use explicit technical evidence for attachment. Wording similarity can only suggest review candidates.
- GSD and DevFlow both route phase work through `workspace/denniyahh`. The current `feature/phase-07` descends from that local branch. The live ledger remains outside this work.

## SQLite design

Use Python's standard-library `sqlite3` with `autocommit=True`, explicit SQL `BEGIN IMMEDIATE`, `COMMIT` and `ROLLBACK`, bound SQL parameters, a bounded busy timeout, and `PRAGMA foreign_keys=ON` before transactions. Hold the writer lock across the key check, candidate read and complete write so the second writer sees the first committed issue. Return success only after commit. Return a retryable busy error when the lock cannot be obtained. See the [Python sqlite3 reference](https://docs.python.org/3.15/library/sqlite3.html) and [SQLite transaction documentation](https://sqlite.org/lang_transaction.html).

Use SQLite `application_id` and `user_version` to identify the store and select ordered migrations. Inspect them under the writer lock. Treat a genuinely empty version-zero file as fresh, refuse unidentified nonempty stores and unsupported versions, and update schema and metadata in one transaction. Execute migration statements individually. Keep stable public IDs as values distinct from row ordering and preserve original receipt JSON across migrations. See [SQLite PRAGMAs](https://sqlite.org/pragma.html#pragma_user_version).

Use the platform's private per-user data path. On Linux accept absolute `XDG_DATA_HOME` or fall back to `~/.local/share`. Use `~/Library/Application Support` on macOS within the existing POSIX runtime. Create a private app directory and database from the outset, with 0700 and 0600 modes respectively. Place override stores in a verified private directory and guard the database and neighboring journal files. Retain rollback journaling for the small local writer. See the [XDG specification](https://specifications.freedesktop.org/basedir/latest/) and [SQLite temporary files](https://sqlite.org/tempfiles.html).

A disposable probe on this checkout's Python 3.15.3 and SQLite 3.55.0 asserted that a second writer sees `SQLITE_BUSY` while the first holds a write transaction, that rollback restores both the original schema and `user_version` while preserving the original row ID, and that retry commits the upgrade. This checks the runtime primitives. Application permissions, concurrent intake and failure recovery require the phase tests.

## Intake and match contracts

Compare canonical JSON for validated caller fields before Git enrichment. Normalize transport formatting and object-key order, retaining user string contents and list order. Store the accepted receipt and compare a digest of that input on retry. Screen the caller payload and the stored receipt under current rules on replay. If receipt screening fails, preserve the accepted record and return a safe error. Successful replay returns the saved bytes without rerunning Git discovery or resolution. For an unseen key, use bounded local Git discovery outside the writer transaction, and fill missing fields only when supplied project identity agrees with the verified local repository. Strip repository URL credentials and metadata, screen derived values, and recheck the key under the writer lock. Keep dependency coordinates, versions and revisions separate from the reporting project.

Key a strong fingerprint by canonical target identity, failing operation and a component- or location-specific technical signature that identifies the failure condition. Both reference and fingerprint matches require exact version or revision applicability, explicitly recorded coverage, or recorded version independence for unknown coordinates. A new caller cannot establish cross-version applicability through a flag. Resolve linked issue references by repository and number against the same snapshot. Compare all supplied identity evidence, preserve contradictory paths, and keep ambiguous or incomplete observations pending. Store full local candidate evidence and keep pending receipts to safe reason codes and bounded issue IDs. Expose only separately stored, screened guidance with proven applicability. Preserve private diagnostics and caller workarounds separately from explicitly publishable text.

## Validation Architecture

Use pytest and file-backed SQLite in a temporary private directory. Exercise the installed CLI and `python -m incedental`, with subprocess sessions and timeouts for contention and interrupted transaction tests. Seed known linked issues or guidance locally through the store schema. Use malformed payloads, synthetic scanner findings, fault injection after a schema statement and after intake writes, a contradictory issue reference, and comparable but inapplicable version/target/operation pairs as failure controls. Remove the injected failure and rerun the same input with the same key. Assert stored rows and receipts across reopen, concurrent commits and schema upgrades. Keep the repository's full pytest, Ruff lint/format and mypy gates.

The requirement edge probe found 13 applicable edges. The plans carry empty and encoding inputs, same versus distinct observation identity, deterministic candidate order, empty/multiple candidate sets, empty versus unidentified stores, stable IDs across reopening, retry idempotency and writer serialization. DUP-02 had no deterministic classification. Explicit reference, fingerprint applicability and conflict behavior are specified directly from the approved decisions.
