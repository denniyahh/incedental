"""Offline approved fork mirror decisions, transport and recovery."""

import base64
import csv
import json
import subprocess
from pathlib import Path

import pytest
from test_execute import UPSTREAM, _Approval, _cluster, _entry, _status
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


def _ensure(cluster: dict, *, operation: str = FORK_OP, **fields: object) -> dict:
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


def _rows(result: subprocess.CompletedProcess[str], *, code: int = 0) -> list[dict]:
    assert result.returncode == code, result.stderr
    return json.loads(result.stdout)["results"]


def _fork_posts(root: Path) -> list:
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
        inputs["fork_body_template"] += "\ud800"
    elif fault == "title_nul":
        inputs["fork_title"] += "\0"
    elif fault == "label_nul":
        labels = [*LABELS, "escaped\0label"]
        _profile(fork_approval, fork_labels={"default": LABELS[:1], "bug": labels})
        inputs["fork_labels"] = labels
    elif fault == "dirty":
        inputs["fork_body_template"] += "/home/example-user"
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
    pages: list = [[]]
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


def test_fork_baseline_upstream_only_control(fork_approval: _Approval, fork_gh: Path) -> None:
    _settings(fork_gh)
    fork_approval.save(clusters=[_create(1)])
    assert _rows(_run(fork_approval, write=True))[0]["outcome"] == "completed"
    assert _fork_posts(fork_gh) == []
    assert len(_posts(fork_gh)) == 1
