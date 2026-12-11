"""Offline execution-plan and local checkpoint tests."""

import hashlib
import json
from pathlib import Path

import pytest

from incedental.cli import main
from incedental.execution_plan import load_approved_plan
from incedental.executor import execute_plan
from incedental.parser import heading_hash


def _digest(document: dict[str, object]) -> str:
    unsigned = {key: value for key, value in document.items() if key != "approval_digest"}
    encoded = json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def test_link_only_cli_preview_then_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "incidents.md"
    log.write_text(
        "# Incident log\n\n## 2026-01-01 example tool\n- **Status:** open\n- **Version:** 1.0.0\n",
        encoding="utf-8",
    )
    profile = tmp_path / "profile.json"
    profile.write_text(
        json.dumps(
            {
                "name": "example-project",
                "log_path": str(log),
                "upstream_repo": "example-org/example-repo",
                "fork_repo": None,
                "local_checkout": str(tmp_path),
                "base_ref": "main",
                "fork_labels": {"default": [], "bug": [], "enhancement": [], "needs_repro": []},
                "pii_patterns": [],
                "min_version_for_active": "1.0.0",
                "fields": {
                    "status": "Status",
                    "version": "Version",
                    "component": "Produced by",
                    "artifact": "Artifact",
                    "summary": "What was wrong",
                    "evidence": "Evidence",
                    "recurrence": "Recurrence",
                },
            }
        ),
        encoding="utf-8",
    )
    anchor = f"2026-01-01:{heading_hash('2026-01-01 example tool')}"
    document: dict[str, object] = {
        "schema_version": 1,
        "approval_id": "0123456789abcdef0123456789abcdef",
        "approval_digest": "",
        "profile": "example-project",
        "upstream_repo": "example-org/example-repo",
        "fork_repo": None,
        "log_path": str(log.resolve()),
        "clusters": [
            {
                "cluster_id": "cluster-1",
                "upstream_action": "LINK_ONLY",
                "upstream_number": 42,
                "fork_action": "SKIP",
                "entry_anchors": [{"anchor": anchor, "expected_status_raw": "open"}],
                "target_status_template": "upstreamed ({upstream_url})",
            }
        ],
    }
    document["approval_digest"] = _digest(document)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(document), encoding="utf-8")

    gh_calls: list[object] = []
    monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: gh_calls.append(args) or None)
    before = log.read_bytes()
    assert main(["--config", str(profile), "execute", "--plan", str(plan)]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["dry_run"] is True
    assert (
        preview["results"][0]["safe_url"] == "https://github.com/example-org/example-repo/issues/42"
    )
    assert preview["results"][0]["planned_status"] == (
        "upstreamed (https://github.com/example-org/example-repo/issues/42)"
    )
    assert log.read_bytes() == before
    assert gh_calls == []

    assert main(["--config", str(profile), "execute", "--plan", str(plan), "--write"]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["dry_run"] is False
    assert receipt["results"][0]["outcome"] == "completed"
    assert (
        b"- **Status:** upstreamed (https://github.com/example-org/example-repo/issues/42)"
        in log.read_bytes()
    )
    assert gh_calls == []


def test_same_approval_retry_after_status_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "incidents.md"
    log.write_text(
        "# Incident log\n\n## 2026-01-01 example tool\n- **Status:** open\n",
        encoding="utf-8",
    )
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(
        json.dumps(
            {
                "name": "example-project",
                "log_path": str(log),
                "upstream_repo": "example-org/example-repo",
                "local_checkout": str(tmp_path),
                "base_ref": "main",
                "fork_repo": None,
                "fork_labels": {"default": [], "bug": [], "enhancement": [], "needs_repro": []},
                "pii_patterns": [],
                "fields": {
                    "status": "Status",
                    "component": "Produced by",
                    "artifact": "Artifact",
                    "summary": "Summary",
                },
            }
        ),
        encoding="utf-8",
    )
    from incedental.config import load_profile

    profile = load_profile(profile_path)
    anchor = f"2026-01-01:{heading_hash('2026-01-01 example tool')}"
    document: dict[str, object] = {
        "schema_version": 1,
        "approval_id": "abcdefabcdefabcdefabcdefabcdefab",
        "approval_digest": "",
        "profile": profile.name,
        "upstream_repo": profile.upstream_repo,
        "fork_repo": None,
        "log_path": str(log.resolve()),
        "clusters": [
            {
                "cluster_id": "one",
                "upstream_action": "LINK_ONLY",
                "upstream_number": 7,
                "fork_action": "SKIP",
                "entry_anchors": [{"anchor": anchor, "expected_status_raw": "open"}],
                "target_status_template": "upstreamed ({upstream_url})",
            }
        ],
    }
    document["approval_digest"] = _digest(document)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(document), encoding="utf-8")
    plan = load_approved_plan(plan_path, profile)
    import incedental.executor as executor_module

    original_commit = executor_module.commit_state
    calls = 0

    def fail_after_replace(path: Path, state: dict[str, object]) -> None:
        nonlocal calls
        calls += 1
        original_commit(path, state)
        if calls == 2:
            raise OSError("injected journal failure")

    monkeypatch.setattr(executor_module, "commit_state", fail_after_replace)
    with pytest.raises(OSError):
        execute_plan(profile, plan, write=True)
    assert (
        b"- **Status:** upstreamed (https://github.com/example-org/example-repo/issues/7)"
        in log.read_bytes()
    )
    monkeypatch.setattr(executor_module, "commit_state", original_commit)
    receipt = execute_plan(profile, plan, write=True)
    assert receipt["results"][0]["outcome"] == "completed"
