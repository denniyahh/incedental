# Phase 2: Lossless Markdown Parser & Atomic Status Updater - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-06
**Phase:** 02-lossless-markdown-parser-atomic-status-updater
**Areas discussed:** Entry boundaries & anchors, Status & version vocabulary, Fields & malformed entries, Line spans & losslessness, apply-status contract, Atomic write mechanics
**Mode:** `--auto` — [auto] selected all gray areas; each resolved to the recommended option without operator input.

---

## Entry boundaries & anchors

| Option | Selected |
|--------|----------|
| date:sha256[:8] of normalised heading, -N suffix on collision (ARCHITECTURE.md) | ✓ |
| Hard error on collision |  |
| Raw heading hash, no normalisation |  |

**User's choice:** [auto] recommended default
**Notes:** Non-date `## ` outside fence → exit 2 (recommended) over silently treating as non-entry.

---

## Status & version vocabulary

| Option | Selected |
|--------|----------|
| Closed StatusKind incl. closed/other/missing; unknown token → other | ✓ |
| Unknown token → error |  |

**User's choice:** [auto] recommended default
**Notes:** Version emitted as raw + package + X.Y.Z norm; unknown → null.

---

## Fields & malformed entries

| Option | Selected |
|--------|----------|
| Unmapped labels kept in extra_fields; duplicate mapped label → exit 2; missing roles → null | ✓ |
| Missing required roles → error |  |

**User's choice:** [auto] recommended default

---

## Line spans & losslessness

| Option | Selected |
|--------|----------|
| 1-based inclusive spans; split on LF only; prove round-trip by test, no raw text in output | ✓ |
| Emit raw text per entry |  |

**User's choice:** [auto] recommended default

---

## apply-status contract

| Option | Selected |
|--------|----------|
| All-or-nothing batch, CAS on exact status_raw, diff inside stdout JSON, no Status insertion | ✓ |
| Apply non-conflicting updates, skip the rest |  |
| Diff as raw stdout |  |

**User's choice:** [auto] recommended default
**Notes:** Diff-in-JSON keeps the Phase 1 stdout contract (D-05).

---

## Atomic write mechanics

| Option | Selected |
|--------|----------|
| Resolve symlink, same-dir temp, copy mode, fsync, re-read check, os.replace, fsync dir | ✓ |
| Add file locking |  |

**User's choice:** [auto] recommended default

---

## Claude's Discretion

Internal parser structure, dataclass names, module/test layout, diff header paths.

## Deferred Ideas

- Inserting missing Status lines.
- File locking for concurrent writers.
