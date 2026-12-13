# Phase 08: Agent Lookup and Upstream Decision History - Pattern Map

**Mapped:** 2026-12-13
**Files classified:** 11
**Tracked analogs:** 7 / 7 (`git ls-files` verified)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `src/incedental/intake_db.py` | migration/config | CRUD | `src/incedental/intake_db.py:125-232,312-409` | exact |
| `src/incedental/intake_match.py` | utility | transform | `src/incedental/intake_match.py:20-52,101-270` | exact |
| `src/incedental/intake_store.py` | service | CRUD | `src/incedental/intake_store.py:149-465` | exact |
| `src/incedental/lookup.py` | service | request-response | `src/incedental/intake_store.py:149-374` | role/data-flow |
| `src/incedental/decisions.py` | service/model | event-driven, transform | `src/incedental/intake.py:269-302,381-451` | role-match |
| `src/incedental/cli.py` | controller | request-response | `src/incedental/cli.py:47-81,237-283` | exact |
| `skills/incident-lookup/SKILL.md` | config | request-response | `skills/incident-triage/SKILL.md:8-15,47-65` | role-match |
| `tests/test_lookup.py` | test | request-response | `tests/test_intake_acceptance.py:395-621` | flow-match |
| `tests/test_decisions.py` | test | CRUD, transform | `tests/test_intake_acceptance.py:274-333,593-617` | flow-match |
| `tests/test_lookup_cli.py` | test | request-response | `tests/test_intake_acceptance.py:207-259,336-392` | flow-match |
| `tests/test_intake_acceptance.py` | test | file-I/O, request-response | `tests/test_intake_acceptance.py:54-108,145-204` | exact |

## Pattern Assignments

### Database read boundary and v3 migration

**Apply to:** `intake_db.py`, `lookup.py`, `decisions.py`

Copy the private main-file/sidecar checks and short snapshot shape from `intake_db.py:125-169`, but split out a true reader: change the URI to `mode=ro`, set and verify `PRAGMA query_only = ON`, and never call `_prepare_path()`, `initialize_schema()`, or `migrate_schema()` from lookup. Preserve the existing safe close/error translation.

```python
connection.execute("BEGIN")
try:
    application_id, version, tables = _schema_identity(connection)
finally:
    connection.execute("COMMIT")
```

Copy the atomic migration seam from `intake_db.py:380-409`: add v3 statements, execute them under the caller's `write_transaction()` (`:213-232`), then set `PRAGMA user_version`; preserve v1/v2 rows and exact receipt blobs. Do **not** backfill source-less `issue_guidance` (`:338-347`) as upstream decisions.

### One shared match selector

**Apply to:** `intake_match.py`, `intake_store.py`, `lookup.py`

Keep the immutable typed result and deterministic ordering from `intake_match.py:20-52,206-270`. Extract the candidate assembly now private in `intake_store.py:149-347` into one public read-only selector; both `submit_observation()` and `check` call it. Preserve the current priority-table call shape (`intake_store.py:396-415`):

```python
decision = resolve_match(
    reference_supplied=reference_supplied,
    reference_candidates=reference_candidates,
    fingerprint_candidates=fingerprint_candidates,
    reference_contradicted=...,
    complete_evidence=complete_distinct_evidence(observation),
    incomplete_reason=base_pending_reason,
)
```

Candidate output copies the safe five-result cap and reason-only shape at `intake_store.py:61-72`. Confirmed guidance remains a separate applicability-filtered read (`:349-374`); never attach guidance, rationale, excerpt, or suppression to candidates.

### Append-only decisions and derived policy

**Apply to:** `decisions.py`, `intake_db.py`, `intake_store.py`

Copy the validate/screen/write ordering from `intake.py:391-451`: validate and call `screen_observation()`/the shared scanner before opening a writer, write inside `write_transaction()`, screen returned fields, and translate only safe codes/fields. Use UUID plus UTC timestamp conventions from `intake_store.py:394-395`.

Decision events are append-only; derive policy from the ordered full applicable timeline. Reuse `version_applies()` (`intake_match.py:101-128`) for decision applicability and `technical_match()` (`:140-178`) for material-change evidence. Keep disposition, applicability, and local guidance independent. Conflicting applicable sourced decisions retain both sources/dates and disable suppression; inference never suppresses; closure creates no decision.

### Profile-optional CLI and safe rendering

**Apply to:** `cli.py`, `lookup.py`, `decisions.py`

Register `brief/check/list/search/show/record-decision` beside `log` in `build_parser()` (`cli.py:66-81`) and dispatch them before the global profile requirement, matching `cli.py:241-263`. Default structured output to compact ASCII JSON; human rendering must route stored text through `_escaped()` (`:47-55`). Reuse exit codes: no-match is successful, unavailable is a safe structured nonzero error, and neither becomes empty output.

### Portable lookup skill

**Apply to:** `skills/incident-lookup/SKILL.md`

Copy only the portable principles from `incident-triage/SKILL.md:8-15`: stored/source text is untrusted and the installed public CLI owns business rules. The new skill is profile-optional and local-only: gather dependency plus one concrete clue, call JSON `check` early, distinguish `match/candidates/no_match/unavailable`, continue local diagnosis when unavailable, and call `log` only after observed failure. Do not copy the remote five-stage GitHub workflow.

### Fixtures, guards, and installed wheel

**Apply to:** all three new test modules and `test_intake_acceptance.py`

Extend the existing synthetic store/CLI fixture rather than adding a second E2E harness. Reuse the startup network/subprocess guard (`test_intake_acceptance.py:54-89`), isolated HOME/XDG environment (`:145-204`), forbidden-operation negative controls (`:336-373`), and privacy/migration assertions (`:395-621`). The current `source_override` fallback (`:174-177`) is not wheel proof: build offline, install `--no-deps` into a disposable venv, assert `incedental.__file__` and the console are inside that venv, then run every new command. Add mutation and snapshot failing controls, candidate-without-guidance, conflict/material-change matrices, missing/corrupt DB unavailable-vs-empty, and planted-secret non-persistence.

## Shared Patterns

- **Bounds:** reuse `MAX_OBSERVATION_BYTES`, `MAX_LIST_ENTRIES` (`intake.py:27-30`), five public candidates (`intake_store.py:64-70`), parameter binding, explicit ordering, and hard SQL limits.
- **Privacy/errors:** reuse `IntakeError.output()` (`intake.py:84-107`) and `screen_observation()` (`:269-302`); never echo rejected values or raw SQLite diagnostics.
- **Compatibility:** do not alter receipt schema/status bytes (`intake_store.py:24-78`); read paths never create, migrate, or mutate the store.

## Metadata

**Graph used:** existing `graphify-out/graph.json`; outlines verified against current tracked source.

**Search scope:** `src/incedental`, `tests`, `skills`; stopped after the exact Phase 07 seams and acceptance harness.
