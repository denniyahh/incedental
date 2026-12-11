"""Preflight an approved batch and apply local checkpoints in approval order."""

import os
import stat
from dataclasses import dataclass, replace
from pathlib import Path

from incedental import github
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
from incedental.pii import ScanError, ScanSubject, scan_strings


class ExecutionError(Exception):
    """A privacy-safe preflight or execution failure, with the available receipt."""

    def __init__(
        self,
        stage: str,
        reason: str,
        *,
        index: int = 0,
        replaced: bool = False,
        field: str | None = None,
    ) -> None:
        super().__init__(f"{stage}: {reason}")
        self.stage = stage
        self.reason = reason
        self.index = index
        self.replaced = replaced
        self.field = field
        self.receipt: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class _Checkpoint:
    cluster: ApprovedCluster
    url: str | None
    status: str
    updates: tuple[StatusUpdate, ...]
    post: github.Post | None = None
    issue: github.Issue | None = None
    effect_url: str | None = None


@dataclass(slots=True)
class _Progress:
    checkpoints: list[str]
    effects: dict[str, str | None]

    def checkpoint(self, index: int) -> str | None:
        return self.checkpoints[index] if index < len(self.checkpoints) else None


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


def _read_effects(
    plan: ApprovedPlan, checkpoints: list[str], raw_effects: object
) -> dict[str, str | None]:
    if not isinstance(raw_effects, dict):
        raise ExecutionError("journal", "journal_invalid")
    effects: dict[str, str | None] = {}
    for index, cluster in enumerate(plan.clusters[: len(checkpoints)]):
        operation = cluster.upstream_operation_id
        if operation is None:
            continue
        raw = raw_effects.get(operation)
        if (
            not isinstance(raw, dict)
            or set(raw) != {"repo", "action", "number", "url"}
            or raw["repo"] != plan.upstream_repo
            or raw["action"] != cluster.upstream_action
            or type(raw["number"]) is not type(cluster.upstream_number)
            or raw["number"] != cluster.upstream_number
        ):
            raise ExecutionError("journal", "journal_invalid", index=index)
        url = raw["url"]
        if url is None and checkpoints[index] == "pending":
            effects[operation] = None
            continue
        if not isinstance(url, str):
            raise ExecutionError("journal", "journal_invalid", index=index)
        try:
            if cluster.upstream_number is None:
                github.issue_number(url, plan.upstream_repo)
            else:
                github.comment_id(url, plan.upstream_repo, cluster.upstream_number)
        except github.GitHubError:
            raise ExecutionError("journal", "journal_invalid", index=index) from None
        effects[operation] = url
    if set(effects) != set(raw_effects):
        raise ExecutionError("journal", "journal_invalid")
    return effects


def _load_progress(plan: ApprovedPlan) -> _Progress:
    try:
        if plan.clusters:
            check_lock(plan.log_path)
        state = read_state(plan.log_path, plan.approval_id)
    except JournalError as error:
        raise ExecutionError("journal", str(error)) from None
    except OSError:
        raise ExecutionError("journal", "metadata_unreadable") from None
    if state is None:
        return _Progress([], {})
    if (
        set(state) - {"upstream_effects"} != {"schema_version", "approval_digest", "checkpoints"}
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
    return _Progress(
        checkpoints, _read_effects(plan, checkpoints, state.get("upstream_effects", {}))
    )


def _persist(
    plan: ApprovedPlan, progress: _Progress, index: int, *, reason: str, replaced: bool = False
) -> None:
    state: dict[str, object] = {
        "schema_version": 1,
        "approval_digest": plan.approval_digest,
        "checkpoints": progress.checkpoints,
    }
    if progress.effects:
        state["upstream_effects"] = {
            operation: {
                "repo": plan.upstream_repo,
                "action": cluster.upstream_action,
                "number": cluster.upstream_number,
                "url": progress.effects[operation],
            }
            for cluster in plan.clusters
            if (operation := cluster.upstream_operation_id) in progress.effects
        }
    try:
        commit_state(plan.log_path, plan.approval_id, state)
    except OSError:
        raise ExecutionError("journal", reason, index=index, replaced=replaced) from None


def _checkpoint(
    cluster: ApprovedCluster, repo: str, url: str | None, post: github.Post | None = None
) -> _Checkpoint:
    representative = url or github.issue_url(repo, 1)
    return _Checkpoint(
        cluster,
        url,
        f"upstreamed ({url or '{upstream_url}'})",
        tuple(
            StatusUpdate(entry.anchor, entry.expected_status_raw, f"upstreamed ({representative})")
            for entry in cluster.entry_anchors
        ),
        post,
    )


def _resolved(
    checkpoint: _Checkpoint, issue: github.Issue, effect_url: str | None = None
) -> _Checkpoint:
    bound = _checkpoint(checkpoint.cluster, issue.repo, issue.url, checkpoint.post)
    return replace(bound, issue=issue, effect_url=effect_url)


def _prepare_posts(profile: Profile, prepared: list[_Checkpoint]) -> None:
    for index, item in enumerate(prepared):
        cluster = item.cluster
        post = None
        try:
            if cluster.draft_title is not None and cluster.draft_body is not None:
                post = github.prepare_create(
                    profile.upstream_repo,
                    cluster.draft_title,
                    cluster.draft_body,
                    cluster.draft_labels,
                )
            elif cluster.evidence_body is not None and cluster.upstream_number is not None:
                post = github.prepare_comment(
                    profile.upstream_repo, cluster.upstream_number, cluster.evidence_body
                )
        except github.GitHubError as error:
            raise ExecutionError(
                "transport", error.reason, index=index, field=error.field
            ) from None
        try:
            targets = (
                ScanSubject("repo", profile.upstream_repo),
                ScanSubject("number", str(cluster.upstream_number)),
            )
            findings = scan_strings(post.subjects if post else targets, profile.pii_patterns)
        except ScanError:
            raise ExecutionError("pii", "scanner_failed", index=index) from None
        if findings:
            raise ExecutionError("pii", "pii_rejected", index=index)
        prepared[index] = replace(item, post=post)


def _verify_targets(plan: ApprovedPlan, prepared: list[_Checkpoint], progress: _Progress) -> None:
    targets: dict[int, github.Issue] = {}
    for index, item in enumerate(prepared):
        number = item.cluster.upstream_number
        if number is None or item.effect_url is not None:
            continue
        try:
            issue = targets.get(number)
            if issue is None:
                issue = targets[number] = github.read_issue(plan.upstream_repo, number)
        except github.GitHubError as error:
            raise ExecutionError("target", error.reason, index=index) from None
        prepared[index] = _resolved(item, issue)
        if (
            item.cluster.upstream_action == "ADD_EVIDENCE"
            and progress.checkpoint(index) is None
            and issue.state != "open"
        ):
            raise ExecutionError("target", "issue_closed", index=index)


def _reconcile_remote(
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
    outcomes: list[_Outcome],
) -> set[int]:
    recovered: set[int] = set()
    for index, item in enumerate(prepared[: len(progress.checkpoints)]):
        operation = item.cluster.upstream_operation_id
        if operation is not None:
            recorded = progress.effects[operation]
            try:
                number = item.cluster.upstream_number
                if number is None:
                    issue = github.reconcile_create(plan.upstream_repo, operation, recorded)
                    effect_url = issue.url
                else:
                    issue = github.read_issue(plan.upstream_repo, number)
                    prepared[index] = _resolved(item, issue)
                    effect_url = github.reconcile_comment(issue, operation, recorded).url
            except github.GitHubError as error:
                raise ExecutionError("reconcile", error.reason, index=index) from None
            prepared[index] = _resolved(item, issue, effect_url)
            progress.effects[operation] = effect_url
            if recorded is None:
                recovered.add(index)
            outcomes[index] = _Outcome("checkpoint", "partially_applied")
        if progress.checkpoint(index) == "completed":
            outcomes[index] = _Outcome("complete", "completed")
    return recovered


def _preflight(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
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
        stored = progress.checkpoint(index)
        pending_applied = (
            stored == "pending"
            and checkpoint.url is not None
            and all(
                status_by_anchor.get(update.anchor) == update.new_status
                for update in checkpoint.updates
            )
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
    for index in range(min(first_failed, len(progress.checkpoints))):
        if progress.checkpoint(index) == "completed":
            outcomes[index] = _Outcome("complete", "completed")
    if failure is not None:
        raise ExecutionError("preflight", failure.reason.value, index=first_failed)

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
    prepared: list[_Checkpoint],
    progress: _Progress,
    already_applied: set[int],
    outcomes: list[_Outcome],
    recovered: set[int],
) -> None:
    for index, checkpoint in enumerate(prepared):
        if progress.checkpoint(index) == "completed":
            continue
        operation = checkpoint.cluster.upstream_operation_id
        if progress.checkpoint(index) is None:
            number = checkpoint.cluster.upstream_number
            if operation is not None and number is not None:
                try:
                    issue = github.read_issue(plan.upstream_repo, number)
                except github.GitHubError as error:
                    raise ExecutionError("target", error.reason, index=index) from None
                checkpoint = prepared[index] = _resolved(checkpoint, issue)
                if issue.state != "open":
                    raise ExecutionError("target", "issue_closed", index=index)
            progress.checkpoints.append("pending")
            if operation is not None:
                progress.effects[operation] = None
            _persist(plan, progress, index, reason="intent_not_saved")
            if operation is not None and checkpoint.post is not None:
                try:
                    if checkpoint.issue is None:
                        issue = github.create_issue(checkpoint.post, plan.upstream_repo, operation)
                        effect_url = issue.url
                    else:
                        issue = checkpoint.issue
                        effect_url = github.post_comment(checkpoint.post, issue, operation).url
                except github.GitHubError as error:
                    raise ExecutionError("upstream", error.reason, index=index) from None
                checkpoint = _resolved(checkpoint, issue, effect_url)
                prepared[index] = checkpoint
                progress.effects[operation] = effect_url
                outcomes[index] = _Outcome("checkpoint", "partially_applied")
                _persist(plan, progress, index, reason="confirmation_not_saved")
        elif index in recovered:
            _persist(plan, progress, index, reason="confirmation_not_saved")
        applied = index in already_applied or _apply_checkpoint(profile, plan, checkpoint, index)
        progress.checkpoints[index] = "completed"
        _persist(plan, progress, index, reason="completion_not_saved", replaced=applied)
        outcomes[index] = _Outcome("complete", "completed")


def _receipt(
    prepared: list[_Checkpoint],
    outcomes: list[_Outcome],
    *,
    dry_run: bool,
    pii_passed: bool,
    failure: ExecutionError | None = None,
) -> dict[str, object]:
    results: list[dict[str, object]] = []
    summary = dict.fromkeys(("completed", "partially_applied", "failed", "unattempted"), 0)
    for item, outcome in zip(prepared, outcomes, strict=True):
        result: dict[str, object] = {
            "cluster_id": item.cluster.cluster_id,
            "action": item.cluster.upstream_action,
            "fork_action": item.cluster.fork_action,
            "safe_url": item.url if item.issue is not None else None,
            "planned_status": item.status,
            "stage": outcome.stage,
            "outcome": outcome.outcome,
        }
        if outcome.reason is not None:
            result["reason"] = outcome.reason
        if item.cluster.upstream_operation_id is not None:
            result["operation_id"] = item.cluster.upstream_operation_id
        if item.issue is not None:
            result["upstream_state"] = item.issue.state
        if item.effect_url is not None:
            result["effect_url"] = item.effect_url
        results.append(result)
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
        error = {"stage": failure.stage, "reason": failure.reason}
        if failure.field is not None:
            error["field"] = f"clusters[{failure.index}].{failure.field}"
        receipt["error"] = error
    return receipt


def execute_plan(profile: Profile, plan: ApprovedPlan, *, write: bool) -> dict[str, object]:
    """Validate the whole approval before local effects, then commit one cluster at a time."""
    prepared = [
        _checkpoint(
            cluster,
            plan.upstream_repo,
            github.issue_url(plan.upstream_repo, cluster.upstream_number)
            if cluster.upstream_number is not None
            else None,
        )
        for cluster in plan.clusters
    ]
    outcomes = [_Outcome("pending", "unattempted") for _ in prepared]
    pii_passed = not prepared
    try:
        progress = _load_progress(plan)
        if prepared:
            _check_target(profile.log_path, plan.log_path)
            _prepare_posts(profile, prepared)
            pii_passed = True
            if not write:
                _reconcile_remote(plan, prepared, progress, outcomes)
                _preflight(profile, plan, prepared, progress, outcomes)
                _verify_targets(plan, prepared, progress)
                outcomes = [_Outcome("preflight", "planned") for _ in prepared]
            else:
                if not progress.effects:
                    _preflight(profile, plan, prepared, progress, outcomes)
                    _verify_targets(plan, prepared, progress)
                try:
                    with approval_lock(plan.log_path):
                        outcomes = [_Outcome("pending", "unattempted") for _ in prepared]
                        progress = _load_progress(plan)
                        recovered = _reconcile_remote(plan, prepared, progress, outcomes)
                        already_applied = _preflight(profile, plan, prepared, progress, outcomes)
                        _verify_targets(plan, prepared, progress)
                        _execute_checkpoints(
                            profile, plan, prepared, progress, already_applied, outcomes, recovered
                        )
                except JournalError as error:
                    raise ExecutionError("lock", str(error)) from None
                except OSError:
                    raise ExecutionError("lock", "lock_unavailable") from None
    except ExecutionError as failure:
        if outcomes and outcomes[failure.index].outcome != "completed":
            outcome = (
                "partially_applied"
                if failure.replaced or outcomes[failure.index].outcome == "partially_applied"
                else "failed"
            )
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
