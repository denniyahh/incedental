# Phase 08: Agent Lookup and Upstream Decision History - Research

**Researched:** 2026-12-13
**Domain:** Offline SQLite lookup, agent briefing, and append-only upstream decision history
**Confidence:** HIGH for repository architecture and locked behavior; MEDIUM for the recommended new schema/API shape

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Lookup and skill behavior

- **D-01:** Check early once the agent can name the dependency and supply a concrete clue such as the failing operation, diagnostic, or issue reference.
- **D-02:** Show a bounded shortlist and the evidence needed to distinguish candidates. Withhold issue-specific guidance until applicability is confirmed.
- **D-03:** Report that the lookup is unavailable, keep the failed check visible for later publication handling, and continue local diagnosis.
- **D-04:** Record a linked occurrence after actually observing the failure even if the workaround succeeds. A briefing or exploratory lookup creates no occurrence.

#### Recording upstream decisions

- **D-05:** Use a dedicated local command keyed by stable issue ID. Require source, decision date, disposition and rationale. Optionally include a screened excerpt or separately scoped workaround.
- **D-06:** Show both sources and dates and flag the conflict. Withhold suppression based on the disputed decision until it is resolved.
- **D-07:** Require explicit attribution distinguishing maintainer statements from operator inferences. Use an inference as a lead. Suppression requires a sourced applicable decision.
- **D-08:** Keep the source and screened paraphrase. Make a screened verbatim excerpt optional. Reject unsafe submissions and allow a safe resubmission.

#### Reopening a suppressed recurrence

- **D-09:** Reassess on evidence material to the prior rationale or applicability, such as an out-of-scope version, a reproducibly different failure, or newly sourced upstream guidance.
- **D-10:** Keep the observation pending and include the prior issue as a candidate. Show the prior rationale and changed evidence. Wait for enough evidence to confirm association or a distinct issue.
- **D-11:** Keep the applicable workaround active and show where the fix exists. Recommend upgrading only when a release containing the fix is known and relevant to the installed version.
- **D-12:** Return a concise suppression reason, issue ID, dated source, and next action, including the applicable workaround when available. Make the full decision timeline available through inspection.

### the agent's Discretion

The roadmap and PRD define the optional briefing requirements. Select the local dependency evidence, bounds, and presentation during planning within those requirements. Choose the CLI flag names, JSON representation, schema layout, and query design. Preserve Phase 07 stable IDs, immutable receipts, private SQLite storage, and screening before persistence.

### Deferred Ideas (OUT OF SCOPE)

The three selected areas stayed within Phase 08. Briefing details follow the roadmap and PRD. Remote publication, overnight processing, and legacy migration follow the later phases in the roadmap.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|---|---|---|
| AGT-01 | Optional bounded project/version-aware briefing with applicable issues, workarounds, and fixes; quiet when empty. | Use explicit bounded dependency coordinates plus conservative local Git project discovery, exact applicability, deterministic ordering, and no occurrence write. |
| AGT-02 | Portable skill performs an early read-only failure lookup and distinguishes failure from no match. | Add a dedicated read-only query service and a small skill that calls the public CLI; return result states independently from process errors. |
| AGT-04 | Stable IDs, structured results/errors, and human list/search/inspection. | Reuse stable Phase 07 issue/observation IDs; add stable decision IDs, one typed result model, JSON and escaped human renderers, and bounded SQL queries. |
| AGT-05 | Local/offline operation without AI, GitHub, daemon, or complete profile; screen before persistence. | Keep the runtime on Python/SQLite stdlib, open lookup connections read-only, reuse PII screening, and extend installed-wheel offline controls. |
| HIS-01 | Preserve sourced dated decision history and attribution; closure alone is not rejection. | Add an append-only decision timeline with source, date, mandatory screened rationale as the retained paraphrase, attribution, and optional verbatim excerpt. Never synthesize a decision from issue state. |
| HIS-02 | Keep upstream disposition, applicability, and local action independent. | Store decision events separately from applicability rows and existing scoped guidance; derive current policy at query time. |
| HIS-03 | Consult history during lookup/intake; suppress only equivalent cases and reopen on material evidence while retaining history. | Centralize a deterministic policy evaluator reused by lookup and intake, and define explicit material-change cases and conflict behavior. |
</phase_requirements>

## Summary

Phase 08 should extend the Phase 07 SQLite boundary, not create a parallel knowledge store or matching engine. Phase 07 already provides stable issue and observation IDs, exact replay receipts, conservative reference/fingerprint candidate selection, exact version/revision applicability, screened guidance, private-file checks, and transactional migration. The new work is a read-only query surface, a small portable lookup skill, an append-only sourced decision timeline, and a deterministic policy evaluator used by both lookup and intake. [VERIFIED: src/incedental/intake_store.py:36-78,97-132,149-374,377-543; src/incedental/intake_match.py:20-52,101-128,140-270]

The critical storage correction is to keep three axes independent: upstream decision, applicability evidence, and local guidance/action. The current v2 `issue_guidance` row combines a `disposition` label with guidance text, but has no decision source or date, so it cannot satisfy HIS-01 and must not be promoted into a sourced maintainer decision during v3 migration. Preserve it as local guidance and add decision history alongside it. [VERIFIED: src/incedental/intake_db.py:312-377; docs/MVP-PRD.md:61-77]

For genuine read-only commands, first validate the private main file and sidecars, then read the SQLite header through an OS read-only descriptor before sqlite3 connects. Phase 08 supports the project's rollback-journal format and refuses WAL or unrecognized/truncated headers without connecting, because a read-only WAL connection can still create or mutate shared-memory/WAL sidecars. Only after that preflight should the reader use `mode=ro`, set and verify `PRAGMA query_only = ON`, and begin a short explicit read transaction. A local four-case causal probe confirmed DML is read-only under `ro/on`, `rw/on`, and `ro/off`, while only `rw/off` succeeds, so both barriers receive independent controls. Never change journal mode and never use `immutable=1`: it disables locking/change detection and can return incorrect results if the file changes. [VERIFIED: src/incedental/intake_db.py:54-88,125-169] [CITED: https://www.sqlite.org/uri.html] [CITED: https://sqlite.org/pragma.html] [CITED: https://www.sqlite.org/wal.html]

**Primary recommendation:** add a v3 append-only decision schema plus one shared local query/policy layer, expose it through `brief`, `check`, `show`, `list`, `search`, and `record-decision`, and prove all read paths through an installed offline CLI with mutation, network, subprocess, privacy, and material-change controls.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|---|---|---|---|
| Session briefing and human/JSON rendering | Browser / Client (CLI) | Database / Storage | CLI owns bounded input and presentation; SQLite owns filtering and ordered results. [VERIFIED: src/incedental/cli.py:34-81,237-283] |
| Read-only issue lookup and candidate evidence | API / Backend (local service layer) | Database / Storage | Matching/policy belongs in reusable Python functions, not skill prose or SQL-only rules. [VERIFIED: src/incedental/intake_match.py:140-270; src/incedental/intake_store.py:223-374] |
| Decision recording and immutable history | Database / Storage | API / Backend | One screened writer transaction appends decision evidence; evaluation folds the full timeline through bounded stable-cursor pages. [VERIFIED: src/incedental/intake.py:391-454; src/incedental/intake_db.py:213-232] |
| Portable agent behavior | Browser / Client (skill) | API / Backend (CLI) | The skill teaches when to call the public CLI; deterministic behavior stays in code. [VERIFIED: skills/incident-triage/SKILL.md:8-15] |
| Remote publication, overnight refresh, legacy import | Out of Phase 08 | — | Roadmap assigns these to Phases 09, 10, and 12. [VERIFIED: .planning/ROADMAP.md:72-117] |

## Project Constraints (from user-provided AGENTS.md instructions)

- Use the cheapest check that establishes a claim, verify current state, scope every result, and mark unchecked claims unverified.
- Keep the change minimal, source-grounded, offline at runtime, and free of new dependencies; preserve unrelated work.
- Use a failing control for regression/guard claims and remove the causal variable when claiming it caused the result.
- Match project entry points and CI-parity checks; run the full suite before any later push.
- Keep secrets out of source, logs, and tool inputs; bound commands and query outputs; use structured output where available.
- Use the current Graphify graph for code relationships and refresh it after source changes.
- Use GSD routing, the existing branch/commit procedure, Conventional Commits, and the exact model trailer when closeout is later authorized.
- Phase 08 research does not authorize publishing, PR creation, merging, or any remote mutation.

## Current Repository Evidence

The discrete compatibility values that constrain planning are quoted verbatim: `SCHEMA_VERSION = 1`, `DATABASE_SCHEMA_VERSION = 2`, `PRIVATE_DIRECTORY_MODE = 0o700`, `PRIVATE_FILE_MODE = 0o600`, `BUSY_TIMEOUT_SECONDS = 5.0`, and `_SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")`. [VERIFIED: src/incedental/intake_db.py:12-20]

The receipt contract is independently versioned as `RECEIPT_SCHEMA_VERSION = 1`; existing receipt outcomes are emitted with the verbatim values `"pending"`, `"recurrence"`, and `"created"`, pending receipts use `"reconcile_observation"`, and public candidates are bounded by `self.candidates[:5]`. Phase 08 must not rewrite stored receipt bytes or silently change this v1 contract. [VERIFIED: src/incedental/intake_store.py:24-78,415-480]

Input bounds already available for reuse are quoted verbatim: `MAX_OBSERVATION_BYTES = 256 * 1024`, `MAX_LIST_ENTRIES = 32`, and `SUBMISSION_KEY = re.compile(r"[A-Za-z0-9._:-]{1,128}")`. Reuse the 256 KiB document bound and 32-entry collection bound for briefing/check inputs rather than introducing larger limits; reuse the five-candidate public cap while retaining all candidate rows locally. [VERIFIED: src/incedental/intake.py:27-30,220-228; src/incedental/intake_store.py:62-71,526-536]

The current read-before-enrichment path opens an existing database with `f"{selected.as_uri()}?mode=rw"`, validates the application/schema identity inside `BEGIN`/`COMMIT`, and rechecks the main file plus sidecars. `mode=rw` prevents creation but does not prevent mutation, so it is suitable for replay inspection only because current code voluntarily executes reads; it is not a sufficient Phase 08 read-only contract. [VERIFIED: src/incedental/intake_db.py:125-169; src/incedental/intake_store.py:110-132] [CITED: https://www.sqlite.org/uri.html]

Phase 07 already separates candidate authority from guidance authority: candidate selection records reasons and applicability, only an applicable confirmed match becomes a recurrence, and `_guidance()` independently filters each guidance row through `version_applies()`. Keep that separation and extract a reusable public selector instead of calling private helpers from a new module. [VERIFIED: src/incedental/intake_store.py:203-374,396-465; src/incedental/intake_match.py:232-270]

The Phase 07 installed acceptance harness loads a startup guard before application import, blocks network and unexpected child processes, allows only fixture Git, verifies the installed console path, checks rejected content is absent from output/database bytes, and exercises migration/replay/guidance. Extend this harness rather than making a second offline fixture. [VERIFIED: tests/test_intake_acceptance.py:54-108,145-204,336-392,395-621]

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---|---|---|---|
| Python standard library | Project requires `>=3.15`; current environment is 3.15.3 | CLI, dataclasses, JSON validation, URL/path handling | Locked zero-runtime-dependency baseline. [VERIFIED: pyproject.toml:1-7] [VERIFIED: local `python --version` probe, 2026-12-13] |
| `sqlite3` | Bundled SQLite; current environment reports 3.55.0 | Private authoritative store, snapshots, migration, parameterized queries | Already owns Phase 07 durability and needs no package install. [VERIFIED: src/incedental/intake_db.py:1-15] [VERIFIED: local `sqlite3 --version` probe, 2026-12-13] |
| `argparse` + existing CLI dispatcher | Python 3.15 stdlib | New local commands and format selection | Preserves the installed `incedental` entry point and exit-code conventions. [VERIFIED: src/incedental/cli.py:1-81,237-283; pyproject.toml:9-10] |

### Supporting

| Library | Version | Purpose | When to Use |
|---|---|---|---|
| Existing PII scanner | In-repo | Screen decision input before opening a writer and screen every returned guidance/decision field | All persisted text and all structured/human outputs. [VERIFIED: src/incedental/intake.py:269-302,381-388] |
| pytest / Ruff / mypy | pytest 9.2.0, Ruff 0.17.6, mypy 2.4.1 in current venv | TDD, lint/format, strict typing | Per task, wave, and phase gates. [VERIFIED: pyproject.toml:12-38] [VERIFIED: local tool probes, 2026-12-13] |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|---|---|---|
| SQLite + stdlib | ORM, FTS/search dependency, packaging/version library | Rejected for this phase: violates the no-new-dependency constraint and would duplicate the small deterministic query/policy layer. |
| Separate lookup database | Read the authoritative intake database | A second store creates freshness and identity drift; reuse the Phase 07 stable IDs and transaction boundary. |
| `immutable=1` live reader | Rollback-header preflight plus `mode=ro`, checked `query_only`, and normal locking | Immutable avoids sidecar creation but disables change detection and is unsafe while writers can update the database. [CITED: https://www.sqlite.org/uri.html] |

**Installation:** No runtime package installation. The project declaration remains `dependencies = []`. [VERIFIED: pyproject.toml:6-7]

## Package Legitimacy Audit

Not applicable. Phase 08 should add no external package. If implementation proposes one, stop and revisit scope rather than installing it.

## Architecture Patterns

### System Architecture Diagram

```text
agent/operator
   |
   +-- brief/check/list/search/show -- bounded validated input
   |                                  |
   |                                  v
   |                          read-only query service
   |                                  |
   |                    +-------------+--------------+
   |                    |                            |
   |                    v                            v
   |          shared Phase 07 match selector   decision-policy evaluator
   |                    |                            |
   |                    +-------------+--------------+
   |                                  |
   |                         mode=ro SQLite snapshot
   |                                  |
   |                    result / candidates / unavailable
   |
   +-- record-decision -- validate -> screen -> writer transaction -> append event
   |
   +-- log (existing) ---- observe failure -> shared selector/policy -> occurrence receipt

No path above invokes GitHub, a model, a daemon, publication, overnight processing,
or legacy-ledger migration.
```

### Recommended Project Structure

```text
src/incedental/
├── intake_db.py          # v3 migration; separate read-only opener
├── intake_match.py       # existing pure matching + public selection contract
├── intake_store.py       # intake persistence and policy-aware receipt assembly
├── lookup.py             # bounded briefing/check/list/search/show query models
├── decisions.py          # screened decision input + append-only policy evaluation
└── cli.py                # public command parsing and JSON/human rendering
skills/
└── incident-lookup/
    └── SKILL.md          # early check, unavailable/no-match distinction, log-after-observation
tests/
├── test_lookup.py
├── test_decisions.py
├── test_lookup_cli.py
└── test_intake_acceptance.py  # extended installed offline scenario
```

The proposed new paths are planner-discretion recommendations; the existing file responsibilities are verified from the current tree. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:36-38; src/incedental/cli.py:1-81; src/incedental/intake_store.py:1-24]

### Pattern 1: One Shared Match Selection Contract

Extract the read-only candidate assembly and `resolve_match()` call into a public function that accepts a validated evidence mapping and a connection, returns a typed `MatchDecision`, and performs no writes. Both `submit_observation()` and `check` call it. This prevents lookup/intake disagreement and preserves normalized reference, technical fingerprint, cached evidence, applicability, conflict, and deterministic ordering behavior. [VERIFIED: src/incedental/intake_store.py:223-374,396-415; src/incedental/intake_match.py:206-270]

The lookup result policy should be:

| Evidence | Result | Guidance authority |
|---|---|---|
| One confirmed applicable issue | Match with issue ID, evidence, current sourced policy, local workaround/fix | Allowed after output screening. |
| One or more plausible candidates | Bounded shortlist plus missing/distinguishing evidence | Withheld. |
| No candidate | Explicit no-match result | None. |
| Database/schema/query failure | Explicit unavailable result or safe structured nonzero error; next action is local diagnosis | None; never reinterpret as no match. |

This table derives directly from D-01 through D-03 and Phase 07's confirmed-versus-candidate distinction. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:16-21,61-64]

### Pattern 2: True Read-Only Connection Plus Short Snapshot

Before the connection shown below, validate the private file metadata and sidecars, read the first 100 bytes with an OS read-only/no-follow descriptor, require the SQLite magic plus rollback-journal read/write format bytes, and refuse WAL/unrecognized input. This prevents the sqlite library from creating WAL shared-memory state during what should be a non-mutating command.

```python
# Source: SQLite URI/PRAGMA/transaction docs; recommended Phase 08 pattern.
connection = sqlite3.connect(
    f"{selected.as_uri()}?mode=ro",
    uri=True,
    autocommit=True,
    timeout=BUSY_TIMEOUT_SECONDS,
)
connection.execute("PRAGMA foreign_keys = ON")
connection.execute("PRAGMA query_only = ON")
assert connection.execute("PRAGMA query_only").fetchone() == (1,)
connection.execute("BEGIN")
try:
    result = run_bounded_queries(connection)
finally:
    connection.execute("COMMIT")
```

`mode=ro` and checked `query_only` are independent DML barriers: the local `ro/on`, `rw/on`, `ro/off`, `rw/off` matrix isolates their effects and permits the write only in the last case. Under this project's rollback journal, an explicit reader `BEGIN` holds its historic snapshot and can block a writer's commit. The causal control therefore synchronizes without sleeps: hold the reader after its first SELECT, prove a short-timeout writer commit cannot finish, roll back the reader, retry and commit; then remove only `BEGIN`, let the writer commit, and require the reader's next SELECT to observe the new generation. The unchanged-sidecar assertion applies to a quiescent supported rollback store; concurrent-writer journal changes belong to the writer. [CITED: https://www.sqlite.org/uri.html] [CITED: https://sqlite.org/pragma.html] [CITED: https://sqlite.org/lang_transaction.html] [VERIFIED: src/incedental/intake_db.py:67-88,125-169]

### Pattern 3: Append-Only Decision Timeline, Derived Current Policy

Add a v3 decision event table with a stable `decision_id`, `issue_id`, source reference, decision date, recorded time, explicit attribution, disposition, mandatory screened `rationale` as the retained paraphrase, optional screened verbatim excerpt, and an exact payload digest for retry deduplication. Do not add a duplicate paraphrase field. Link each decision to zero or more existing `issue_applicability` rows rather than copying version logic. Keep local workaround/fix guidance in independently scoped guidance rows. This schema shape is a planning recommendation under D-05 through D-08; exact names are discretionary. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:23-28,36-38]

Never update or delete earlier decision events when a new source arrives. Load pages of at most 32 applicable events in `(decision_date, recorded_at, decision_id)` order with a stable cursor; policy evaluation folds pages to exhaustion, while inspection returns one page plus `next_cursor`. A sourced maintainer statement may authorize policy; an operator inference remains a lead. Incompatible applicable sourced decisions produce a conflict result containing both sources/dates and suppress nothing. Closure state by itself produces no decision event. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:25-28; docs/MVP-PRD.md:65-77]

### Pattern 4: Deterministic Material-Change Gate

Do not compare free-form prose semantically. Treat the following as material only when represented by structured local evidence:

1. Installed version/revision falls outside the prior decision's recorded applicability.
2. Operation, diagnostic component, condition, or supplied diagnostic code establishes a different technical failure under the Phase 07 matcher.
3. A newly appended sourced upstream decision changes or conflicts with the prior policy.
4. A sourced support-policy change or invitation to resubmit is recorded as a new event.

Otherwise, an equivalent recurrence keeps the prior sourced suppression reason. A plausible but unconfirmed change remains pending, retains the prior issue as a candidate, and shows which applicability or technical evidence is missing. This is the conservative implementation of D-09/D-10 and the PRD's rule that a new occurrence alone cannot override rejection. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:30-35; docs/MVP-PRD.md:69-77; src/incedental/intake_match.py:101-178,232-270]

Do not implement cross-ecosystem version ordering. Phase 07 uses exact same-dimension version/revision coverage. Recommend an upgrade only when the current coordinates match recorded affected applicability and a sourced fixed release is explicitly known; otherwise show the fix location without an upgrade claim. [VERIFIED: src/incedental/intake_match.py:101-128; .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:34-35]

### Pattern 5: One Typed Result, Two Renderers

Use one typed internal result for JSON and human output. New read commands should accept `--format json|human`, default to JSON to match the existing CLI, sort every list explicitly, escape terminal controls through the existing `_escaped()` behavior, and never serialize raw `caller_json`, receipt blobs, or unbounded evidence. The skill always requests JSON; operators may request human format. The flag spelling is a planner-discretion recommendation. [VERIFIED: src/incedental/cli.py:43-55,104-115,237-283; .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:36-38]

Recommended result states are `match`, `candidates`, `no_match`, and `unavailable`; these are proposed Phase 08 values, not existing repository enums. Keep validation/runtime failures on the existing exit-code convention, quoted verbatim as `OK = 0`, `RUNTIME = 1`, and `VALIDATION = 2`; ensure no-match is exit zero while unavailable is not silently empty. [VERIFIED: src/incedental/models.py:8-18; .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:18-21]

### Pattern 6: Minimal Portable Lookup Skill

Create a separate `incident-lookup` skill rather than expanding the five-stage remote-publication skill. It should: obtain only the dependency and a concrete clue; run `check` before substantial debugging; distinguish unavailable/no match/candidates/match; display only applicable guidance; continue local diagnosis on failure; and call `log` only after the failure was actually observed, even if a workaround succeeds. It must treat all database/source text as untrusted data and must not call GitHub or models. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:16-21; skills/incident-triage/SKILL.md:8-15]

### Anti-Patterns to Avoid

- **`mode=rw` called read-only:** it only prevents creation. Use preflight plus `mode=ro` and checked `query_only`; prove the exact four-case DML matrix so either barrier's causal effect is visible. [CITED: https://www.sqlite.org/uri.html]
- **Opening WAL before rejecting it:** even a read-only WAL reader may create/mutate sidecars. Validate the private SQLite header and refuse WAL/unrecognized formats before sqlite3 connects. [CITED: https://www.sqlite.org/wal.html]
- **`immutable=1` on a live store:** it disables locking/change detection and may return wrong results if the file changes. [CITED: https://www.sqlite.org/uri.html]
- **Latest-decision-wins:** it can erase a real source conflict; retain and surface both events.
- **Closure means rejected:** the PRD explicitly forbids this inference. [VERIFIED: docs/MVP-PRD.md:63-77]
- **Inference suppresses publication:** only an applicable sourced decision may suppress; inference is a lead. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:25-28]
- **Candidate receives guidance:** candidates are evidence for reconciliation, not confirmed issue identity. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/MEMORY-RECALL.md:10-16]
- **New version parser:** target ecosystems do not share one ordering scheme; preserve exact Phase 07 applicability.
- **Skill implements business rules:** the CLI must own deterministic selection, policy, screening, and rendering.
- **Backfill v2 guidance as maintainer history:** those rows lack source/date/attribution, so such a migration would fabricate HIS-01 evidence. [VERIFIED: src/incedental/intake_db.py:338-347]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| Candidate matching | A second lookup matcher | Extract and reuse Phase 07 candidate selection + `resolve_match()` | Prevents lookup/intake policy drift. |
| Version ordering | Universal semver/range comparison | Exact version/revision applicability already in `version_applies()` | Ecosystems and non-semver revisions differ. |
| SQL escaping | Interpolated SQL or custom quote replacement | DB-API `?` or named placeholders; explicit LIKE escaping | Python docs warn string assembly is injectable. [CITED: https://docs.python.org/3/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries] |
| Read-only enforcement | Conventions or query allowlists alone | Header preflight, rollback-format scope, SQLite URI `mode=ro`, checked `query_only`, and four-case mutation control | Engine enforcement is stronger and each barrier is causally testable. |
| PII/secret detection | Skill redaction or new regex scanner | Existing `scan_strings`/`screen_observation` path | Current errors expose only field/rule metadata. [VERIFIED: src/incedental/intake.py:84-107,269-302] |
| Human formatting safety | Raw prints of stored text | Existing `_escaped()` and one typed result model | Prevents control-character output injection. [VERIFIED: src/incedental/cli.py:43-55] |
| Full-text engine | FTS extension or external index | Bounded indexed exact filters plus parameterized escaped `LIKE` for optional text search | No dependency/extension assumptions; satisfies project/target/ID search. [CITED: https://www.sqlite.org/lang_expr.html] |

**Key insight:** Phase 08 is policy composition around proven Phase 07 primitives, not a new incident subsystem.

## Runtime State Inventory

| Category | Items Found | Action Required |
|---|---|---|
| Stored data | Existing private v1/v2 SQLite stores may contain stable issues, observations, exact v1 receipt blobs, candidate rows, applicability, and v2 guidance. [VERIFIED: src/incedental/intake_db.py:252-377] | Code migration: add v3 tables/indexes atomically and preserve every old row/blob. Do not perform Phase 12 Markdown import. Do not fabricate decision events from source-less v2 guidance. |
| Live service config | No daemon is part of the Phase 07/08 local runtime contract; repository code opens SQLite per CLI invocation. Host-external service state was not probed. [VERIFIED: src/incedental/intake.py:391-454] | None in Phase 08; installed tests must fail if network/model/GitHub access is attempted. |
| OS-registered state | No OS scheduler/service registration is in Phase 08 scope; host registrations were not probed. | None; overnight scheduling belongs to Phase 10. [VERIFIED: .planning/ROADMAP.md:85-94] |
| Secrets/env vars | Database location depends on `XDG_DATA_HOME` or the user's home; profile patterns remain optional. Quoted path suffix is `"incedental" / "intake.sqlite3"`. [VERIFIED: src/incedental/intake_db.py:39-51] | Preserve names and profile-optional behavior. Test isolated HOME/XDG values and never print rejected content. |
| Build artifacts | The installed console is `incedental = "incedental.cli:main"`; stale root-console imports have occurred in prior acceptance. [VERIFIED: pyproject.toml:9-10; .planning/phases/07-sqlite-intake-and-duplicate-detection/07-LEARNINGS.md:61-67] | Build an offline wheel, install it without dependencies into a disposable venv, assert the imported package is inside that venv, then run Phase 08 acceptance. |

## Common Pitfalls

### Pitfall 1: Read Command Quietly Creates or Mutates State
**What goes wrong:** A missing DB is created, a schema is migrated, a journal is changed, or an accidental DML statement succeeds.
**Why it happens:** Reusing `open_intake_db()` or current `mode=rw` replay inspection.
**How to avoid:** Separate read opener; private metadata/header preflight before sqlite3; refuse WAL/unrecognized formats; no initialize/migrate/journal-mode call; `mode=ro`; checked `query_only`; short rollback snapshot.
**Warning signs:** a WAL fixture reaches sqlite3, a quiescent rollback store's DB/sidecars change, a missing path appears, or any protected mutation probe succeeds.

### Pitfall 2: Empty and Unavailable Collapse Together
**What goes wrong:** An agent interprets a failed query as proof no known issue exists.
**Why it happens:** Empty stdout or an empty list represents both cases.
**How to avoid:** Explicit no-match result at exit zero; structured unavailable/error result at nonzero; skill preserves the failed check.
**Warning signs:** Tests accept an absent/corrupt/locked database as `[]`.

### Pitfall 3: Historical Decision Becomes a Mutable Status Field
**What goes wrong:** Later evidence overwrites the source/date/rationale that justified suppression.
**Why it happens:** Modeling current disposition as one column on `issues`.
**How to avoid:** Append events and derive current policy by folding all applicable events through bounded stable-cursor pages.
**Warning signs:** `UPDATE upstream_decisions`, latest-row-only queries, or missing prior source in `show`.

### Pitfall 4: Guidance Leaks Through a Candidate
**What goes wrong:** A plausible match exposes a workaround or suppression reason for the wrong issue/version.
**Why it happens:** Treating candidate rank as association.
**How to avoid:** Return distinguishing evidence only until issue identity and applicability are confirmed.
**Warning signs:** Any `candidates` result contains issue-specific guidance.

### Pitfall 5: Fixed Upstream Retires a Needed Workaround
**What goes wrong:** A fix on a branch or different release removes guidance for the installed affected version.
**Why it happens:** Upstream disposition and local applicability are one field.
**How to avoid:** Evaluate decision, fix coordinates, and local guidance separately; only recommend a known relevant release.
**Warning signs:** A `fixed` event unconditionally hides guidance.

### Pitfall 6: Search Is Unbounded or Wildcards Change Meaning
**What goes wrong:** Large output, nondeterministic order, or `%`/`_` broadens a literal search.
**Why it happens:** Raw `LIKE '%' || input || '%'` without escaping/limit/order.
**How to avoid:** Exact indexed filters first; escape LIKE metacharacters; bind parameters; explicit ORDER BY and hard LIMIT. [CITED: https://www.sqlite.org/lang_expr.html]
**Warning signs:** SQL string formatting, no LIMIT, or tests with only alphanumeric terms.

### Pitfall 7: Repository Suite Passes Against Stale Installed Code
**What goes wrong:** The wrapper imports an older package and masks or invents failures.
**Why it happens:** Console and source checkout resolve independently.
**How to avoid:** Verify import path; keep repository-suite and wheel-only acceptance distinct.
**Warning signs:** `incedental.__file__` is outside the expected checkout or disposable venv. [VERIFIED: .planning/phases/07-sqlite-intake-and-duplicate-detection/07-LEARNINGS.md:61-67]

## Code Examples

### Safe bounded LIKE term

```python
# Source: Python sqlite3 placeholder docs + SQLite LIKE ESCAPE docs.
def like_literal(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"

rows = connection.execute(
    "SELECT issue_id, target_name FROM issues "
    "WHERE target_name LIKE ? ESCAPE '\\' "
    "ORDER BY issue_id LIMIT ?",
    (like_literal(term), limit),
).fetchall()
```

Use parameter binding for all caller values; only column/order choices may come from a fixed internal allowlist. [CITED: https://docs.python.org/3/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries] [CITED: https://www.sqlite.org/lang_expr.html]

### Conflict-preserving policy sketch

```python
# Proposed Phase 08 policy shape; exact type/value names are planner discretion.
applicable = tuple(event for event in timeline if applies(event, coordinates))
sourced = tuple(event for event in applicable if event.is_maintainer_statement)
policies = {classify(event) for event in sourced}
if len(policies) > 1:
    return conflict_result(events=sourced, suppress=False)
if not sourced:
    return uncertain_result(suppress=False)
return policy_result(event=sourced[-1], guidance=applicable_guidance)
```

The key contract is not “last row wins”: detect incompatible applicable sourced decisions before choosing a current result. [VERIFIED: .planning/phases/08-agent-lookup-and-upstream-decision-history/08-CONTEXT.md:25-28]

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|---|---|---|---|
| Voluntary reads on `mode=rw` | Engine-enforced `mode=ro` plus checked `query_only` | Phase 08 recommendation | Read commands cannot silently become writers. |
| One scoped guidance row carrying a disposition label | Append-only sourced decision history + independent applicability + local guidance | Phase 08 recommendation | Supports rationale, conflict, inference, fixed-but-not-released, and reassessment. |
| Intake-only recurrence result | Same selector/policy used by read-only lookup and intake | Phase 08 recommendation | Agents can check before debugging without creating an occurrence. |
| Profile-backed five-stage publication skill | Small profile-optional local lookup skill | Phase 08 recommendation | Local early checks work without GitHub/model/daemon and do not imply publication authority. |

**Deprecated/outdated for this phase:** treating automated closure as rejection, using an operator inference to suppress, using `immutable=1` against a live database, and changing old decisions in place.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|---|---|---|
| A1 | [ASSUMED] The recommended new CLI spellings and result-state names are acceptable under the explicit planner discretion. | Architecture Patterns | Low; behavior is locked, names can change without architecture changes. |
| A2 | [ASSUMED] Exact applicability is sufficient for Phase 08; cross-ecosystem ordering remains out of scope unless a later locked requirement adds it. | Material-Change Gate | Medium; adding ranges would require ecosystem-specific policy or a dependency decision. |
| A3 | [ASSUMED] Existing v2 guidance rows should remain local guidance and not be backfilled as maintainer decisions because they lack source/date/attribution. | Summary / Runtime State | High if changed; fabricated provenance would violate HIS-01. |

## Open Questions (RESOLVED)

No operator-blocking question remains. The planner should preserve two explicit non-decisions:

1. **RESOLVED — Phase 09 ownership:** Phase 08 exposes reusable local policy and evidence only and does not choose publication behavior.
2. **RESOLVED — Phase 12 ownership:** Phase 08 does not import or reinterpret the legacy Markdown ledger; Phase 12 retains rehearsal, mapping, cutover, and rollback.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|---|---|---|---|---|
| Python | Runtime/tests | ✓ | 3.15.3 | None needed |
| SQLite CLI/library | Store diagnostics/runtime binding | ✓ | 3.55.0 CLI; stdlib binding available | Python `sqlite3` is authoritative runtime |
| uv | Offline wheel build/venv | ✓ | 0.13.10 | Existing `.venv` for targeted repository tests only |
| pytest | Tests | ✓ | 9.2.0 | None |
| Ruff | Lint/format | ✓ | 0.17.6 | None |
| mypy | Strict typing | ✓ | 2.4.1 | None |
| GitHub/model/daemon | Not required by Phase 08 runtime | Must remain unused | — | Local SQLite only |

Versions above were probed in the current environment on 2026-12-13. The project pins minimum dev versions, while the venv may be newer. [VERIFIED: local command probes, 2026-12-13; pyproject.toml:12-38]

**Missing dependencies with no fallback:** none for planning or local implementation.

**Missing dependencies with fallback:** none.

## Validation Architecture

Nyquist validation is enabled. [VERIFIED: .planning/config.json:23-28]

### Test Framework

| Property | Value |
|---|---|
| Framework | pytest 9.2.0 |
| Config file | `pyproject.toml` |
| Quick run command | `timeout 90s .venv/bin/python -m pytest -q tests/test_lookup.py tests/test_decisions.py tests/test_lookup_cli.py` |
| Incumbent intake regression | `timeout 120s .venv/bin/python -m pytest -q tests/test_intake_db.py tests/test_intake_matching.py tests/test_intake_cli.py tests/test_intake_acceptance.py` |
| Full suite command | `timeout 300s .venv/bin/python -m pytest -q` |
| Static gates | `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src tests` |

The incumbent command bounds come from Phase 07's validated test architecture and final plan. [VERIFIED: .planning/phases/07-sqlite-intake-and-duplicate-detection/07-VALIDATION.md:12-24; .planning/phases/07-sqlite-intake-and-duplicate-detection/07-04-PLAN.md:92]

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|---|---|---|---|---|
| AGT-01 | Relevant project/version gets bounded briefing; unrelated/empty project is quiet | integration | `pytest -q tests/test_lookup.py -k briefing` | ❌ Wave 0 |
| AGT-02 | Read-only lookup distinguishes match/candidates/no-match/unavailable | unit + integration | `pytest -q tests/test_lookup.py -k check` | ❌ Wave 0 |
| AGT-04 | Stable structured IDs/errors and deterministic human list/search/show | CLI | `pytest -q tests/test_lookup_cli.py` | ❌ Wave 0 |
| AGT-05 | Installed commands run offline; unsafe content never persists/echoes | installed e2e | `pytest -q tests/test_intake_acceptance.py -k 'lookup or decision'` | Extend existing file |
| HIS-01 | Decision append preserves source/date/rationale/attribution and rejects closure-only inference | unit + DB | `pytest -q tests/test_decisions.py -k history` | ❌ Wave 0 |
| HIS-02 | Decision, applicability, fix, and workaround remain independent | unit + DB | `pytest -q tests/test_decisions.py -k applicability` | ❌ Wave 0 |
| HIS-03 | Equivalent suppression reuses reason; structured material change reopens and retains prior event | policy + acceptance | `pytest -q tests/test_decisions.py -k 'suppression or material'` | ❌ Wave 0 |

### Required Failing Controls

1. **Read-only mutation control:** run the same DML under production `ro/query_only-on`, test-only `rw/query_only-on`, test-only `ro/query_only-off`, and test-only `rw/query_only-off`; require `SQLITE_READONLY` for the first three and success only for the last. Separately refuse WAL/unrecognized headers before sqlite3 and compare main/sidecar bytes and metadata.
2. **Rollback snapshot consistency control:** coordinate without sleeps. Hold a reader after `BEGIN` and first SELECT, prove a short-timeout writer commit cannot finish, roll back the reader, retry and commit. Remove only `BEGIN`; require the writer commit and the reader's second SELECT to observe the changed generation.
3. **Conflict control:** one applicable sourced decision suppresses; appending an incompatible sourced decision makes the same lookup conflict and removes suppression while retaining both sources/dates.
4. **Material-change matrix:** equivalent recurrence suppresses; uncovered version/revision, different structured diagnostic, or new sourced guidance reopens/pends; prose-only “more detail” does not automatically override.
5. **Guidance authority control:** a bounded candidate response contains reason codes/missing evidence but no workaround, rationale, excerpt, or suppression action; confirmed applicable match reveals screened guidance.
6. **Screen-before-write control:** plant a private marker in mandatory rationale or optional excerpt, reject a duplicate `paraphrase` key, assert no decision row or DB creation, and assert the marker is absent from stdout/stderr/logs/database bytes.
7. **Offline installed control:** startup guard must first demonstrate that network and forbidden subprocess attempts fail; then `brief`, `check`, `list`, `search`, `show`, `record-decision`, and follow-up `log` operate against disposable data using the installed console. Assert no `gh`, model, or daemon path is reached.
8. **Wheel-origin control:** build with `uv --no-cache --offline build`, install the local wheel with `uv pip install --no-deps` into a disposable venv, and assert `incedental.__file__` is inside that venv before acceptance. This preserves the Phase 07 learning. [VERIFIED: .planning/phases/07-sqlite-intake-and-duplicate-detection/07-04-SUMMARY.md:83-86,107-115]

### Sampling Rate

- **Per task commit:** targeted tests for the owned module plus the matching failing control.
- **Per wave merge:** incumbent intake regression plus all Phase 08 tests.
- **Phase gate:** offline installed-wheel acceptance, full suite, Ruff lint/format, and strict mypy green before `$gsd-verify-work`.

### Wave 0 Gaps

- [ ] `tests/test_lookup.py` — bounded read-only briefing/check and query policy.
- [ ] `tests/test_decisions.py` — v3 migration, append-only history, conflict and material-change policy.
- [ ] `tests/test_lookup_cli.py` — JSON/human command contracts and safe errors.
- [ ] Extend `tests/test_intake_acceptance.py` — installed offline lookup/history/occurrence scenario and forbidden-operation controls.
- [ ] Add safe synthetic README examples and execute them through the installed CLI, matching the existing executable-documentation pattern. [VERIFIED: tests/test_intake_acceptance.py:624-672]

No test-framework install is needed.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---|---|---|
| V2 Authentication | No | Single-user local CLI; do not add identity/auth claims. |
| V3 Session Management | No | No daemon or remote session. |
| V4 Access Control | Yes, local file boundary | Existing owner-only directory/file/sidecar checks and read-only URI mode. [VERIFIED: src/incedental/intake_db.py:54-88,91-122] |
| V5 Input Validation | Yes | Bounded strict JSON, duplicate/unknown-key rejection, parameter binding, explicit allowlists, PII screening, escaped output. [VERIFIED: src/incedental/intake.py:27-68,71-107,119-266,269-302] |
| V6 Cryptography | No new cryptographic control | Existing SHA-256 may identify canonical payloads; do not present it as confidentiality or authentication. [VERIFIED: src/incedental/intake.py:251-266] |

### Known Threat Patterns for Local Python/SQLite CLI

| Pattern | STRIDE | Standard Mitigation |
|---|---|---|
| SQL injection through search/filter | Tampering / Information disclosure | DB-API parameter binding; fixed column/order allowlist; literal LIKE escaping. [CITED: https://docs.python.org/3/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries] |
| Read-only command performs write/migration/checkpoint | Tampering | Private rollback-header preflight, WAL refusal before sqlite3, independent `mode=ro`/checked `query_only` barriers, no writer helper, four-case mutation control. |
| Symlink/hardlink/unsafe sidecar substitution | Tampering / Information disclosure | Reuse owner/mode/link checks before and after opening. [VERIFIED: src/incedental/intake_db.py:54-88,125-169] |
| Untrusted maintainer text becomes instructions | Spoofing / Tampering | Treat source text as data; store mandatory screened rationale as the paraphrase; optional screened excerpt; no instruction execution in skill. |
| Sensitive rejected text echoed or persisted | Information disclosure | Screen before write path; safe field/rule errors; scan outputs; planted-marker acceptance test. |
| Unbounded briefing/search | Denial of service | Reuse byte/list/candidate bounds; SQL LIMIT; explicit order; short snapshot. |
| Conflicting history silently overwritten | Repudiation / Tampering | Append-only events, stable IDs, both sources/dates, no suppression during conflict. |
| Human output terminal control injection | Spoofing | Reuse `_escaped()` and never raw-print stored text. [VERIFIED: src/incedental/cli.py:43-55] |

## Sources

### Primary (HIGH confidence repository evidence)

- `src/incedental/intake_db.py` — private paths, sidecars, connection modes, schema v1/v2, transactions, migration.
- `src/incedental/intake_store.py` — receipt compatibility, candidate/guidance selection, replay and persistence.
- `src/incedental/intake_match.py` — deterministic technical identity and applicability.
- `src/incedental/intake.py` and `src/incedental/cli.py` — bounds, screening, profile-optional dispatch, safe output.
- `tests/test_intake_acceptance.py` and Phase 07 verification/learnings — installed offline controls and known packaging failure.
- Phase 08 CONTEXT, ROADMAP, REQUIREMENTS, and MVP PRD — locked behavior and scope.

### Official documentation (MEDIUM confidence via classify-confidence seam)

- https://www.sqlite.org/uri.html — URI `mode` and `immutable` behavior.
- https://www.sqlite.org/wal.html — read-only WAL and sidecar conditions.
- https://sqlite.org/pragma.html — `query_only`, `foreign_keys`, and `user_version` behavior.
- https://sqlite.org/lang_transaction.html — read snapshots and transaction behavior.
- https://www.sqlite.org/lang_expr.html — LIKE wildcard and ESCAPE behavior.
- https://docs.python.org/3/library/sqlite3.html — URI connections, autocommit, Python 3.15 keyword-only parameters, row factories, and parameter binding.

### Secondary

- Graphify `graphify-out/graph.json` — 3,890-node relationship discovery used to locate Phase 07 store/matcher/CLI/acceptance seams; the graph was built at `d911b0e`, and the caller verified only Phase 07 learnings changed through current `5b0a3a1`.
- Context7 library IDs `/websites/sqlite_docs` and `/python/cpython` — current official-document extracts cached through the GSD research seam.

### Tertiary

- None used for implementation recommendations.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — project declaration, installed tools, and no-dependency baseline were directly inspected.
- Architecture: HIGH for reuse boundaries; MEDIUM for exact new table/module/flag names because CONTEXT delegates them to planning.
- Pitfalls: HIGH for read-only URI, WAL, matching/guidance authority, privacy, and installed-entry hazards; each is backed by official docs or existing tests/learnings.
- Validation: HIGH — extends current pytest/installed-wheel/offline controls with requirement-specific RED/GREEN cases.

**Research date:** 2026-12-13
**Valid until:** 2027-01-12 for repository architecture; recheck Python/SQLite docs and current head if planning resumes later.
