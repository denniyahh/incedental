"""Strict, immutable local execution approvals."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from incedental.config import Profile
from incedental.parser import MAX_UPDATES_BYTES, InputError, InputReadError, read_input

_APPROVAL_ID = re.compile(r"[0-9a-f]{32}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True, slots=True)
class EntryAnchor:
    anchor: str
    expected_status_raw: str


@dataclass(frozen=True, slots=True)
class ApprovedCluster:
    cluster_id: str
    upstream_action: str
    upstream_number: int
    fork_action: str
    entry_anchors: tuple[EntryAnchor, ...]
    target_status_template: str


@dataclass(frozen=True, slots=True)
class ApprovedPlan:
    schema_version: int
    approval_id: str
    approval_digest: str
    profile: str
    upstream_repo: str
    fork_repo: str | None
    log_path: Path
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
        "clusters",
    }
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
        if set(raw_cluster) != keys:
            raise _fail(f"clusters[{index}] has invalid fields")
        cluster_id = raw_cluster["cluster_id"]
        if not isinstance(cluster_id, str) or not cluster_id or cluster_id in ids:
            raise _fail("cluster_id is missing or duplicated")
        ids.add(cluster_id)
        number = raw_cluster["upstream_number"]
        if type(number) is not int or number <= 0:
            raise _fail("upstream_number must be a positive integer")
        if raw_cluster["upstream_action"] != "LINK_ONLY" or raw_cluster["fork_action"] != "SKIP":
            raise _fail("only LINK_ONLY/SKIP clusters are supported")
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
                "LINK_ONLY",
                number,
                "SKIP",
                tuple(selected),
                "upstreamed ({upstream_url})",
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
        tuple(clusters),
    )
