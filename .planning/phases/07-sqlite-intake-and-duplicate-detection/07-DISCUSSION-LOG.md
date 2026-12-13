# Phase 07 — SQLite Intake and Duplicate Detection Discussion Log

> Audit trail for human review. Planning uses 07-CONTEXT.md.

**Date** 2026-12-13
**Areas discussed** Intake CLI and retries, confirmed recurrences, ambiguous submissions, local database and private evidence

The operator selected all four areas and confirmed readiness to record the decisions.

## Intake CLI and retries

| Question | Options considered | Selected outcome |
| --- | --- | --- |
| How should incedental log accept a structured incident? | JSON from stdin or a file / JSON from stdin only / JSON from a file only | D-01. Accept one JSON observation from stdin by default, --input FILE, or --input -. Use the same validation and screening in every case. |
| Should every observation require a caller-generated submission key? | Require a caller-generated key / Make the key optional for one-off submissions | D-02. Require a caller-generated key before the first attempt. Reuse it for a retry. Use a fresh key for a distinct occurrence even if its evidence is identical. Return the original result on replay and reject changed submissions under the same key. |
| How should intake handle missing project or revision provenance? | Fill only from reliable local Git context and record the source / Use caller-supplied provenance only | D-03. Preserve supplied provenance. Fill missing reporting-project fields only from reliable local Git context, record their source, and leave unavailable values unknown. Keep project revision distinct from dependency version or revision. Preserve provenance captured at first acceptance on replay. |
| Should equivalent JSON formatting count as the same submission? | Compare validated caller-supplied values / Require byte-for-byte identical JSON | D-04. Compare validated caller-supplied values. Ignore JSON document whitespace and object key order. Retain whitespace inside evidence strings. Preserve the original result and provenance on replay. |

## Confirmed recurrences

| Question | Options considered | Selected outcome |
| --- | --- | --- |
| When should a local fingerprint automatically attach? | Require target, operation, and diagnostic / Permit missing operation | D-05. Require one match on a known target, failing operation, and specific technical diagnostic. Missing operation leaves a candidate for reconciliation. |
| When can a fingerprint attach across different or unknown versions? | Require recorded applicability or version independence / Attach unless contradicted / Require the same known version | D-06. Require recorded evidence that covers a different reported version. For an unknown version, require evidence that version does not affect the match. Otherwise preserve the candidate for reconciliation. |
| Can an explicit linked issue reference confirm an incomplete fingerprint? | Permit unique, consistent linked reference / Also require complete fingerprint | D-07. Yes, if the repository and issue reference resolves uniquely in SQLite and supplied evidence contains no conflict. |
| What if an explicit reference and a strong fingerprint identify different issues? | Keep pending with both candidates / Attach to explicit reference and flag mismatch | D-08. Keep the observation pending and retain both candidates with their matching evidence. |

## Ambiguous submissions

| Question | Options considered | Selected outcome |
| --- | --- | --- |
| When should a report with zero plausible matches create an issue? | Create when evidence establishes a distinct failure / Create whenever there are zero candidates / Keep all unmatched observations pending | D-09. Create a canonical issue when target, operation, diagnostic and version evidence establish a distinct failure. Keep incomplete observations pending even if there are zero candidates. |
| What should a pending receipt include? | Include safe candidate IDs and reasons / Return only observation ID and pending reason | D-10. A stable observation ID, pending reason, bounded candidate issue IDs with privacy-safe reasons, and a next action. Retain full match evidence locally for reconciliation. |
| How should follow-up evidence for the same occurrence be handled? | Follow up using the existing observation ID / Submit the enriched report as a second observation | D-11. Refer to the existing observation ID and follow up during reconciliation. Reserve fresh submission keys for distinct occurrences. Phase 07 returns the ID and next action. |
| May an unconfirmed candidate supply a workaround? | Reserve workarounds for confirmed matches / Show candidate workarounds labeled unconfirmed | D-12. Reserve issue-specific guidance for confirmed, applicable matches. Pending receipts can suggest evidence to collect. |

## Local database and private evidence

| Question | Options considered | Selected outcome |
| --- | --- | --- |
| How should agents locate SQLite? | Per-user default with override / Require explicit database path | D-13. Default to a private per-user database at the platform application-data location. On Linux use an incedental directory under `$XDG_DATA_HOME` with the standard `~/.local/share` fallback. Provide an explicit path override. |
| How should screened diagnostics be stored? | Private by default / Automatically include screened diagnostics in publishable draft | D-14. Keep accepted diagnostics private by default. Require explicitly supplied publishable text and screen it separately. |
| What happens when screening rejects a field? | Reject entire observation / Save remaining fields | D-15. Reject the entire submission before persisting evidence or claiming the key. Return a safe field identifier and rule code without echoing the value. A corrected submission may reuse the key. |
| Who initiates a schema upgrade? | Automatic transactional upgrade / Explicit upgrade first | D-16. Automatically upgrade supported older schemas in a transaction before writing intake. A failed upgrade preserves the previous schema and returns an actionable error. Stop before writing to an unsupported newer schema. |

## Planner discretion

Low-level storage, normalization, and response schema details are listed in the context.

## Deferred Ideas

The follow-up mechanism belongs with reconciliation.
