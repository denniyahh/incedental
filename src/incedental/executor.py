"""Preflight an approved batch and apply local checkpoints in approval order."""

import os
import stat
from dataclasses import dataclass, replace
from pathlib import Path

from incedental.config import Profile
from incedental.execution_plan import ApprovedCluster, ApprovedPlan
from incedental.journal import JournalError, approval_lock, check_lock, commit_state, read_state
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
from incedental.pii import ScanError, scan_strings


class ExecutionError(Exception):
    """A privacy-safe preflight or execution failure, with the available receipt."""

    def __init__(
        self,
        stage: str,
        reason: str,
        *,
        index: int = 0,
        replaced: bool = False,
    ) -> None:
        super().__init__(f"{stage}: {reason}")
        self.stage = stage
        self.reason = reason
        self.index = index
        self.replaced = replaced
        self.receipt: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class _Checkpoint:
    cluster: ApprovedCluster
    url: str
    status: str
    updates: tuple[StatusUpdate, ...]


@dataclass(frozen=True, slots=True)
class _Outcome:
    stage: str
    outcome: str
    reason: str | None = None


def _check_target(profile_path: Path, bound_path: Path) -> os.stat_result:
    """Confirm that both path spellings still identify the approved regular log."""
    try:
        if (
            profile_path.resolve(strict=True) != bound_path
            or bound_path.resolve(strict=True) != bound_path
        ):
            raise ExecutionError("preflight", "target_changed")
        info = bound_path.lstat()
    except OSError, ValueError:
        raise ExecutionError("preflight", "target_unreadable") from None
    if not stat.S_ISREG(info.st_mode):
        raise ExecutionError("preflight", "target_changed")
    if info.st_nlink != 1:
        raise ExecutionError("preflight", "hard_links")
    return info


def _load_progress(plan: ApprovedPlan) -> list[str]:
    try:
        if plan.clusters:
            check_lock(plan.log_path)
        state = read_state(plan.log_path, plan.approval_id)
    except JournalError as error:
        raise ExecutionError("journal", str(error)) from None
    except OSError:
        raise ExecutionError("journal", "metadata_unreadable") from None
    if state is None:
        return []
    if (
        set(state) != {"schema_version", "approval_digest", "checkpoints"}
        or type(state["schema_version"]) is not int
        or state["schema_version"] != 1
    ):
        raise ExecutionError("journal", "journal_invalid")
    if state["approval_digest"] != plan.approval_digest:
        raise ExecutionError("journal", "approval_digest_mismatch")
    checkpoints = state["checkpoints"]
    if (
        not isinstance(checkpoints, list)
        or not 1 <= len(checkpoints) <= len(plan.clusters)
        or any(item != "completed" for item in checkpoints[:-1])
        or checkpoints[-1] not in ("completed", "pending")
    ):
        raise ExecutionError("journal", "journal_invalid")
    return checkpoints


def _persist(plan: ApprovedPlan, progress: list[str], index: int, *, replaced: bool) -> None:
    try:
        commit_state(
            plan.log_path,
            plan.approval_id,
            {
                "schema_version": 1,
                "approval_digest": plan.approval_digest,
                "checkpoints": progress,
            },
        )
    except OSError:
        reason = "completion_not_saved" if progress[index] == "completed" else "intent_not_saved"
        raise ExecutionError("journal", reason, index=index, replaced=replaced) from None


def _prepare(plan: ApprovedPlan) -> tuple[_Checkpoint, ...]:
    prepared: list[_Checkpoint] = []
    for cluster in plan.clusters:
        url = f"https://github.com/{plan.upstream_repo}/issues/{cluster.upstream_number}"
        status = f"upstreamed ({url})"
        updates = tuple(
            StatusUpdate(entry.anchor, entry.expected_status_raw, status)
            for entry in cluster.entry_anchors
        )
        prepared.append(_Checkpoint(cluster, url, status, updates))
    return tuple(prepared)


def _preflight(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: tuple[_Checkpoint, ...],
    progress: list[str],
    outcomes: list[_Outcome],
) -> set[int]:
    before = _check_target(profile.log_path, plan.log_path)
    try:
        data = read_input(plan.log_path, MAX_LOG_BYTES, require_regular=True)
        parsed = parse_log(data, profile)
    except InputError, InputReadError:
        raise ExecutionError("preflight", "log_unreadable") from None
    if not os.path.samestat(before, _check_target(profile.log_path, plan.log_path)):
        raise ExecutionError("preflight", "snapshot_changed")

    status_by_anchor = {entry.anchor: entry.status_raw for entry in parsed.entries}
    already_applied: set[int] = set()
    updates: list[StatusUpdate] = []
    cluster_indices: list[int] = []
    for index, checkpoint in enumerate(prepared):
        stored = progress[index] if index < len(progress) else None
        pending_applied = stored == "pending" and all(
            status_by_anchor.get(update.anchor) == update.new_status
            for update in checkpoint.updates
        )
        if stored == "completed" or pending_applied:
            already_applied.add(index)
            updates.extend(
                replace(update, expected_status_raw=update.new_status)
                for update in checkpoint.updates
            )
        else:
            updates.extend(checkpoint.updates)
        cluster_indices.extend([index] * len(checkpoint.updates))

    _, conflicts = plan_status_updates(parsed, updates)
    failure = conflicts[0] if conflicts else None
    first_failed = cluster_indices[failure.index] if failure else len(prepared)
    for index in range(min(first_failed, len(progress))):
        if progress[index] == "completed":
            outcomes[index] = _Outcome("complete", "completed")
    if failure is not None:
        raise ExecutionError("preflight", failure.reason.value, index=first_failed)

    # LINK_ONLY uses no outbound strings. The same scanner gate runs for every execution.
    try:
        findings = scan_strings((), profile.pii_patterns)
    except ScanError:
        raise ExecutionError("pii", "scanner_failed") from None
    if findings:
        raise ExecutionError("pii", "pii_rejected")
    return already_applied


def _apply_checkpoint(
    profile: Profile, plan: ApprovedPlan, checkpoint: _Checkpoint, index: int
) -> bool:
    try:
        _check_target(profile.log_path, plan.log_path)
        bound = replace(profile, log_path=plan.log_path)
        applied = apply_status_updates(
            bound, checkpoint.updates, write=True, require_canonical=True
        )
    except ExecutionError as error:
        raise ExecutionError("checkpoint", error.reason, index=index) from None
    except InputError, InputReadError:
        raise ExecutionError("checkpoint", "log_unreadable", index=index) from None
    except LogWriteError as error:
        raise ExecutionError(
            "checkpoint", "log_write_failed", index=index, replaced=error.replaced
        ) from None
    if applied.conflicts:
        raise ExecutionError("checkpoint", applied.conflicts[0].reason.value, index=index)
    return bool(applied.unified_diff)


def _execute_checkpoints(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: tuple[_Checkpoint, ...],
    progress: list[str],
    already_applied: set[int],
    outcomes: list[_Outcome],
) -> None:
    for index, checkpoint in enumerate(prepared):
        if index < len(progress) and progress[index] == "completed":
            continue
        if index == len(progress):
            progress.append("pending")
            _persist(plan, progress, index, replaced=False)
        applied = index in already_applied or _apply_checkpoint(profile, plan, checkpoint, index)
        progress[index] = "completed"
        _persist(plan, progress, index, replaced=applied)
        outcomes[index] = _Outcome("complete", "completed")


def _receipt(
    prepared: tuple[_Checkpoint, ...],
    outcomes: list[_Outcome],
    *,
    dry_run: bool,
    pii_passed: bool,
    failure: ExecutionError | None = None,
) -> dict[str, object]:
    results: list[dict[str, object]] = []
    summary = dict.fromkeys(("completed", "partially_applied", "failed", "unattempted"), 0)
    for item, outcome in zip(prepared, outcomes, strict=True):
        result = {
            "cluster_id": item.cluster.cluster_id,
            "action": item.cluster.upstream_action,
            "fork_action": item.cluster.fork_action,
            "safe_url": item.url,
            "planned_status": item.status,
            "stage": outcome.stage,
            "outcome": outcome.outcome,
        }
        if outcome.reason is not None:
            result["reason"] = outcome.reason
        results.append(dict(result))
        if outcome.outcome in summary:
            summary[outcome.outcome] += 1
    receipt: dict[str, object] = {
        "schema_version": 1,
        "dry_run": dry_run,
        "pii_passed": pii_passed,
        "results": results,
        "summary": summary,
    }
    if failure is not None:
        receipt["error"] = {"stage": failure.stage, "reason": failure.reason}
    return receipt


def execute_plan(profile: Profile, plan: ApprovedPlan, *, write: bool) -> dict[str, object]:
    """Validate the whole approval before local effects, then commit one cluster at a time."""
    prepared = _prepare(plan)
    outcomes = [_Outcome("pending", "unattempted") for _ in prepared]
    pii_passed = not prepared
    try:
        progress = _load_progress(plan)
        if prepared:
            _preflight(profile, plan, prepared, progress, outcomes)
            pii_passed = True
            if not write:
                outcomes = [_Outcome("preflight", "planned") for _ in prepared]
            else:
                try:
                    with approval_lock(plan.log_path):
                        outcomes = [_Outcome("pending", "unattempted") for _ in prepared]
                        progress = _load_progress(plan)
                        already_applied = _preflight(profile, plan, prepared, progress, outcomes)
                        _execute_checkpoints(
                            profile, plan, prepared, progress, already_applied, outcomes
                        )
                except JournalError as error:
                    raise ExecutionError("lock", str(error)) from None
                except OSError:
                    raise ExecutionError("lock", "lock_unavailable") from None
    except ExecutionError as failure:
        if outcomes and outcomes[failure.index].outcome != "completed":
            outcome = "partially_applied" if failure.replaced else "failed"
            outcomes[failure.index] = _Outcome(failure.stage, outcome, failure.reason)
        failure.receipt = _receipt(
            prepared,
            outcomes,
            dry_run=not write,
            pii_passed=pii_passed and failure.stage != "pii",
            failure=failure,
        )
        raise
    return _receipt(prepared, outcomes, dry_run=not write, pii_passed=pii_passed)
