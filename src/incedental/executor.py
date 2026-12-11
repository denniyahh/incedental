"""Fail-closed local execution of approved LINK_ONLY batches."""

from dataclasses import dataclass

from incedental.config import Profile
from incedental.execution_plan import ApprovedPlan
from incedental.journal import approval_lock, commit_state, read_state
from incedental.models import StatusUpdate
from incedental.parser import (
    MAX_LOG_BYTES,
    InputError,
    InputReadError,
    LogWriteError,
    apply_status_updates,
    parse_log,
    plan_status_updates,
    read_input,
)
from incedental.pii import ScanError, ScanSubject, scan_strings


class ExecutionError(Exception):
    """A privacy-safe preflight or checkpoint failure."""


@dataclass(frozen=True, slots=True)
class _Planned:
    cluster_id: str
    anchor: str
    action: str
    safe_url: str
    planned_status: str


def _preflight(profile: Profile, plan: ApprovedPlan) -> tuple[list[_Planned], list[StatusUpdate]]:
    try:
        data = read_input(plan.log_path, MAX_LOG_BYTES, require_regular=True)
        parsed = parse_log(data, profile)
    except (InputError, InputReadError) as error:
        raise ExecutionError("log could not be read or parsed") from error
    entries = {entry.anchor: entry for entry in parsed.entries}
    planned: list[_Planned] = []
    updates: list[StatusUpdate] = []
    for cluster in plan.clusters:
        url = f"https://github.com/{plan.upstream_repo}/issues/{cluster.upstream_number}"
        status = f"upstreamed ({url})"
        for selected in cluster.entry_anchors:
            entry = entries.get(selected.anchor)
            if entry is None or entry.status_raw != selected.expected_status_raw:
                raise ExecutionError("selected entry status no longer matches approval")
            planned.append(_Planned(cluster.cluster_id, selected.anchor, "LINK_ONLY", url, status))
            updates.append(StatusUpdate(selected.anchor, selected.expected_status_raw, status))
    _, conflicts = plan_status_updates(parsed, updates)
    if conflicts:
        raise ExecutionError("approved status selection conflicts with current log")
    subjects = [ScanSubject(f"cluster:{item.cluster_id}:url", item.safe_url) for item in planned]
    try:
        findings = scan_strings(subjects, profile.pii_patterns)
    except ScanError as error:
        raise ExecutionError("PII scanner could not complete") from error
    if findings:
        raise ExecutionError("PII policy rejected the approved outbound values")
    return planned, updates


def _receipt(
    *, dry_run: bool, planned: list[_Planned], outcome: str, pii_passed: bool = True
) -> dict[str, object]:
    results = [
        {
            "cluster_id": item.cluster_id,
            "anchor": item.anchor,
            "action": item.action,
            "safe_url": item.safe_url,
            "planned_status": item.planned_status,
            "stage": "complete" if outcome == "completed" else "preflight",
            "outcome": outcome,
        }
        for item in planned
    ]
    return {
        "schema_version": 1,
        "dry_run": dry_run,
        "pii_passed": pii_passed,
        "results": results,
        "summary": {
            "completed": len(results) if outcome == "completed" else 0,
            "failed": len(results) if outcome == "failed" else 0,
            "unattempted": 0,
        },
    }


def execute_plan(profile: Profile, plan: ApprovedPlan, *, write: bool) -> dict[str, object]:
    """Preflight an approval, then optionally atomically checkpoint its statuses."""
    if not write:
        planned, _ = _preflight(profile, plan)
        return _receipt(dry_run=True, planned=planned, outcome="planned")
    with approval_lock(plan.log_path):
        state = read_state(plan.log_path)
        if state is not None and state.get("approval_id") != plan.approval_id:
            raise ExecutionError("approval journal belongs to another approval")
        if state is not None and state.get("approval_digest") != plan.approval_digest:
            raise ExecutionError("approval journal digest does not match approval")
        if state is not None and state.get("completed") is True:
            planned, _ = _preflight_completed(profile, plan)
            return _receipt(dry_run=False, planned=planned, outcome="completed")
        if state is not None:
            try:
                planned, _ = _preflight_completed(profile, plan)
            except ExecutionError:
                pass
            else:
                commit_state(
                    plan.log_path,
                    {
                        "approval_id": plan.approval_id,
                        "approval_digest": plan.approval_digest,
                        "completed": True,
                    },
                )
                return _receipt(dry_run=False, planned=planned, outcome="completed")
        try:
            planned, updates = _preflight(profile, plan)
        except ExecutionError:
            if state is None:
                raise
            planned, updates = _preflight_completed(profile, plan)
            commit_state(
                plan.log_path,
                {
                    "approval_id": plan.approval_id,
                    "approval_digest": plan.approval_digest,
                    "completed": True,
                },
            )
            return _receipt(dry_run=False, planned=planned, outcome="completed")
        commit_state(
            plan.log_path,
            {
                "approval_id": plan.approval_id,
                "approval_digest": plan.approval_digest,
                "completed": False,
            },
        )
        try:
            result = apply_status_updates(profile, updates, write=True)
        except LogWriteError as error:
            raise ExecutionError("local checkpoint write did not complete") from error
        if result.conflicts:
            raise ExecutionError("local checkpoint conflicted during write")
        commit_state(
            plan.log_path,
            {
                "approval_id": plan.approval_id,
                "approval_digest": plan.approval_digest,
                "completed": True,
            },
        )
    return _receipt(dry_run=False, planned=planned, outcome="completed")


def _preflight_completed(
    profile: Profile, plan: ApprovedPlan
) -> tuple[list[_Planned], list[StatusUpdate]]:
    """Verify that every selected status is already at its exact approved final value."""
    data = read_input(plan.log_path, MAX_LOG_BYTES, require_regular=True)
    parsed = parse_log(data, profile)
    entries = {entry.anchor: entry for entry in parsed.entries}
    planned: list[_Planned] = []
    for cluster in plan.clusters:
        url = f"https://github.com/{plan.upstream_repo}/issues/{cluster.upstream_number}"
        status = f"upstreamed ({url})"
        for selected in cluster.entry_anchors:
            entry = entries.get(selected.anchor)
            if entry is None or entry.status_raw != status:
                raise ExecutionError("approval journal does not match current selected statuses")
            planned.append(_Planned(cluster.cluster_id, selected.anchor, "LINK_ONLY", url, status))
    return planned, []
