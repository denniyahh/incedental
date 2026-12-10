"""Recurrence grouping through parsed Markdown entries."""

from typing import cast

import pytest

from incedental.cluster import cluster_output
from incedental.config import Profile
from incedental.parser import parse_log

RECURRENCE = "cursor rollback drops checkpoint"
THIRD_CHECKOUT = "/sample/.worktrees/release-review/src/runner.py"
SPACED_THIRD_CHECKOUT = "temporary scratch directory/.worktrees/release-review/src/runner.py"
DELIMITED_CHECKOUT_MENTIONS = (
    pytest.param(f'"{SPACED_THIRD_CHECKOUT}"', id="quote-standalone"),
    pytest.param(f'artifact:"{SPACED_THIRD_CHECKOUT}"', id="quote-after-label"),
    pytest.param(f"`{SPACED_THIRD_CHECKOUT}`", id="code-standalone"),
    pytest.param(f"artifact:`{SPACED_THIRD_CHECKOUT}`", id="code-after-label"),
)


def _incident(
    day: int,
    summary: str | None = RECURRENCE,
    *,
    heading: str = "",
    component: str | None = "Writer",
    artifact: str | None = "src/runner.py",
    evidence: str | None = None,
    version: str | None = None,
) -> str:
    fields = {
        "Status": "open",
        "Produced by": component,
        "Artifact": artifact,
        "What was wrong": summary,
        "Evidence": evidence,
        "Version": version,
    }
    return (
        f"## 2026-01-{day:02d} {heading}".rstrip()
        + "\n"
        + "".join(
            f"- **{label}:** {value}\n" for label, value in fields.items() if value is not None
        )
    )


def _clusters(profile: Profile, *incidents: str) -> tuple[list[str], list[dict[str, object]]]:
    entries = parse_log("\n".join(incidents).encode(), profile).entries
    result = cluster_output(entries)
    return [entry.anchor for entry in entries], cast(list[dict[str, object]], result["clusters"])


def _members(groups: list[dict[str, object]]) -> list[object]:
    return [group["entry_anchors"] for group in groups]


@pytest.mark.parametrize(
    ("version", "newest_version", "expected_hint"),
    [
        pytest.param("1.9.0", "1.9.0", "check-fixed-on-base-first", id="below"),
        pytest.param("01.9.0", "01.9.0", "check-fixed-on-base-first", id="leading-zero"),
        pytest.param("1.22.0", "1.22.0", None, id="equal"),
        pytest.param("1.22.1", "1.22.1", None, id="greater"),
        pytest.param("unknown", None, None, id="unknown"),
    ],
)
def test_cluster_version_compares_newest(
    loaded_profile: Profile, version: str, newest_version: str | None, expected_hint: str | None
) -> None:
    log = _incident(2, version=version) + _incident(1, version="1.0.0")
    entries = parse_log(log.encode(), loaded_profile).entries
    (group,) = cast(
        list[dict[str, object]],
        cluster_output(entries, min_version_for_active=loaded_profile.min_version_for_active)[
            "clusters"
        ],
    )
    assert group["entry_anchors"] == sorted(entry.anchor for entry in entries)
    assert group["newest_version"] == newest_version
    assert group["below_min_version"] is (expected_hint is not None)
    assert group["priority_hint"] == expected_hint


@pytest.mark.parametrize("later_heading", ["later report", "newer report"])
def test_cluster_version_breaks_date_tie_by_source_position(
    loaded_profile: Profile, later_heading: str
) -> None:
    log = _incident(1, heading="earlier report", version="1.22.0") + _incident(
        1, heading=later_heading, version="1.9.0"
    )
    entries = parse_log(log.encode(), loaded_profile).entries
    (group,) = cast(
        list[dict[str, object]],
        cluster_output(entries, min_version_for_active=loaded_profile.min_version_for_active)[
            "clusters"
        ],
    )
    assert group["entry_anchors"] == sorted(entry.anchor for entry in entries)
    assert group["newest_version"] == "1.9.0"
    assert group["below_min_version"] is True
    assert group["priority_hint"] == "check-fixed-on-base-first"


def test_cluster_version_without_threshold(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(loaded_profile, _incident(1, version="1.9.0"))
    assert _members(groups) == [anchors]
    (group,) = groups
    assert group["newest_version"] == "1.9.0"
    assert group["below_min_version"] is False
    assert group["priority_hint"] is None


def test_clustering_joins_worktree_recurrence(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, artifact="/sample/.worktrees/first/.planning/STATE.md"),
        _incident(2, f"{RECURRENCE} after restart", artifact=r".planning\STATE.md"),
    )
    assert _members(groups) == [anchors], "worktree recurrence must yield one two-member cluster"


def test_clustering_keeps_hot_file_pair_separate(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, artifact=".planning/STATE.md"),
        _incident(2, "cursor serializer drops compliance metadata", artifact=".planning/STATE.md"),
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


def test_clustering_retains_connected_bridge_and_unrelated_singleton(
    loaded_profile: Profile,
) -> None:
    first = _incident(1)
    bridge = _incident(2, f"{RECURRENCE} after restart")
    third = _incident(3, "rollback checkpoint after restart")
    unrelated = _incident(4, "cursor serializer drops compliance metadata")
    anchors, groups = _clusters(loaded_profile, first, bridge, third, unrelated)
    assert _members(groups) == [anchors[:3], [anchors[3]]]


def test_clustering_bridge_endpoints_separate_without_bridge(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(
        loaded_profile, _incident(1), _incident(3, "rollback checkpoint after restart")
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


@pytest.mark.parametrize(
    ("left", "right", "joins"),
    [
        ("cursor rollback", "cursor rollback after restart", True),
        ("cursor rollback", "cursor rollback after abrupt restart", False),
        ("cursor", "cursor", False),
    ],
    ids=["exactly-half", "below-half", "one-shared-token"],
)
def test_clustering_requires_both_score_thresholds(
    loaded_profile: Profile, left: str, right: str, joins: bool
) -> None:
    anchors, groups = _clusters(loaded_profile, _incident(1, left), _incident(2, right))
    assert _members(groups) == ([anchors] if joins else [[anchors[0]], [anchors[1]]])


@pytest.mark.parametrize("checkout", ["neutral", "cursor-rollback"])
def test_clustering_keeps_symptom_words_shared_with_checkout_name(
    loaded_profile: Profile, checkout: str
) -> None:
    summary = "cursor rollback failed"
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, summary, artifact=f"/sample/.worktrees/{checkout}/src/runner.py"),
        _incident(2, summary),
    )
    assert _members(groups) == [anchors]


@pytest.mark.parametrize(("summary", "joins"), [("phase deadlock", True), ("20 1", False)])
def test_clustering_uses_the_literal_phase_artifact_tokens(
    loaded_profile: Profile, summary: str, joins: bool
) -> None:
    artifact = ".planning/phases/20.1-writer/20.1-02-PLAN.md"
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, summary, artifact=artifact),
        _incident(2, summary, artifact=artifact),
    )
    assert _members(groups) == ([anchors] if joins else [[anchors[0]], [anchors[1]]])


@pytest.mark.parametrize(
    ("left", "right", "key"),
    [
        ("./src/runner.py", r"SRC\Runner.py", "src/runner.py"),
        ("src/runner.py in /sample/.worktrees/first", "src/runner.py", "src/runner.py"),
        (f"`{THIRD_CHECKOUT}`", "src/runner.py", "src/runner.py"),
        (f"`{THIRD_CHECKOUT}`", "`src/runner.py`", "src/runner.py"),
        (f"`` {THIRD_CHECKOUT} ``", "`src/runner.py`", "src/runner.py"),
        (f'"{THIRD_CHECKOUT}"', "'src/runner.py'", "src/runner.py"),
        (f"'{THIRD_CHECKOUT}'", "src/runner.py", "src/runner.py"),
        (
            "src/check in tests/runner.py in /sample/.worktrees/review",
            "src/check in tests/runner.py",
            "src/check in tests/runner.py",
        ),
        (
            "src/runner.py in /sample in use/.worktrees/review in progress",
            "src/runner.py",
            "src/runner.py",
        ),
        (
            ".planning/phases/03-writer/03-02-PLAN.md",
            ".planning/phases/20.1-writer/20.1-02-PLAN.md",
            ".planning/phases/{phase}-writer/{phase}-02-plan.md",
        ),
    ],
)
def test_clustering_normalizes_equivalent_artifact_keys(
    loaded_profile: Profile, left: str, right: str, key: str
) -> None:
    anchors, groups = _clusters(
        loaded_profile, _incident(1, artifact=left), _incident(2, artifact=right)
    )
    assert _members(groups) == [anchors]
    assert groups[0]["artifact_key"] == key


def test_clustering_normalizes_unicode_component_and_lexical_text(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, "CAFE\u0301 RÜCKLAUF", component="Éditeur   Straße"),
        _incident(2, "café rücklauf", component="e\u0301diteur STRASSE"),
    )
    assert _members(groups) == [anchors]
    assert groups[0]["component_key"] == "éditeur strasse"


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("src/runner.py", "lib/runner.py"),
        ("src/runner.py", "runner.py"),
        ("src/runner.py", "/sample/shadow.worktrees/checkout/src/runner.py"),
        ("src/runner.py", "/sample/.worktrees//src/runner.py"),
        (f"`{THIRD_CHECKOUT}`", "`lib/runner.py`"),
        (f"`{THIRD_CHECKOUT}", "src/runner.py"),
        (f"`{THIRD_CHECKOUT}` `backup`", "`src/runner.py`"),
        (f'"{THIRD_CHECKOUT}"', "'lib/runner.py'"),
        (f'"{THIRD_CHECKOUT}', "src/runner.py"),
        (f'"{THIRD_CHECKOUT}" "backup"', '"src/runner.py"'),
        ("src/check", "src/check in tests/runner.py in /sample/.worktrees/review"),
        ("src/runner.py", "src/runner.py in /sample/.worktrees/review/elsewhere"),
        (".planning/phases/03-writer/03-02-PLAN.md", ".planning/phases/03-reader/03-02-PLAN.md"),
        (".planning/phases/03-writer/03-02-PLAN.md", ".planning/phases/03-writer/03-03-PLAN.md"),
        (".planning/phases/03-writer/03-02-PLAN.md", ".planning/phases/03-writer/04-02-PLAN.md"),
    ],
    ids=[
        "directory",
        "basename",
        "worktree-segment",
        "missing-checkout",
        "code-span-directory",
        "unclosed-code-span",
        "multiple-code-spans",
        "quoted-directory",
        "unclosed-ordinary-quote",
        "multiple-ordinary-quotes",
        "truncated-path",
        "checkout-descendant",
        "slug",
        "slot",
        "phase",
    ],
)
def test_clustering_keeps_distinct_artifacts_separate(
    loaded_profile: Profile, left: str, right: str
) -> None:
    anchors, groups = _clusters(
        loaded_profile, _incident(1, artifact=left), _incident(2, artifact=right)
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


def test_clustering_keeps_distinct_components_separate(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(loaded_profile, _incident(1), _incident(2, component="Reader"))
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


@pytest.mark.parametrize("value", [None, "   "], ids=["missing", "blank"])
@pytest.mark.parametrize("role", ["component", "artifact"])
def test_clustering_preserves_incomplete_keys(
    loaded_profile: Profile, role: str, value: str | None
) -> None:
    component = value if role == "component" else "Writer"
    artifact = value if role == "artifact" else "src/runner.py"
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, component=component, artifact=artifact),
        _incident(2, component=component, artifact=artifact),
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]
    assert all(group[f"{role}_key"] is None for group in groups)


@pytest.mark.parametrize("heading", ["", "Writer src/runner.py"], ids=["date-only", "bucket-only"])
def test_clustering_preserves_entries_without_usable_text(
    loaded_profile: Profile, heading: str
) -> None:
    anchors, groups = _clusters(
        loaded_profile, _incident(1, None, heading=heading), _incident(2, None, heading=heading)
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


def test_clustering_uses_heading_without_summary(loaded_profile: Profile) -> None:
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, None, heading=RECURRENCE),
        _incident(2, None, heading=f"{RECURRENCE} after restart"),
    )
    assert _members(groups) == [anchors]


@pytest.mark.parametrize("field", ["heading", "summary"])
@pytest.mark.parametrize(
    "mention",
    [
        THIRD_CHECKOUT,
        f"{THIRD_CHECKOUT}:42",
        f"{THIRD_CHECKOUT}#L42",
        f"C:{THIRD_CHECKOUT}:42",
        "src/runner.py:42",
        "src/runner.py#L42",
        f"(`{THIRD_CHECKOUT}`),",
        *DELIMITED_CHECKOUT_MENTIONS,
        '"work at home/.worktrees/release-review/src/runner.py"',
        '"/sample directory/.worktrees/release review/src/runner.py".',
        "(`src/runner.py`) in /sample/.worktrees/release-review.",
        "'src/runner.py' in /sample/.worktrees/release-review.",
        "src/runner.py in /sample/.worktrees/release-review.",
    ],
)
def test_clustering_shared_third_checkout_alias_is_not_similarity(
    loaded_profile: Profile, field: str, mention: str
) -> None:
    summary = mention if field == "summary" else None
    heading = mention if field == "heading" else ""
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, summary, heading=heading, artifact="/sample/.worktrees/first/src/runner.py"),
        _incident(2, summary, heading=heading, artifact="/sample/.worktrees/second/src/runner.py"),
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]], (
        "checkout aliases alone must stay separate"
    )


@pytest.mark.parametrize(
    "summary",
    [
        pytest.param(f"{RECURRENCE} `{THIRD_CHECKOUT}`", id="quoted-path"),
        pytest.param(f'"{RECURRENCE} at {THIRD_CHECKOUT}"', id="quoted-prose"),
        pytest.param(f'"{RECURRENCE} at C:{THIRD_CHECKOUT}"', id="quoted-drive-path"),
        pytest.param(f"`{RECURRENCE} at C:{THIRD_CHECKOUT}`", id="code-span-with-drive-path"),
        pytest.param(f'"{RECURRENCE} at {THIRD_CHECKOUT.lstrip("/")}"', id="quoted-relative-path"),
        pytest.param(f'"{RECURRENCE} at {SPACED_THIRD_CHECKOUT}"', id="quoted-spaced-path"),
        pytest.param(f"'can't retry {THIRD_CHECKOUT}'", id="contraction-in-quoted-prose"),
        pytest.param(f"disk overflow {THIRD_CHECKOUT}:42", id="file-and-line-with-symptoms"),
    ],
)
def test_clustering_keeps_words_beside_same_artifact_alias(
    loaded_profile: Profile, summary: str
) -> None:
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, summary, artifact="/sample/.worktrees/first/src/runner.py"),
        _incident(2, summary, artifact="/sample/.worktrees/second/src/runner.py"),
    )
    assert _members(groups) == [anchors]


@pytest.mark.parametrize("field", ["heading", "summary"])
@pytest.mark.parametrize("mention", DELIMITED_CHECKOUT_MENTIONS)
def test_clustering_keeps_recurrence_beside_a_delimited_path(
    loaded_profile: Profile, field: str, mention: str
) -> None:
    text = f"{RECURRENCE} {mention}"
    summary = text if field == "summary" else None
    heading = text if field == "heading" else ""
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, summary, heading=heading, artifact="/sample/.worktrees/first/src/runner.py"),
        _incident(2, summary, heading=heading, artifact="/sample/.worktrees/second/src/runner.py"),
    )
    assert _members(groups) == [anchors], "genuine recurrence beside an alias must group"


@pytest.mark.parametrize("quote", ['"{} {}"', '"{}" {}'], ids=["quoted-prose", "quoted-path"])
def test_clustering_ignores_alias_beside_distinct_quoted_words(
    loaded_profile: Profile, quote: str
) -> None:
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, quote.format(THIRD_CHECKOUT, "blocked")),
        _incident(2, quote.format(THIRD_CHECKOUT, "delayed")),
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


@pytest.mark.parametrize("directory", ["directory", "temporary scratch directory"])
def test_clustering_ignores_checkout_directory_after_distinct_prose(
    loaded_profile: Profile, directory: str
) -> None:
    path = f"{directory}/.worktrees/release-review/src/runner.py"
    anchors, groups = _clusters(
        loaded_profile,
        _incident(1, f'"alpha at {path}"'),
        _incident(2, f'"beta at {path}"'),
    )
    assert _members(groups) == [[anchors[0]], [anchors[1]]]


@pytest.mark.parametrize(
    "mention",
    [
        f"`{THIRD_CHECKOUT}.backup`",
        f"{THIRD_CHECKOUT}_",
        f"{THIRD_CHECKOUT}.backup:42",
        f"{THIRD_CHECKOUT}_#L42",
    ],
)
def test_clustering_keeps_words_in_distinct_path_mention(
    loaded_profile: Profile, mention: str
) -> None:
    anchors, groups = _clusters(loaded_profile, _incident(1, mention), _incident(2, mention))
    assert _members(groups) == [anchors], "distinct paths must keep their lexical evidence"


def test_clustering_membership_id_and_review_order(loaded_profile: Profile) -> None:
    oldest = _incident(1, evidence="step alpha")
    newest = _incident(2, "  ", heading=RECURRENCE, evidence="step alpha")
    anchors, groups = _clusters(loaded_profile, newest, oldest)
    golden = "C-1ba4c436e2a4d6eb5a0f749c6812e42b90eb1c32b3153010ac462b86324b3be0"
    assert _members(groups) == [sorted(anchors)]
    assert groups[0]["cluster_id"] == golden
    assert groups[0]["date_range"] == ["2026-01-01", "2026-01-02"]
    assert groups[0]["representative_summary"] == RECURRENCE
    assert groups[0]["evidence_snippets"] == ["step alpha"]

    unrelated = _incident(3, "noise failure", artifact="lib/other.py", evidence="  ")
    extended_anchors, extended = _clusters(loaded_profile, newest, oldest, unrelated)
    assert _members(extended) == [sorted(anchors), [extended_anchors[2]]]
    assert extended[0]["cluster_id"] == golden
    assert extended[1]["evidence_snippets"] == []

    later_same_day = _incident(2, f"{RECURRENCE} later", heading="Follow-up", evidence="step beta")
    changed_anchors, changed = _clusters(loaded_profile, newest, oldest, later_same_day)
    assert _members(changed) == [sorted(changed_anchors)]
    assert changed[0]["cluster_id"] != golden
    assert changed[0]["representative_summary"] == f"{RECURRENCE} later"
    assert changed[0]["evidence_snippets"] == ["step alpha", "step beta"]
