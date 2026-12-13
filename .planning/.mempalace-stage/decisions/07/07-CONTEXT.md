# Phase 07 — SQLite Intake and Duplicate Detection Context

**Gathered** 2026-12-13
**Status** Ready for planning

<domain>
## Phase Boundary

Deliver offline, profile-optional SQLite intake for named, unconfigured, or unknown dependencies. Record individual observations, recognize confirmed recurrences, and preserve uncertain matches for reconciliation. Phase 07 covers AGT-03, DUP-01 through DUP-03, and DB-01. The roadmap schedules lookup and history, GitHub publication, overnight processing, and legacy cutover in later phases.

</domain>

<decisions>
## Implementation Decisions

### Intake CLI and retries

- **D-01:** Accept one JSON observation from stdin by default, --input FILE, or --input -. Use the same validation and screening in every case.
- **D-02:** Require a caller-generated key before the first attempt. Reuse it for a retry. Use a fresh key for a distinct occurrence even if its evidence is identical. Return the original result on replay and reject changed submissions under the same key.
- **D-03:** Preserve supplied provenance. Fill missing reporting-project fields only from reliable local Git context, record their source, and leave unavailable values unknown. Keep project revision distinct from dependency version or revision. Preserve provenance captured at first acceptance on replay.
- **D-04:** Compare validated caller-supplied values. Ignore JSON document whitespace and object key order. Retain whitespace inside evidence strings. Preserve the original result and provenance on replay.

### Confirmed recurrences

- **D-05:** Require one match on a known target, failing operation, and specific technical diagnostic. Missing operation leaves a candidate for reconciliation.
- **D-06:** Require recorded evidence that covers a different reported version. For an unknown version, require evidence that version does not affect the match. Otherwise preserve the candidate for reconciliation.
- **D-07:** An explicit repository and issue reference can confirm a recurrence when it resolves uniquely to an issue already linked in SQLite and the supplied evidence is consistent.
- **D-08:** If an explicit reference and a strong fingerprint identify different issues, keep the observation pending and retain both candidates with their matching evidence.

### Ambiguous submissions

- **D-09:** Create a canonical issue when target, operation, diagnostic and version evidence establish a distinct failure. Keep incomplete observations pending even if there are zero candidates.
- **D-10:** Return a stable observation ID, pending reason, bounded candidate issue IDs with privacy-safe reasons, and a next action. Retain full match evidence locally for reconciliation.
- **D-11:** Refer to the existing observation ID and follow up during reconciliation. Reserve fresh submission keys for distinct occurrences. Phase 07 returns the ID and next action.
- **D-12:** Reserve issue-specific guidance for confirmed, applicable matches. Pending receipts can suggest evidence to collect.

### Local database and private evidence

- **D-13:** Default to a private per-user database at the platform application-data location. On Linux use an incedental directory under `$XDG_DATA_HOME` with the standard `~/.local/share` fallback. Provide an explicit path override.
- **D-14:** Keep accepted diagnostics private by default. Require explicitly supplied publishable text and screen it separately.
- **D-15:** If screening rejects any field, reject the entire submission before persisting evidence or claiming the key. Return a safe field identifier and rule code without echoing the value. A corrected submission may reuse the key.
- **D-16:** Automatically upgrade supported older schemas in a transaction before writing intake. A failed upgrade preserves the previous schema and returns an actionable error. Stop before writing to an unsupported newer schema.

### Planner discretion

Choose SQLite table and index layout, ID encoding, diagnostic normalization, version evidence representation, and precise response field names within the approved contracts. Preserve the repository’s zero-runtime-dependency Python baseline. Prove transaction recovery, concurrent recurrence handling, replay stability, and screening with failing and passing controls.

</decisions>

<canonical_refs>
## Canonical References

- `.planning/ROADMAP.md` and `.planning/REQUIREMENTS.md` define Phase 07 scope and acceptance.
- `docs/MVP-PRD.md` defines intake, duplicate detection, storage, and cross-phase acceptance scenarios.
- `.planning/PROJECT.md` defines the product baseline and implementation constraints.
- `docs/SPEC.md` describes the existing Markdown workflow and privacy protections.
- `src/incedental/cli.py`, `src/incedental/pii.py`, `src/incedental/cluster.py`, and `src/incedental/journal.py` provide existing integration points and patterns.

</canonical_refs>

<code_context>
## Existing Code Insights

- `src/incedental/cli.py` uses argparse and currently loads a required profile. The new intake command needs offline, profile-optional dispatch.
- `src/incedental/pii.py` provides logical-string scanning and safe findings that intake can reuse.
- `src/incedental/cluster.py` groups legacy log entries. Its heuristics can inform candidate evidence. Confirmed SQLite attachment follows the stricter criteria above.
- `src/incedental/journal.py` provides prior art for restrictive local file handling and recoverable writes. SQLite transactions own intake durability.

</code_context>

<specifics>
## Specific Ideas

- Support `generate_observation | incedental log`, `incedental log --input observation.json`, and `incedental log --input -` through the same bounded JSON validation pipeline.
- Hold a timeout during publish separate from a timeout during install. A replay after Git HEAD changes returns the original receipt and captured provenance.

</specifics>

<deferred>
## Deferred Ideas

Follow-up evidence uses the observation ID during reconciliation. Later phases own the reconciliation workflow and broader lookup interfaces. No pending todos matched Phase 07.

</deferred>
