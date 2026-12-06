# Phase 1: Project Scaffold, Shared Models & Profile Config - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-04
**Phase:** 01-project-scaffold-shared-models-profile-config
**Areas discussed:** Profile strictness, Path checks, Phase-1 CLI surface, Error reporting

Questions were asked through DevFlow `devflow_ask`; `answered_by` is recorded per answer.

---

## Profile strictness

| Option | Description | Selected |
|--------|-------------|----------|
| Reject (fail fast) | Unknown key → stderr error, non-zero exit | ✓ |
| Warn and ignore | Stderr warning, continue | |
| Ignore silently | Simplest; typos unnoticed | |

**Choice:** Reject unknown top-level keys (answered_by: denniyahh)

| Option | Description | Selected |
|--------|-------------|----------|
| Only `status` required | Others optional; commands degrade | |
| status, component, artifact, summary required | Clustering/drafting inputs mandatory | ✓ |
| All seven required | Strictest | |

**Choice:** core four roles required (answered_by: denniyahh; differs from the recommended "only status")

| Option | Description | Selected |
|--------|-------------|----------|
| Reject unknown roles + validate formats | owner/name, semver, fork_labels shape | ✓ |
| Reject unknown roles, types only | No format checks | |
| Allow extra roles | Passthrough | |

**Choice:** strict (answered_by: triage:jev)

---

## Path checks

| Option | Description | Selected |
|--------|-------------|----------|
| Defer to the subcommand that uses it | Loader only expands paths | ✓ |
| Check all at load time | Missing path fails every command | |

**Choice:** defer (answered_by: denniyahh)

| Option | Description | Selected |
|--------|-------------|----------|
| Must be relative; reject absolute or `..` escape at load | Containment check, existence later | ✓ |
| Allow absolute paths too | No containment check | |

**Choice:** relative + contained (answered_by: triage:jev)

---

## Phase-1 CLI surface

| Option | Description | Selected |
|--------|-------------|----------|
| Register all 7 SPEC subcommands as stubs | Validate config, then "not implemented yet", exit 1 | ✓ |
| No subcommands yet | Bare `--config` loads profile | |

**Choice:** stubs (answered_by: denniyahh)

| Option | Description | Selected |
|--------|-------------|----------|
| Always required | No hidden config source | ✓ |
| Required, or INCEDENTAL_CONFIG env var | Flag wins over env | |

**Choice:** always required (answered_by: denniyahh)

---

## Error reporting

| Option | Description | Selected |
|--------|-------------|----------|
| Collect all schema errors | One line per problem with key path | ✓ |
| Stop at first error | Simpler | |

**Choice:** collect all (answered_by: denniyahh)

| Option | Description | Selected |
|--------|-------------|----------|
| Exit 2, plain text on stderr | Unreadable file = exit 1 | ✓ |
| Exit 2, JSON errors on stderr | Machine-readable | |
| Exit 1 for all profile errors | 2 kept for PII gate | |

**Choice:** exit 2 plain text (answered_by: triage:jev)

---

## Claude's Discretion

- Which shared models `models.py` defines in Phase 1 (operator chose "ready for context" rather than discussing it).

## Deferred Ideas

- `incedental validate` / `init` — already v2 PROF-01.
