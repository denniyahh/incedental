"""Partition parsed incidents and render their local cluster review data."""

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from itertools import combinations

from incedental.models import FieldRole, IncidentEntry, StatusKind

SCHEMA_VERSION = 1
_CHECKOUT = r"\.worktrees/ ?[^/\s][^/]*"
_CHECKOUT_PATH = re.compile(rf"(?:/|[^/\s][^/]*(?<!\s)/)*?{_CHECKOUT}")
_WORKTREE_PREFIX = re.compile(rf"^{_CHECKOUT_PATH.pattern}/")
_PATH_ROOT = r"(?:/|[a-z]:/|\.\.?/)"
_WORKTREE_SUFFIX = re.compile(
    rf"^(?:(?P<rooted>.+) in {_PATH_ROOT}|(?P<relative>.+) in ){_CHECKOUT_PATH.pattern}$"
)
_PHASE_PLAN = re.compile(
    r"^\.planning/phases/(?P<phase>[0-9]+(?:\.[0-9]+)*)-(?P<slug>[^/]+)/"
    r"(?P=phase)-(?P<slot>[0-9]+)-plan\.md$"
)
_CODE_SPAN = re.compile(r"(?<!`)(?P<ticks>(?>`+))(?P<code>[^\n]+?)(?<!`)(?P=ticks)(?!`)")
_TEXT_SPAN = re.compile(
    rf"[([{{<*_~]*(?:{_CODE_SPAN.pattern}|"
    r"""(?P<quote>["'])(?P<quoted>[^\n]+?)(?P=quote)(?=$|[\s)\]}>*_~.,;:!?]))"""
    # Leave a quote after label punctuation or a Markdown opener for the quoted branch.
    r"""|(?P<bare>[^\s`]+?(?=$|[\s`]|(?<=[([{<*_~:=])["'])|`+)"""
)
_MARKDOWN_SPAN = re.compile(r"(?P<mark>\*\*|__|~~|\*|_)(?P<path>.+)(?P=mark)")
_IN_CHECKOUT = re.compile(r"[)\]}>*_~]*\s+in\s+", re.IGNORECASE)
_LINE_POSITION = re.compile(r"(?::[0-9]+|#l[0-9]+)$")
_PROSE_PATH_BOUNDARY = re.compile(rf"\s+(?:at\s+|(?={_PATH_ROOT}))", re.IGNORECASE)
_TOKEN = re.compile(r"[^\W_]+")

type _Group = tuple[list[IncidentEntry], tuple[str | None, str | None]]


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _normalize_key(value: str | None) -> str | None:
    return " ".join(_fold(value or "").replace("\\", "/").split()) or None


def _artifact_path(value: str | None) -> str | None:
    key = _normalize_key(value)
    if key is None:
        return None
    if suffix := _WORKTREE_SUFFIX.fullmatch(key):
        # Prefer an explicit checkout root, then the last separator before a relative checkout.
        key = suffix["rooted"] or suffix["relative"]
    return _WORKTREE_PREFIX.sub("", key).removeprefix("./") or None


def _artifact_key(path: str | None) -> str | None:
    if path is None:
        return None
    return _PHASE_PLAN.sub(r".planning/phases/{phase}-\g<slug>/{phase}-\g<slot>-plan.md", path)


def _artifact_field_path(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text.startswith(("`", '"', "'")):
        return _artifact_path(text)
    span = _TEXT_SPAN.match(text)
    if span and span.end() == len(text) and (content := span["code"] or span["quoted"]) is not None:
        return _artifact_path(content)
    # Preserve delimiters in partial or composite spans.
    return _normalize_key(text)


def _span_text(span: re.Match[str]) -> str:
    if (quoted := span["code"] or span["quoted"]) is not None:
        return quoted
    path = span["bare"].lstrip("([{<").rstrip(")]}>.,;:!?")
    if markup := _MARKDOWN_SPAN.fullmatch(path):
        return markup["path"].lstrip("([{<").rstrip(")]}>.,;:!?")
    return path


def _is_artifact_mention(path: str, artifact_key: str) -> bool:
    if "/" not in path and "\\" not in path:
        return False
    if (normalized := _artifact_path(path)) is None:
        return False
    return _artifact_key(normalized) == artifact_key or (
        (position := _LINE_POSITION.search(normalized)) is not None
        and _artifact_key(normalized[: position.start()]) == artifact_key
    )


def _leading_prose(text: str, artifact_key: str, whole_path_matches: bool) -> str | None:
    path_text = text.replace("\\", "/")
    first_slash = path_text.find("/")
    boundary = _PROSE_PATH_BOUNDARY.search(path_text, 0, first_slash + 1)
    if boundary is None or not _is_artifact_mention(path_text[boundary.end() :], artifact_key):
        return None
    prose = text[: boundary.start()]
    # A single word before " at " can belong to an unrooted directory, as in "work at home".
    if (
        whole_path_matches
        and not re.match(_PATH_ROOT, path_text[boundary.end() :], re.IGNORECASE)
        and len(set(_TOKEN.findall(_fold(prose)))) < 2
    ):
        return None
    return prose


def _mask_artifact_mentions(text: str, artifact_key: str, *, scan_delimited: bool = True) -> str:
    parts: list[str] = []
    copied_until = 0
    for span in _TEXT_SPAN.finditer(text):
        if span.start() < copied_until:
            continue
        path = _span_text(span)
        end = span.end()
        if suffix_intro := _IN_CHECKOUT.match(text, end):
            suffix = _TEXT_SPAN.match(text, suffix_intro.end())
            if suffix and _CHECKOUT_PATH.fullmatch(_normalize_key(_span_text(suffix)) or ""):
                path = f"{path} in {_span_text(suffix)}"
                end = suffix.end()
        matches_path = _is_artifact_mention(path, artifact_key)
        if scan_delimited and (delimited := span["code"] or span["quoted"]) is not None:
            group = "code" if span["code"] is not None else "quoted"
            if (prose := _leading_prose(delimited, artifact_key, matches_path)) is not None:
                parts.extend((text[copied_until : span.start(group)], prose))
                copied_until = end
                continue
            if not matches_path:
                masked = _mask_artifact_mentions(delimited, artifact_key, scan_delimited=False)
                if masked != delimited:
                    parts.extend((text[copied_until : span.start(group)], masked))
                    copied_until = span.end(group)
                    continue
        if matches_path:
            parts.append(text[copied_until : span.start()])
            copied_until = end
    parts.append(text[copied_until:])
    return " ".join(parts)


def _incident_tokens(entry: IncidentEntry, artifact_key: str) -> set[str]:
    heading = entry.heading.removeprefix(entry.date)
    summary = entry.fields[FieldRole.SUMMARY] or ""
    text = " ".join(_mask_artifact_mentions(part, artifact_key) for part in (heading, summary))
    component = _normalize_key(entry.fields[FieldRole.COMPONENT]) or ""
    path = _artifact_field_path(entry.fields[FieldRole.ARTIFACT]) or ""
    return set(_TOKEN.findall(_fold(text))) - set(_TOKEN.findall(f"{component} {path}"))


def _connected_groups(entries: list[IncidentEntry], artifact_key: str) -> list[list[IncidentEntry]]:
    parents = list(range(len(entries)))
    sizes = [1] * len(entries)
    tokens = [_incident_tokens(entry, artifact_key) for entry in entries]

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    active = (index for index, words in enumerate(tokens) if words)
    for left, right in combinations(active, 2):
        shared = len(tokens[left] & tokens[right])
        union = len(tokens[left]) + len(tokens[right]) - shared
        if shared < 2 or 2 * shared < union:
            continue
        left_root, right_root = root(left), root(right)
        if left_root == right_root:
            continue
        if sizes[left_root] < sizes[right_root]:
            left_root, right_root = right_root, left_root
        parents[right_root] = left_root
        sizes[left_root] += sizes[right_root]

    members: dict[int, list[IncidentEntry]] = defaultdict(list)
    for index, entry in enumerate(entries):
        members[root(index)].append(entry)
    return list(members.values())


def _render_cluster(
    members: list[IncidentEntry],
    component_key: str | None,
    artifact_key: str | None,
    min_version_for_active: tuple[int, int, int] | None,
) -> dict[str, object]:
    ordered = sorted(members, key=lambda entry: entry.anchor)
    anchors = [entry.anchor for entry in ordered]
    encoded = json.dumps(anchors, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    newest = max(ordered, key=lambda entry: (entry.date, entry.heading_line))
    below_min_version = (
        min_version_for_active is not None
        and newest.version_norm is not None
        and tuple(map(int, newest.version_norm.split("."))) < min_version_for_active
    )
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
        "below_min_version": below_min_version,
        "priority_hint": "check-fixed-on-base-first" if below_min_version else None,
        "representative_summary": summary,
        "evidence_snippets": list(evidence),
    }


def cluster_output(
    entries: tuple[IncidentEntry, ...], min_version_for_active: tuple[int, int, int] | None = None
) -> dict[str, object]:
    """Render linked incidents and the clusters of unlinked open incidents."""
    pre_linked: list[dict[str, object]] = []
    groups: list[_Group] = []
    buckets: dict[tuple[str, str], list[IncidentEntry]] = defaultdict(list)
    non_open = 0
    open_unlinked = 0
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
            open_unlinked += 1
            component = _normalize_key(entry.fields[FieldRole.COMPONENT])
            artifact = _artifact_key(_artifact_field_path(entry.fields[FieldRole.ARTIFACT]))
            if component is None or artifact is None:
                groups.append(([entry], (component, artifact)))
            else:
                buckets[component, artifact].append(entry)
        else:
            non_open += 1

    for key, candidates in buckets.items():
        groups.extend((members, key) for members in _connected_groups(candidates, key[1]))
    # Members inherit anchor order from the partition loop.
    groups.sort(key=lambda group: group[0][0].anchor)
    clusters = [
        _render_cluster(members, *key, min_version_for_active=min_version_for_active)
        for members, key in groups
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "total_entries": len(entries),
        "counts": {
            "pre_linked": len(pre_linked),
            "non_open": non_open,
            "open_unlinked": open_unlinked,
            "clusters": len(clusters),
        },
        "pre_linked": pre_linked,
        "clusters": clusters,
    }
