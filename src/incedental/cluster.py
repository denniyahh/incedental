"""Partition parsed incidents and render their local cluster review data."""

import hashlib
import json

from incedental.models import FieldRole, IncidentEntry, StatusKind

SCHEMA_VERSION = 1


def _render_cluster(
    members: tuple[IncidentEntry, ...],
    component_key: str | None,
    artifact_key: str | None,
) -> dict[str, object]:
    ordered = sorted(members, key=lambda entry: entry.anchor)
    anchors = [entry.anchor for entry in ordered]
    encoded = json.dumps(anchors, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    newest = max(ordered, key=lambda entry: (entry.date, entry.heading_line))
    summary = newest.fields[FieldRole.SUMMARY]
    if not summary or not summary.strip():
        summary = newest.heading.removeprefix(newest.date).strip()
    evidence = dict.fromkeys(
        snippet
        for entry in ordered
        if (snippet := entry.fields[FieldRole.EVIDENCE]) and snippet.strip()
    )
    return {
        "cluster_id": f"C-{hashlib.sha256(encoded).hexdigest()}",
        "component_key": component_key,
        "artifact_key": artifact_key,
        "entry_anchors": anchors,
        "entry_count": len(ordered),
        "date_range": [min(entry.date for entry in ordered), newest.date],
        "newest_version": newest.version_norm,
        "below_min_version": False,
        "priority_hint": None,
        "representative_summary": summary,
        "evidence_snippets": list(evidence),
    }


def cluster_output(entries: tuple[IncidentEntry, ...]) -> dict[str, object]:
    """Render linked incidents and the clusters of unlinked open incidents."""
    pre_linked: list[dict[str, object]] = []
    clusters: list[dict[str, object]] = []
    non_open = 0
    for entry in sorted(entries, key=lambda entry: entry.anchor):
        if entry.upstream_refs:
            pre_linked.append(
                {
                    "anchor": entry.anchor,
                    "status_kind": entry.status_kind.value,
                    "upstream_refs": list(entry.upstream_refs),
                }
            )
        elif entry.status_kind == StatusKind.OPEN:
            component = (entry.fields[FieldRole.COMPONENT] or "").strip() or None
            artifact = (entry.fields[FieldRole.ARTIFACT] or "").strip() or None
            clusters.append(_render_cluster((entry,), component, artifact))
        else:
            non_open += 1

    return {
        "schema_version": SCHEMA_VERSION,
        "total_entries": len(entries),
        "counts": {
            "pre_linked": len(pre_linked),
            "non_open": non_open,
            "open_unlinked": len(clusters),
            "clusters": len(clusters),
        },
        "pre_linked": pre_linked,
        "clusters": clusters,
    }
