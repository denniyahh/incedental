"""Offline approved fork mirror decisions, transport and recovery."""

import base64
import csv
import hashlib
import json
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any, cast

import pytest
from test_execute import UPSTREAM, _Approval, _cluster, _entry, _journal_file, _status
from test_execute_remote import _calls, _create, _issue, _posts, _run, _seed_issues, _settings
from test_execute_remote import remote_approval as remote_approval
from test_fork_mirrors import FORK, _fork_pages, _mirror, _url
from test_fork_mirrors import fork_gh as fork_gh

LABELS = ["dogfooding", "needs, repro", 'has "quotes"']
FORK_TITLE = "Résumé mirror"
FORK_OP = "f" * 32


def _body(op: str = FORK_OP) -> str:
    return (
        "Upstream: {upstream_url}\r\nIncident dates: 2026-01-01\r\n\r\n"
        f"Reviewed mirror text\r\n<!-- incedental-op:{op} -->\r\n"
    )


def _ensure(
    cluster: dict[str, object], *, operation: str = FORK_OP, **fields: object
) -> dict[str, object]:
    return {
        **cluster,
        "fork_action": "ENSURE_MIRROR",
        "fork_label_group": "bug",
        "fork_labels": LABELS,
        "fork_title": FORK_TITLE,
        "fork_body_template": _body(operation),
        "fork_operation_id": operation,
        **fields,
    }


def _profile(approval: _Approval, **changes: object) -> None:
    profile = json.loads(approval.profile.read_bytes())
    profile.update(changes)
    approval.profile.write_text(json.dumps(profile))


@pytest.fixture
def fork_approval(remote_approval: _Approval, fork_gh: Path) -> _Approval:
    _profile(remote_approval, fork_labels={"default": LABELS[:1], "bug": LABELS})
    _fork_pages(fork_gh, [], labels=LABELS)
    remote_approval.save(clusters=[_ensure(_create(1))])
    return remote_approval


def _rows(result: subprocess.CompletedProcess[str], *, code: int = 0) -> list[dict[str, Any]]:
    assert result.returncode == code, result.stderr
    return cast(list[dict[str, Any]], json.loads(result.stdout)["results"])


def _fork_posts(root: Path) -> list[list[Any]]:
    return [call for call in _posts(root) if call[0][2] == f"--repo=github.com/{FORK}"]


def test_fork_cli_previews_and_creates_once(fork_approval: _Approval, fork_gh: Path) -> None:
    original, files = fork_approval.log.read_bytes(), fork_approval.files()
    preview = _run(fork_approval)
    assert _posts(fork_gh) == []
    assert fork_approval.log.read_bytes() == original
    assert fork_approval.files() == files
    row = _rows(preview)[0]
    assert row["planned_status"] == "upstreamed ({upstream_url})"
    assert row["fork_disposition"] == "pending_upstream_identity"
    assert row.get("fork_url") is None

    result = _rows(_run(fork_approval, write=True))[0]
    assert result["outcome"] == "completed"
    assert result["fork_disposition"] == "create"
    assert result["fork_url"] == _url(FORK, 401)
    assert [call[0][2] for call in _posts(fork_gh)] == [
        f"--repo=github.com/{UPSTREAM}",
        f"--repo=github.com/{FORK}",
    ]
    ((args, encoded),) = _fork_posts(fork_gh)
    assert args[3:6] == [f"--title={FORK_TITLE}", "--body-file", "-"]
    assert next(csv.reader([args[6].removeprefix("--label=")])) == LABELS
    assert (
        base64.b64decode(encoded) == _body().replace("{upstream_url}", _url(UPSTREAM, 101)).encode()
    )
    assert fork_approval.log.read_bytes() == original.replace(_entry(1), _entry(1, _status(101)))
    assert _rows(_run(fork_approval, write=True))[0]["fork_url"] == _url(FORK, 401)
    assert len(_posts(fork_gh)) == 2


def test_fork_known_previews_and_reuses_same_batch(fork_approval: _Approval, fork_gh: Path) -> None:
    _seed_issues(fork_gh, _issue(12), _issue(24))
    _fork_pages(fork_gh, [], labels=LABELS, hide_created=True)
    repeated = {**_cluster(12, 2), "cluster_id": "second-link"}
    fork_approval.save(
        clusters=[_ensure(_cluster(12, 1)), _ensure(repeated, operation="e" * 32), _cluster(24, 3)]
    )
    before, files = fork_approval.log.read_bytes(), fork_approval.files()
    rows = _rows(_run(fork_approval))
    assert [row["fork_disposition"] for row in rows] == ["create", "reuse", "skip"]
    assert rows[1]["fork_source_cluster_id"] == "cluster-12"
    assert all(row.get("fork_url") is None for row in rows)
    assert _posts(fork_gh) == []
    assert fork_approval.files() == files
    assert fork_approval.log.read_bytes() == before
    applied = _rows(_run(fork_approval, write=True))
    assert [row["fork_disposition"] for row in applied] == ["create", "reuse", "skip"]
    assert [row.get("fork_url") for row in applied] == [_url(FORK, 401), _url(FORK, 401), None]
    assert len(_posts(fork_gh)) == 1


def test_fork_reuse_requires_unique_identity_and_revalidates_retry(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    proof = _mirror(80, body=f"Upstream: {_url(UPSTREAM, 12)}")
    _seed_issues(fork_gh, _issue(12, state="closed"))
    fork_approval.save(clusters=[_ensure(_cluster(12, 1))])
    _fork_pages(fork_gh, [], [proof], [proof])
    row = _rows(_run(fork_approval))[0]
    assert (row["fork_disposition"], row["fork_url"]) == ("reuse", _url(FORK, 80))
    _rows(_run(fork_approval, write=True))
    _fork_pages(fork_gh, [], [{**proof, "body": f"Upstream: {_url(UPSTREAM, 13)}"}])
    assert _run(fork_approval, write=True).returncode == 2
    _fork_pages(fork_gh, [proof])
    assert _rows(_run(fork_approval, write=True))[0]["fork_url"] == _url(FORK, 80)
    assert _posts(fork_gh) == []


def test_fork_skip_with_omitted_fork(fork_approval: _Approval, fork_gh: Path) -> None:
    _profile(fork_approval, fork_repo=None)
    _seed_issues(fork_gh, _issue(12))
    fork_approval.save(fork_repo=None, clusters=[_cluster(12, 1)])
    assert _rows(_run(fork_approval))[0]["fork_disposition"] == "skip"
    assert all(FORK not in argument for args, _ in _calls(fork_gh) for argument in args)


@pytest.mark.parametrize(
    "fault",
    [
        "ambiguous",
        "listing",
        "labels",
        "changed_group",
        "surrogate",
        "title_nul",
        "label_nul",
        "dirty",
        "dates",
    ],
)
def test_fork_preflight_blocks_earlier_post_on_later_fault(
    fork_approval: _Approval, fork_gh: Path, fault: str
) -> None:
    inputs = _ensure(_cluster(12, 2))
    _seed_issues(fork_gh, _issue(12))
    if fault == "ambiguous":
        body = f"Upstream: {_url(UPSTREAM, 12)}"
        _fork_pages(fork_gh, [_mirror(9, body=body)], [_mirror(7, body=body)], labels=LABELS)
    elif fault == "listing":
        _fork_pages(fork_gh, [], fail=True, labels=LABELS)
    elif fault == "labels":
        _fork_pages(fork_gh, [], labels=LABELS[:-1])
    elif fault == "changed_group":
        _profile(fork_approval, fork_labels={"default": LABELS[:1], "bug": LABELS[:-1]})
    elif fault == "surrogate":
        inputs["fork_body_template"] = _body() + "\ud800"
    elif fault == "title_nul":
        inputs["fork_title"] = FORK_TITLE + "\0"
    elif fault == "label_nul":
        labels = [*LABELS, "escaped\0label"]
        _profile(fork_approval, fork_labels={"default": LABELS[:1], "bug": labels})
        inputs["fork_labels"] = labels
    elif fault == "dirty":
        inputs["fork_body_template"] = _body() + "/home/example-user"
    else:
        inputs["fork_body_template"] = _body().replace("2026-01-01", "2026-01-02")
    fork_approval.save(clusters=[_create(1), inputs])
    before, files = fork_approval.log.read_bytes(), fork_approval.files()
    failed = _run(fork_approval, write=True)
    rows = _rows(failed, code=2)
    assert [row["outcome"] for row in rows] == ["unattempted", "failed"]
    if fault == "ambiguous":
        assert rows[1]["fork_candidates"] == [_url(FORK, 7), _url(FORK, 9)]
    if fault in {"surrogate", "title_nul", "label_nul"}:
        assert _calls(fork_gh) == []
    assert _posts(fork_gh) == []
    assert fork_approval.files() == files
    assert fork_approval.log.read_bytes() == before
    assert "/home/example-user" not in failed.stdout + failed.stderr

    _profile(fork_approval, fork_labels={"default": LABELS[:1], "bug": LABELS})
    _fork_pages(fork_gh, [], labels=LABELS)
    fork_approval.save(clusters=[_create(1), _ensure(_cluster(12, 2))])
    assert all(row["outcome"] == "completed" for row in _rows(_run(fork_approval, write=True)))


@pytest.mark.parametrize(
    "extra",
    ["Related: supporting details", "Upstream:malformed", "~~~text\nUpstream:malformed\n~~~"],
)
def test_fork_approval_allows_one_authoritative_upstream_declaration(
    fork_approval: _Approval, fork_gh: Path, extra: str
) -> None:
    second = _ensure(_create(2), fork_body_template=_body() + extra + "\r\n")
    fork_approval.save(clusters=[_create(1), second])
    original, files = fork_approval.log.read_bytes(), fork_approval.files()
    preview = _run(fork_approval)
    result = _run(fork_approval, write=True)
    if extra.startswith("Upstream:"):
        assert (preview.returncode, result.returncode, len(_posts(fork_gh))) == (2, 2, 0)
        assert "fork_body_template has invalid required lines" in result.stderr
        assert fork_approval.log.read_bytes() == original
        assert fork_approval.files() == files
    else:
        assert all(row["outcome"] == "completed" for row in _rows(result))
        assert preview.returncode == 0
        assert len(_posts(fork_gh)) == 3


def test_fork_scans_only_assigned_upstream_url_again_before_post(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    _profile(
        fork_approval,
        pii_patterns=[
            r"(?m)^Upstream: https://github\.com/example-org/example-repo/issues/101\r?$"
        ],
    )
    before = fork_approval.log.read_bytes()
    assert _rows(_run(fork_approval))[0]["fork_disposition"] == "pending_upstream_identity"
    failure = _run(fork_approval, write=True)
    assert _rows(failure, code=2)[0]["outcome"] == "partially_applied"
    assert json.loads(failure.stdout)["error"]["stage"] == "pii"
    assert _fork_posts(fork_gh) == []
    assert fork_approval.log.read_bytes() == before
    _profile(fork_approval, pii_patterns=[])
    assert _rows(_run(fork_approval, write=True))[0]["outcome"] == "completed"
    assert len(_posts(fork_gh)) == 2


def test_fork_new_upstream_ambiguity_stops_after_verified_upstream(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    before = fork_approval.log.read_bytes()
    body = f"Upstream: {_url(UPSTREAM, 101)}"
    _fork_pages(fork_gh, [_mirror(13, body=body)], [_mirror(8, body=body)], labels=LABELS)
    assert _rows(_run(fork_approval))[0]["fork_disposition"] == "pending_upstream_identity"
    failed = _rows(_run(fork_approval, write=True), code=2)[0]
    assert failed["outcome"] == "partially_applied"
    assert failed["fork_candidates"] == [_url(FORK, 8), _url(FORK, 13)]
    assert len(_posts(fork_gh)) == 1
    assert _fork_posts(fork_gh) == []
    assert fork_approval.log.read_bytes() == before
    _fork_pages(fork_gh, [_mirror(13, body=body)], labels=LABELS)
    assert _rows(_run(fork_approval, write=True))[0]["fork_url"] == _url(FORK, 13)
    assert len(_posts(fork_gh)) == 1


@pytest.mark.parametrize("obstruction", ["zero", "ordinary", "wrong_target", "multiple", "failed"])
def test_fork_lost_create_reconciles_only_verified_marker(
    fork_approval: _Approval, fork_gh: Path, obstruction: str
) -> None:
    _fork_pages(fork_gh, [], [], labels=LABELS, lost=True)
    original = fork_approval.log.read_bytes()
    first = _rows(_run(fork_approval, write=True), code=2)[0]
    assert first["outcome"] == "partially_applied"
    assert first["safe_url"] == _url(UPSTREAM, 101)
    assert first["fork_operation_id"] == FORK_OP
    assert fork_approval.log.read_bytes() == original
    body = _body().replace("{upstream_url}", _url(UPSTREAM, 101))
    pages: list[list[dict[str, object]]] = [[]]
    settings: dict[str, object] = {"hide_created": True, "labels": LABELS}
    if obstruction == "ordinary":
        pages.append([_mirror(88, body=f"Upstream: {_url(UPSTREAM, 101)}")])
    elif obstruction == "wrong_target":
        pages.append([_mirror(88, body=body.replace("/101", "/102"))])
    elif obstruction == "multiple":
        pages.append([_mirror(88, body=body)])
        settings["hide_created"] = False
    elif obstruction == "failed":
        settings.update(hide_created=False, fail=True)
    _fork_pages(fork_gh, *pages, **settings)
    retry = _rows(_run(fork_approval, write=True), code=2)[0]
    assert retry["outcome"] == "partially_applied"
    assert len(_posts(fork_gh)) == 2
    assert fork_approval.log.read_bytes() == original
    _fork_pages(fork_gh, [], [], labels=LABELS)
    resumed = _rows(_run(fork_approval, write=True))[0]
    assert resumed["outcome"] == "completed"
    assert resumed["fork_url"] == _url(FORK, 401)
    assert len(_posts(fork_gh)) == 2


@pytest.mark.parametrize("declaration", ["canonical", "malformed"])
def test_fork_executor_blocks_indeterminate_inventory(
    fork_approval: _Approval, fork_gh: Path, declaration: str
) -> None:
    _seed_issues(fork_gh, _issue(42))
    reference = _url(UPSTREAM, 42) if declaration == "canonical" else "unresolved"
    _fork_pages(fork_gh, [_mirror(19, body=f"Upstream: {reference}")], labels=LABELS)
    fork_approval.save(clusters=[_ensure(_cluster(42, 1))])
    original, files = fork_approval.log.read_bytes(), fork_approval.files()
    result = _run(fork_approval, write=True)
    if declaration == "malformed":
        row = _rows(result, code=2)[0]
        assert row["reason"] == "invalid_mirror_reference"
        assert fork_approval.log.read_bytes() == original
        assert fork_approval.files() == files
    else:
        assert _rows(result)[0]["fork_url"] == _url(FORK, 19)
    assert _fork_posts(fork_gh) == []


def test_recovered_fork_url_survives_failed_checkpoint_preflight(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    _fork_pages(fork_gh, [], labels=LABELS, lost=True)
    original = fork_approval.log.read_bytes()
    assert _run(fork_approval, write=True).returncode == 2
    journal = _journal_file(fork_approval)
    pending = journal.read_bytes()
    assert json.loads(pending)["fork_effects"][FORK_OP]["url"] is None
    _fork_pages(fork_gh, [], labels=LABELS)
    fork_approval.log.write_bytes(original.replace(b"Status:** open", b"Status:** closed", 1))
    preview = _rows(_run(fork_approval), code=2)[0]
    assert preview["fork_url"] == _url(FORK, 401)
    assert journal.read_bytes() == pending
    row = _rows(_run(fork_approval, write=True), code=2)[0]
    assert row["reason"] == "cas_mismatch"
    state = json.loads(journal.read_bytes())
    assert state["checkpoints"] == ["pending"]
    assert state["fork_effects"][FORK_OP]["url"] == row["fork_url"] == _url(FORK, 401)
    fork_approval.log.write_bytes(original)
    _fork_pages(fork_gh, [], labels=LABELS, fail=True)
    assert _rows(_run(fork_approval, write=True))[0]["outcome"] == "completed"
    assert len(_fork_posts(fork_gh)) == 1


def test_fork_baseline_upstream_only_control(fork_approval: _Approval, fork_gh: Path) -> None:
    _settings(fork_gh)
    fork_approval.save(clusters=[_create(1)])
    assert _rows(_run(fork_approval, write=True))[0]["outcome"] == "completed"
    assert _fork_posts(fork_gh) == []
    assert len(_posts(fork_gh)) == 1


_FIXTURE = Path(__file__).parent / "fixtures" / "approved-plan.json"
_PRODUCER_ENTRIES = (
    ("2026-01-05 Cache refresh", "open (needs review)"),
    ("2026-01-02 Repeated cache refresh", "open"),
    ("2026-01-05 Cache refresh again", "open"),
    ("2026-01-06 Invalid config", "open"),
    ("2026-01-07 Stale key", "open"),
    ("2026-01-08 Absent cache state", "open"),
)


def _producer_seal(approval: _Approval) -> None:
    payload = approval.document.copy()
    payload.pop("approval_digest", None)
    json_bytes = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    approval.document["approval_digest"] = hashlib.sha256(json_bytes).hexdigest()
    approval.path.write_text(json.dumps(approval.document), encoding="utf-8")


def _producer_case(approval: _Approval, fork_gh: Path, *, omit: str = "") -> _Approval:
    assert _FIXTURE.is_file(), "The Phase 06 producer fixture must ship with the contract"
    document = json.loads(_FIXTURE.read_bytes())
    assert document["log_path"] == "@log_path@"
    private = approval.log.parent / "home" / "example-user"
    private.mkdir(parents=True)
    log = private / "incidents.md"
    _profile(approval, log_path=str(log), pii_patterns=[])
    log.write_text(
        "# Synthetic incident log\n\n"
        + "\n".join(
            f"## {heading}\n- **Status:** {status}\n" for heading, status in _PRODUCER_ENTRIES
        ),
        encoding="utf-8",
    )
    anchors = {}
    for index, (heading, _) in enumerate(_PRODUCER_ENTRIES, 1):
        normalized = " ".join(unicodedata.normalize("NFC", heading).split())
        key = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:8]
        anchors[f"@entry_{index}@"] = f"{heading.split()[0]}:{key}"
    document["log_path"] = str(log.resolve(strict=True))
    document["clusters"] = [row for row in document["clusters"] if row["cluster_id"] != omit]
    for row in document["clusters"]:
        for entry in row["entry_anchors"]:
            entry["anchor"] = anchors[entry["anchor"]]
    _seed_issues(fork_gh, _issue(12, state="closed"), _issue(24), _issue(35))
    _fork_pages(fork_gh, [], [_mirror(73, body=_url(UPSTREAM, 12))], labels=LABELS)
    producer = _Approval(log, approval.profile, private / "approved-plan.json", document)
    _producer_seal(producer)
    return producer


def _producer_cli(
    approval: _Approval, command: str, *args: str, console: bool = False
) -> subprocess.CompletedProcess[str]:
    entry = (
        [str(Path(sys.executable).with_name("incedental"))]
        if console
        else [sys.executable, "-m", "incedental"]
    )
    return subprocess.run(
        [*entry, "--config", str(approval.profile), command, *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def _producer_draft(approval: _Approval, *, extra: str = "") -> Path:
    output = approval.log.with_name("payload-only.json")
    outbound = {
        "upstream_repo",
        "fork_repo",
        "upstream_number",
        "draft_title",
        "draft_body",
        "draft_labels",
        "evidence_body",
        "fork_title",
        "fork_body_template",
        "fork_labels",
    }
    payloads = [
        {key: value for key, value in row.items() if key in outbound}
        for row in cast(list[dict[str, object]], approval.document["clusters"])
    ]
    payloads[0]["draft_body"] = cast(str, payloads[0]["draft_body"]) + extra
    output.write_text(
        json.dumps({"payloads": payloads, "upstream_repo": UPSTREAM, "fork_repo": FORK})
    )
    return output


def test_producer_mixed_contract_through_both_entry_points(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    draft = _producer_draft(producer)
    private = str(producer.log)
    before = {path.name: path.read_bytes() for path in producer.log.parent.iterdir()}
    assert private in producer.path.read_text()
    assert private not in draft.read_text()
    assert _producer_cli(producer, "pii-check", str(draft), console=True).returncode == 0
    assert _producer_cli(producer, "pii-check", str(producer.path)).returncode == 2

    command = ("--plan", str(producer.path))
    module = _producer_cli(producer, "execute", *command)
    console = _producer_cli(producer, "execute", *command, console=True)
    assert module.stdout == console.stdout
    rows = _rows(module)
    assert console.returncode == 0, console.stderr
    assert [row["action"] for row in rows] == [
        "CREATE_NEW",
        "LINK_ONLY",
        "ADD_EVIDENCE",
        "LINK_ONLY",
    ]
    assert [row.get("upstream_state") for row in rows] == [None, "closed", "open", "open"]
    assert [row["fork_disposition"] for row in rows] == [
        "pending_upstream_identity",
        "reuse",
        "skip",
        "create",
    ]
    assert rows[0]["planned_status"] == "upstreamed ({upstream_url})"
    assert rows[1]["fork_url"] == _url(FORK, 73)
    assert private not in module.stdout + module.stderr
    assert before == {path.name: path.read_bytes() for path in producer.log.parent.iterdir()}
    assert _posts(fork_gh) == []

    applied = _rows(_producer_cli(producer, "execute", *command, "--write", console=True))
    assert [row["outcome"] for row in applied] == ["completed"] * 4
    assert [row.get("fork_url") for row in applied] == [
        _url(FORK, 401),
        _url(FORK, 73),
        None,
        _url(FORK, 402),
    ]
    assert applied[2]["effect_url"] == f"{_url(UPSTREAM, 24)}#issuecomment-201"
    posts = _posts(fork_gh)
    assert [args[1] for args, _ in posts] == ["create", "create", "comment", "create"]
    assert all(private not in base64.b64decode(body).decode() for _, body in posts)
    assert b"Incident dates: 2026-01-02, 2026-01-05\n" in base64.b64decode(posts[1][1])
    assert producer.log.read_text().splitlines()[3::3] == [
        f"- **Status:** {_status(number)}" for number in (104, 104, 104, 12, 24, 35)
    ]


def test_producer_selective_apply_excludes_unapproved_cluster(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    producer = _producer_case(fork_approval, fork_gh, omit="evidence")
    rows = _rows(_producer_cli(producer, "execute", "--plan", str(producer.path), "--write"))
    assert [row["cluster_id"] for row in rows] == ["new-issue", "existing-mirror", "known-create"]
    assert "## 2026-01-07 Stale key\n- **Status:** open\n" in producer.log.read_text()
    assert [args[1] for args, _ in _posts(fork_gh)] == ["create", "create", "create"]


def test_producer_contract_rejects_drift_and_private_payload(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    clusters = cast(list[dict[str, object]], producer.document["clusters"])
    original = cast(str, clusters[0]["draft_body"])
    before, files = producer.log.read_bytes(), producer.files()
    clusters[0]["draft_body"] = original + "Changed without approval"
    producer.path.write_text(json.dumps(producer.document))
    drift = _producer_cli(producer, "execute", "--plan", str(producer.path), "--write")
    assert drift.returncode == 2
    assert "approval_digest does not match" in drift.stderr
    assert drift.stdout == ""
    assert _calls(fork_gh) == []
    assert producer.files() == files

    private = str(producer.log)
    clusters[0]["draft_body"] = original
    draft = _producer_draft(producer, extra=f"\n{private}")
    guard = _producer_cli(producer, "pii-check", str(draft))
    assert guard.returncode == 2
    assert json.loads(guard.stdout)["passed"] is False
    clusters[0]["draft_body"] = f"{original}\n{private}"
    _producer_seal(producer)
    denied = _producer_cli(producer, "execute", "--plan", str(producer.path), "--write")
    assert _rows(denied, code=2)[0]["reason"] == "pii_rejected"
    assert private not in guard.stdout + guard.stderr + denied.stdout + denied.stderr
    assert _calls(fork_gh) == []
    assert producer.log.read_bytes() == before
    assert producer.files() == files | {draft.name}

    clusters[0]["draft_body"] = original
    _producer_seal(producer)
    assert _producer_cli(producer, "execute", "--plan", str(producer.path)).returncode == 0
