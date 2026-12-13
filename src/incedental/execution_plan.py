"""Strict, immutable local execution approvals."""

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from incedental.config import Profile
from incedental.models import FieldRole
from incedental.parser import (
    MAX_UPDATES_BYTES,
    InputError,
    InputReadError,
    markdown_prose_lines,
    read_input,
)

_APPROVAL_ID = re.compile(r"[0-9a-f]{32}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
MAX_ISSUE_NUMBER = 9223372036854775807
FORK_UPSTREAM_SLOT = "{upstream_url}"
FORK_UPSTREAM_HEADER = "Upstream:"
FORK_UPSTREAM_PREFIX = FORK_UPSTREAM_HEADER + " "
FORK_DATES_PREFIX = "Incident dates: "
_FORK_KEYS = {
    "fork_label_group",
    "fork_labels",
    "fork_title",
    "fork_body_template",
    "fork_operation_id",
}


@dataclass(frozen=True, slots=True)
class EntryAnchor:
    anchor: str
    expected_status_raw: str


@dataclass(frozen=True, slots=True)
class ApprovedFork:
    label_group: str
    labels: tuple[str, ...]
    title: str
    body_template: str
    operation_id: str


@dataclass(frozen=True, slots=True)
class ApprovedCluster:
    cluster_id: str
    upstream_action: str
    upstream_number: int | None
    fork_action: str
    entry_anchors: tuple[EntryAnchor, ...]
    target_status_template: str
    draft_title: str | None = None
    draft_body: str | None = None
    draft_labels: tuple[str, ...] = ()
    upstream_operation_id: str | None = None
    evidence_body: str | None = None
    fork: ApprovedFork | None = None


@dataclass(frozen=True, slots=True)
class ApprovedPlan:
    schema_version: int
    approval_id: str
    approval_digest: str
    profile: str
    upstream_repo: str
    fork_repo: str | None
    log_path: Path
    status_label: str
    clusters: tuple[ApprovedCluster, ...]


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate object key")
        result[key] = value
    return result


def _constant(value: str) -> object:
    raise ValueError("non-finite number")


def _fail(*messages: str) -> InputError:
    return InputError(tuple(messages))


def _canonical_without_digest(value: dict[str, object]) -> bytes:
    unsigned = {key: item for key, item in value.items() if key != "approval_digest"}
    return json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def operation_marker(operation_id: str) -> str:
    """Return the exact line binding a posted body to its approved operation."""
    return f"<!-- incedental-op:{operation_id} -->"


def has_operation_marker(body: str, operation_id: str) -> bool:
    """Match a single unambiguous operation marker on its own Markdown line."""
    return body.count("<!-- incedental-op:") == 1 and operation_marker(operation_id) in (
        body.replace("\r\n", "\n").split("\n")
    )


def _read_create(raw: dict[str, object], index: int) -> tuple[str, str, tuple[str, ...]]:
    title, body = raw["draft_title"], raw["draft_body"]
    labels = raw.get("draft_labels", [])
    if not isinstance(title, str) or not title.strip() or not isinstance(body, str):
        raise _fail(f"clusters[{index}] has invalid draft fields")
    if not isinstance(labels, list) or any(
        not isinstance(label, str) or not label.strip() for label in labels
    ):
        raise _fail(f"clusters[{index}].draft_labels is invalid")
    return title, body, tuple(labels)


def _read_operation(operation: object, body: str, operations: set[str], index: int) -> str:
    if (
        not isinstance(operation, str)
        or _APPROVAL_ID.fullmatch(operation) is None
        or operation in operations
        or not has_operation_marker(body, operation)
    ):
        raise _fail(f"clusters[{index}] has an invalid or duplicated operation marker")
    operations.add(operation)
    return operation


def fork_header_lines(prose: Sequence[str], prefix: str) -> list[str]:
    """Extract canonical standalone fork headers from Markdown prose."""
    return [line for line in prose if line.startswith(prefix)]


def _read_fork(raw: dict[str, object], operations: set[str], index: int) -> ApprovedFork:
    group, labels, title, body = (
        raw[field]
        for field in ("fork_label_group", "fork_labels", "fork_title", "fork_body_template")
    )
    if (
        not isinstance(group, str)
        or not group.strip()
        or not isinstance(labels, list)
        or any(not isinstance(label, str) or not label.strip() for label in labels)
        or not isinstance(title, str)
        or not title.strip()
        or not isinstance(body, str)
    ):
        raise _fail(f"clusters[{index}] has invalid fork fields")
    prose = markdown_prose_lines(body)
    if (
        body.count(FORK_UPSTREAM_SLOT) != 1
        or fork_header_lines(prose, FORK_UPSTREAM_HEADER)
        != [FORK_UPSTREAM_PREFIX + FORK_UPSTREAM_SLOT]
        or len(fork_header_lines(prose, FORK_DATES_PREFIX)) != 1
    ):
        raise _fail(f"clusters[{index}].fork_body_template has invalid required lines")
    operation = _read_operation(raw["fork_operation_id"], body, operations, index)
    return ApprovedFork(group, tuple(labels), title, body, operation)


def load_approved_plan(path: Path, profile: Profile) -> ApprovedPlan:
    """Read and validate one digest-bound approval against the loaded profile."""
    try:
        raw = read_input(path, MAX_UPDATES_BYTES, require_regular=True)
        document = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
        )
    except InputReadError:
        raise InputReadError("approval could not be read as a regular file") from None
    except ValueError, RecursionError:
        raise _fail("approval is not valid UTF-8 JSON") from None
    if not isinstance(document, dict):
        raise _fail("approval root must be an object")
    expected_keys = {
        "schema_version",
        "approval_id",
        "approval_digest",
        "profile",
        "upstream_repo",
        "fork_repo",
        "log_path",
        "status_label",
        "clusters",
    }
    if "status_label" not in document:
        raise _fail("approval status label is required")
    if set(document) != expected_keys:
        raise _fail("approval contains missing or unknown fields")
    version = document["schema_version"]
    if type(version) is not int or version != 1:
        raise _fail("schema_version must be 1")
    approval_id = document.get("approval_id")
    digest = document.get("approval_digest")
    if not isinstance(approval_id, str) or _APPROVAL_ID.fullmatch(approval_id) is None:
        raise _fail("approval_id is invalid")
    if not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None:
        raise _fail("approval_digest is invalid")
    try:
        actual = hashlib.sha256(_canonical_without_digest(document)).hexdigest()
    except TypeError, ValueError, RecursionError:
        raise _fail("approval contains invalid values") from None
    if digest != actual:
        raise _fail("approval_digest does not match approval contents")
    if document.get("profile") != profile.name:
        raise _fail("approval profile does not match loaded profile")
    if document.get("upstream_repo") != profile.upstream_repo:
        raise _fail("approval upstream repository does not match profile")
    if document.get("fork_repo") != profile.fork_repo:
        raise _fail("approval fork repository does not match profile")
    status_label = document["status_label"]
    if not isinstance(status_label, str) or status_label != profile.fields[FieldRole.STATUS]:
        raise _fail("approval status label does not match profile")
    raw_path = document.get("log_path")
    if not isinstance(raw_path, str):
        raise _fail("log_path must be a string")
    try:
        log_path = profile.log_path.resolve(strict=True)
        if raw_path != str(log_path) or not log_path.is_file():
            raise _fail("approval log path does not match profile")
    except OSError, ValueError:
        raise _fail("approval log path does not match profile") from None
    raw_clusters = document.get("clusters")
    if not isinstance(raw_clusters, list):
        raise _fail("clusters must be an array")
    clusters: list[ApprovedCluster] = []
    ids: set[str] = set()
    anchors: set[str] = set()
    operations: set[str] = set()
    for index, raw_cluster in enumerate(raw_clusters):
        if not isinstance(raw_cluster, dict):
            raise _fail(f"clusters[{index}] must be an object")
        keys = {
            "cluster_id",
            "upstream_action",
            "upstream_number",
            "fork_action",
            "entry_anchors",
            "target_status_template",
        }
        action = raw_cluster.get("upstream_action")
        fork_action = raw_cluster.get("fork_action")
        if action == "CREATE_NEW":
            keys.update(("draft_title", "draft_body", "upstream_operation_id"))
            if "draft_labels" in raw_cluster:
                keys.add("draft_labels")
        elif action == "ADD_EVIDENCE":
            keys.update(("evidence_body", "upstream_operation_id"))
        if fork_action == "ENSURE_MIRROR":
            keys.update(_FORK_KEYS)
        if set(raw_cluster) != keys:
            raise _fail(f"clusters[{index}] has invalid fields")
        cluster_id = raw_cluster["cluster_id"]
        if not isinstance(cluster_id, str) or not cluster_id or cluster_id in ids:
            raise _fail("cluster_id is missing or duplicated")
        ids.add(cluster_id)
        number = raw_cluster["upstream_number"]
        title = body = operation = evidence = None
        labels: tuple[str, ...] = ()
        if action == "CREATE_NEW":
            if number is not None:
                raise _fail("upstream_number must be null for CREATE_NEW")
            title, body, labels = _read_create(raw_cluster, index)
            operation = _read_operation(
                raw_cluster["upstream_operation_id"], body, operations, index
            )
        elif type(number) is not int or not 1 <= number <= MAX_ISSUE_NUMBER:
            raise _fail("upstream_number must be a positive signed 64-bit integer")
        if action == "ADD_EVIDENCE":
            evidence = raw_cluster["evidence_body"]
            if not isinstance(evidence, str):
                raise _fail(f"clusters[{index}].evidence_body is invalid")
            operation = _read_operation(
                raw_cluster["upstream_operation_id"], evidence, operations, index
            )
            if not evidence.partition(operation_marker(operation))[0].strip():
                raise _fail(f"clusters[{index}].evidence_body is empty before its marker")
        if action not in ("LINK_ONLY", "CREATE_NEW", "ADD_EVIDENCE") or fork_action not in (
            "SKIP",
            "ENSURE_MIRROR",
        ):
            raise _fail("unsupported upstream or fork action")
        fork = None
        if fork_action == "ENSURE_MIRROR":
            if profile.fork_repo is None:
                raise _fail("ENSURE_MIRROR requires a fork repository")
            fork = _read_fork(raw_cluster, operations, index)
        if raw_cluster["target_status_template"] != "upstreamed ({upstream_url})":
            raise _fail("target_status_template is invalid")
        raw_anchors = raw_cluster["entry_anchors"]
        if not isinstance(raw_anchors, list) or not raw_anchors:
            raise _fail("selected clusters require at least one anchor")
        selected: list[EntryAnchor] = []
        for raw_anchor in raw_anchors:
            if not isinstance(raw_anchor, dict) or set(raw_anchor) != {
                "anchor",
                "expected_status_raw",
            }:
                raise _fail("entry anchor is invalid")
            anchor, expected = raw_anchor["anchor"], raw_anchor["expected_status_raw"]
            if (
                not isinstance(anchor, str)
                or not anchor
                or not isinstance(expected, str)
                or anchor in anchors
            ):
                raise _fail("entry anchor is missing or overlaps another cluster")
            anchors.add(anchor)
            selected.append(EntryAnchor(anchor, expected))
        clusters.append(
            ApprovedCluster(
                cluster_id,
                action,
                number,
                fork_action,
                tuple(selected),
                "upstreamed ({upstream_url})",
                title,
                body,
                labels,
                operation,
                evidence,
                fork,
            )
        )
    return ApprovedPlan(
        1,
        approval_id,
        digest,
        profile.name,
        profile.upstream_repo,
        profile.fork_repo,
        log_path,
        status_label,
        tuple(clusters),
    )
