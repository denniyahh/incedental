"""Preflight an approved batch and apply local checkpoints in approval order."""

import os
import stat
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from incedental import github, parser
from incedental.config import Profile
from incedental.execution_plan import (
    FORK_DATES_PREFIX,
    FORK_UPSTREAM_HEADER,
    FORK_UPSTREAM_PREFIX,
    FORK_UPSTREAM_SLOT,
    MAX_ISSUE_NUMBER,
    ApprovedCluster,
    ApprovedFork,
    ApprovedPlan,
    fork_header_lines,
)
from incedental.journal import JournalError, approval_lock, check_lock, commit_state, read_state
from incedental.models import StatusUpdate
from incedental.parser import (
    InputError,
    InputReadError,
    LogOutputSizeError,
    LogWriteError,
    apply_status_updates,
    markdown_prose_lines,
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
class _ForkDecision:
    disposition: str
    url: str | None = None
    source_cluster_id: str | None = None
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Checkpoint:
    cluster: ApprovedCluster
    url: str | None
    status: str
    updates: tuple[StatusUpdate, ...]
    post: github.Post | None = None
    issue: github.Issue | None = None
    effect_url: str | None = None
    fork: _ForkDecision | None = None


@dataclass(frozen=True, slots=True)
class _ForkEffect:
    disposition: str
    number: int
    url: str | None = None


@dataclass(slots=True)
class _Progress:
    checkpoints: list[str]
    effects: dict[str, str | None]
    fork_effects: dict[str, _ForkEffect]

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


def _log_snapshot(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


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


def _read_fork_effects(
    plan: ApprovedPlan, checkpoints: list[str], raw_effects: object
) -> dict[str, _ForkEffect]:
    if not isinstance(raw_effects, dict):
        raise ExecutionError("journal", "journal_invalid")
    effects: dict[str, _ForkEffect] = {}
    for index, cluster in enumerate(plan.clusters[: len(checkpoints)]):
        if cluster.fork is None:
            continue
        operation = cluster.fork.operation_id
        pending = checkpoints[index] == "pending"
        if operation not in raw_effects and pending:
            continue
        raw = raw_effects.get(operation)
        if (
            plan.fork_repo is None
            or not isinstance(raw, dict)
            or set(raw) != {"repo", "disposition", "number", "url"}
            or raw["repo"] != plan.fork_repo
            or raw["disposition"] not in ("create", "reuse")
            or type(raw["number"]) is not int
            or not 1 <= raw["number"] <= MAX_ISSUE_NUMBER
            or (cluster.upstream_number is not None and raw["number"] != cluster.upstream_number)
        ):
            raise ExecutionError("journal", "journal_invalid", index=index)
        url = raw["url"]
        if url is None and pending and raw["disposition"] == "create":
            effects[operation] = _ForkEffect("create", raw["number"])
            continue
        if not isinstance(url, str):
            raise ExecutionError("journal", "journal_invalid", index=index)
        try:
            mirror_number = github.issue_number(url, plan.fork_repo)
        except github.GitHubError:
            raise ExecutionError("journal", "journal_invalid", index=index) from None
        effects[operation] = _ForkEffect(
            raw["disposition"], raw["number"], github.issue_url(plan.fork_repo, mirror_number)
        )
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
        return _Progress([], {}, {})
    if (
        set(state) - {"upstream_effects", "fork_effects"}
        != {"schema_version", "approval_digest", "checkpoints"}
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
        checkpoints,
        _read_effects(plan, checkpoints, state.get("upstream_effects", {})),
        _read_fork_effects(plan, checkpoints, state.get("fork_effects", {})),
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
    if progress.fork_effects:
        state["fork_effects"] = {
            operation: {
                "repo": plan.fork_repo,
                "disposition": effect.disposition,
                "number": effect.number,
                "url": effect.url,
            }
            for operation, effect in progress.fork_effects.items()
        }
    try:
        commit_state(plan.log_path, plan.approval_id, state)
    except OSError:
        raise ExecutionError("journal", reason, index=index, replaced=replaced) from None


def _checkpoint(
    cluster: ApprovedCluster, repo: str, url: str | None, post: github.Post | None = None
) -> _Checkpoint:
    representative = url or github.issue_url(repo, MAX_ISSUE_NUMBER)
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
    return replace(
        checkpoint,
        url=bound.url,
        status=bound.status,
        updates=bound.updates,
        issue=issue,
        effect_url=effect_url,
    )


def _scan_outbound(
    profile: Profile, log_path: Path, subjects: Sequence[ScanSubject], index: int
) -> None:
    try:
        findings = scan_strings(subjects, profile.pii_patterns)
    except ScanError:
        raise ExecutionError("pii", "scanner_failed", index=index) from None
    private_paths = {str(profile.log_path), str(log_path)}
    if findings or any(path in subject.text for subject in subjects for path in private_paths):
        raise ExecutionError("pii", "pii_rejected", index=index)


def _prepare_posts(profile: Profile, plan: ApprovedPlan, prepared: list[_Checkpoint]) -> None:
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
        targets = (
            ScanSubject("repo", profile.upstream_repo),
            ScanSubject("number", str(cluster.upstream_number)),
        )
        _scan_outbound(profile, plan.log_path, post.subjects if post else targets, index)
        if cluster.fork is not None and (repo := plan.fork_repo) is not None:
            _prepare_fork_post(profile, plan.log_path, repo, cluster.fork, index)
            if item.url is not None:
                _prepare_fork_post(profile, plan.log_path, repo, cluster.fork, index, url=item.url)
        prepared[index] = replace(item, post=post)


def _prepare_fork_post(
    profile: Profile,
    log_path: Path,
    repo: str,
    fork: ApprovedFork,
    index: int,
    *,
    url: str | None = None,
) -> github.Post:
    group = profile.fork_labels.get(fork.label_group)
    defaults = profile.fork_labels.get("default", ())
    if group is None or tuple(dict.fromkeys((*defaults, *group))) != fork.labels:
        raise ExecutionError("preflight", "fork_labels_changed", index=index)
    body = (
        fork.body_template
        if url is None
        else fork.body_template.replace(FORK_UPSTREAM_SLOT, url, 1)
    )
    try:
        post = github.prepare_create(repo, fork.title, body, fork.labels)
    except github.GitHubError as error:
        field = f"fork_{error.field}" if error.field is not None else None
        raise ExecutionError("transport", error.reason, index=index, field=field) from None
    _scan_outbound(profile, log_path, post.subjects, index)
    return post


def _verify_targets(plan: ApprovedPlan, prepared: list[_Checkpoint], progress: _Progress) -> None:
    targets: dict[int, github.Issue] = {}
    for index, item in enumerate(prepared):
        number = item.cluster.upstream_number
        if number is None or item.issue is not None:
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


def _verify_created_mirror(issue: github.Issue, upstream_url: str) -> None:
    if fork_header_lines(markdown_prose_lines(issue.body), FORK_UPSTREAM_HEADER) != [
        FORK_UPSTREAM_PREFIX + upstream_url
    ]:
        raise github.GitHubError("unexpected_mirror_reference")


def _verify_reused_mirror(repo: str, url: str, upstream_repo: str, number: int) -> github.Issue:
    issue = github.read_issue(repo, github.issue_number(url, repo))
    if number not in github.mirror_references(issue, upstream_repo):
        raise github.GitHubError("unexpected_mirror_reference")
    return issue


def _reconcile_fork(
    plan: ApprovedPlan, item: _Checkpoint, effect: _ForkEffect, operation: str, index: int
) -> github.Issue:
    upstream_url = github.issue_url(plan.upstream_repo, effect.number)
    if item.url != upstream_url or plan.fork_repo is None:
        raise ExecutionError("reconcile", "unexpected_mirror_target", index=index)
    try:
        if effect.disposition == "reuse" and effect.url is not None:
            return _verify_reused_mirror(
                plan.fork_repo, effect.url, plan.upstream_repo, effect.number
            )
        issue = github.reconcile_create(plan.fork_repo, operation, effect.url)
        _verify_created_mirror(issue, upstream_url)
    except github.GitHubError as error:
        raise ExecutionError("reconcile", error.reason, index=index) from None
    return issue


def _reconcile_remote(
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
    outcomes: list[_Outcome],
    *,
    write: bool,
) -> None:
    """Verify known effects and save new confirmations when called under the write lock."""
    for index, item in enumerate(prepared[: len(progress.checkpoints)]):
        operation = item.cluster.upstream_operation_id
        number = item.cluster.upstream_number
        if operation is not None:
            recorded = progress.effects[operation]
            try:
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
            outcomes[index] = _Outcome("checkpoint", "partially_applied")
            if write and recorded is None:
                _persist(plan, progress, index, reason="confirmation_not_saved")
        elif number is not None and progress.checkpoint(index) == "completed":
            try:
                issue = github.read_issue(plan.upstream_repo, number)
            except github.GitHubError as error:
                raise ExecutionError("reconcile", error.reason, index=index) from None
            prepared[index] = _resolved(item, issue)
        fork = item.cluster.fork
        if (
            fork is not None
            and (effect := progress.fork_effects.get(fork.operation_id)) is not None
        ):
            item = prepared[index]
            prepared[index] = replace(item, fork=_ForkDecision(effect.disposition))
            mirror = _reconcile_fork(plan, item, effect, fork.operation_id, index)
            prepared[index] = replace(item, fork=_ForkDecision(effect.disposition, mirror.url))
            progress.fork_effects[fork.operation_id] = replace(effect, url=mirror.url)
            if effect.disposition == "create":
                outcomes[index] = _Outcome("checkpoint", "partially_applied")
            if write and effect.url is None:
                _persist(plan, progress, index, reason="fork_confirmation_not_saved")


def _preflight(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
    outcomes: list[_Outcome],
) -> set[int]:
    before = _log_snapshot(_check_target(profile.log_path, plan.log_path))
    try:
        data = read_input(plan.log_path, parser.MAX_LOG_BYTES, require_regular=True)
        parsed = parse_log(data, profile)
    except InputError, InputReadError:
        raise ExecutionError("preflight", "log_unreadable") from None
    if before != _log_snapshot(_check_target(profile.log_path, plan.log_path)):
        raise ExecutionError("preflight", "snapshot_changed")

    entries = {entry.anchor: entry for entry in parsed.entries}
    already_applied: set[int] = set()
    updates: list[StatusUpdate] = []
    cluster_indices: list[int] = []
    for index, checkpoint in enumerate(prepared):
        stored = progress.checkpoint(index)
        pending_applied = (
            stored == "pending"
            and checkpoint.url is not None
            and (
                checkpoint.cluster.fork is None
                or (checkpoint.fork is not None and checkpoint.fork.url is not None)
            )
            and all(
                (entry := entries.get(update.anchor)) is not None
                and entry.status_raw == update.new_status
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

    new_lines, conflicts = plan_status_updates(parsed, updates)
    failure = conflicts[0] if conflicts else None
    first_failed = cluster_indices[failure.index] if failure else len(prepared)
    size = len(data)
    for index, item in enumerate(prepared):
        if failure is not None and index == first_failed:
            raise ExecutionError("preflight", failure.reason.value, index=index)
        if index not in already_applied:
            size += sum(
                len(new_lines[line - 1]) - len(parsed.lines[line - 1])
                for update in item.updates
                if (line := entries[update.anchor].status_line) is not None
            )
            if size > parser.MAX_LOG_BYTES:
                raise ExecutionError("preflight", "log_too_large", index=index)
        fork = item.cluster.fork
        if fork is not None:
            dates = dict.fromkeys(
                entries[entry.anchor].date for entry in item.cluster.entry_anchors
            )
            if fork_header_lines(markdown_prose_lines(fork.body_template), FORK_DATES_PREFIX) != [
                FORK_DATES_PREFIX + ", ".join(dates)
            ]:
                raise ExecutionError("preflight", "fork_incident_dates_changed", index=index)
        if progress.checkpoint(index) == "completed":
            outcomes[index] = _Outcome("complete", "completed")

    return already_applied


def _reconcile_then_preflight(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
    outcomes: list[_Outcome],
    *,
    write: bool,
) -> set[int]:
    try:
        _reconcile_remote(plan, prepared, progress, outcomes, write=write)
    except ExecutionError as error:
        if error.index:
            # Confirm the reconciled prefix's local checkpoints even when later proof failed.
            try:
                _preflight(profile, plan, prepared[: error.index], progress, outcomes)
            except ExecutionError as conflict:
                _record_failure(prepared, outcomes, conflict)
        raise
    return _preflight(profile, plan, prepared, progress, outcomes)


def _choose_fork(
    prepared: list[_Checkpoint], index: int, candidates: Sequence[github.Issue]
) -> _ForkDecision:
    if len(candidates) > 1:
        prepared[index] = replace(
            prepared[index],
            fork=_ForkDecision("ambiguous", candidates=tuple(issue.url for issue in candidates)),
        )
        raise ExecutionError("fork", "fork_mirror_ambiguous", index=index)
    if candidates:
        return _ForkDecision("reuse", candidates[0].url)
    return _ForkDecision("create")


def _check_labels(labels: tuple[str, ...], available: frozenset[str], index: int) -> None:
    if not available.issuperset(labels):
        raise ExecutionError("fork", "fork_label_missing", index=index)


def _fork_labels(repo: str, index: int) -> frozenset[str]:
    try:
        return github.list_labels(repo)
    except github.GitHubError as error:
        raise ExecutionError("fork", error.reason, index=index) from None


def _add_confirmed_mirror(
    issues: dict[str, github.Issue], repo: str, upstream_repo: str, effect: _ForkEffect
) -> None:
    if effect.url is None:
        return
    issue = issues.get(effect.url)
    if issue is None or effect.number not in github.mirror_references(issue, upstream_repo):
        issues[effect.url] = _verify_reused_mirror(repo, effect.url, upstream_repo, effect.number)


def _preflight_forks(
    profile: Profile, plan: ApprovedPlan, prepared: list[_Checkpoint], progress: _Progress
) -> None:
    repo = plan.fork_repo
    if repo is None:
        return
    active = [
        (index, item, fork)
        for index, item in enumerate(prepared)
        if (fork := item.cluster.fork) is not None and item.fork is None
    ]
    if not active:
        return
    for index, item, fork in active:
        if item.cluster.upstream_number is None and item.issue is not None:
            _prepare_fork_post(profile, plan.log_path, repo, fork, index, url=item.issue.url)
    numbers = [item.issue.number for _, item, _ in active if item.issue is not None]
    targets = set(numbers)
    try:
        issues = {issue.url: issue for issue in github.list_issues(repo)}
        for effect in progress.fork_effects.values():
            if effect.number in targets:
                _add_confirmed_mirror(issues, repo, plan.upstream_repo, effect)
        matches = github.find_mirrors(tuple(issues.values()), plan.upstream_repo, numbers)
    except github.GitHubError as error:
        raise ExecutionError("fork", error.reason, index=active[0][0]) from None
    earlier_creates: dict[int, str] = {}
    available_labels = None
    for index, item, fork in active:
        if item.issue is None:
            choice = _ForkDecision("pending_upstream_identity")
        else:
            number = item.issue.number
            choice = _choose_fork(prepared, index, matches[number])
            if choice.disposition == "create":
                source_id = earlier_creates.get(number)
                if source_id is not None:
                    choice = _ForkDecision("reuse", source_cluster_id=source_id)
                else:
                    earlier_creates[number] = item.cluster.cluster_id
        if choice.disposition != "reuse" and fork.labels:
            if available_labels is None:
                available_labels = _fork_labels(repo, index)
            _check_labels(fork.labels, available_labels, index)
        prepared[index] = replace(item, fork=choice)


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
    except LogOutputSizeError:
        raise ExecutionError("checkpoint", "log_too_large", index=index) from None
    except InputError, InputReadError:
        raise ExecutionError("checkpoint", "log_unreadable", index=index) from None
    except LogWriteError as error:
        raise ExecutionError(
            "checkpoint", "log_write_failed", index=index, replaced=error.replaced
        ) from None
    if applied.conflicts:
        raise ExecutionError("checkpoint", applied.conflicts[0].reason.value, index=index)
    return bool(applied.unified_diff)


def _fresh_fork_candidates(
    repo: str, upstream: github.Issue, effects: Sequence[_ForkEffect], index: int
) -> list[github.Issue]:
    try:
        issues = {issue.url: issue for issue in github.list_issues(repo)}
        for effect in effects:
            if effect.number == upstream.number:
                # A confirmed issue can lag behind the inventory or lose its reference.
                _add_confirmed_mirror(issues, repo, upstream.repo, effect)
        return github.find_mirrors(tuple(issues.values()), upstream.repo, (upstream.number,))[
            upstream.number
        ]
    except github.GitHubError as error:
        raise ExecutionError("fork", error.reason, index=index) from None


def _execute_fork(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
    outcomes: list[_Outcome],
    index: int,
) -> None:
    item = prepared[index]
    fork, repo, upstream = item.cluster.fork, plan.fork_repo, item.issue
    if fork is None or fork.operation_id in progress.fork_effects:
        return
    if upstream is None or repo is None:
        raise ExecutionError("fork", "unresolved_mirror_target", index=index)
    candidates = _fresh_fork_candidates(
        repo, upstream, tuple(progress.fork_effects.values()), index
    )
    decision = _choose_fork(prepared, index, candidates)
    prepared[index] = replace(item, fork=decision)
    effect = _ForkEffect(decision.disposition, upstream.number, decision.url)
    if decision.disposition == "create":
        if fork.labels:
            _check_labels(fork.labels, _fork_labels(repo, index), index)
        post = _prepare_fork_post(profile, plan.log_path, repo, fork, index, url=upstream.url)
        progress.fork_effects[fork.operation_id] = effect
        _persist(plan, progress, index, reason="fork_intent_not_saved")
        try:
            issue = github.create_issue(post, repo, fork.operation_id)
            _verify_created_mirror(issue, upstream.url)
        except github.GitHubError as error:
            raise ExecutionError("fork", error.reason, index=index) from None
        effect = replace(effect, url=issue.url)
        prepared[index] = replace(item, fork=replace(decision, url=issue.url))
        outcomes[index] = _Outcome("checkpoint", "partially_applied")
    progress.fork_effects[fork.operation_id] = effect
    _persist(plan, progress, index, reason="fork_confirmation_not_saved")


def _execute_checkpoints(
    profile: Profile,
    plan: ApprovedPlan,
    prepared: list[_Checkpoint],
    progress: _Progress,
    already_applied: set[int],
    outcomes: list[_Outcome],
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
        _execute_fork(profile, plan, prepared, progress, outcomes, index)
        applied = index in already_applied or _apply_checkpoint(profile, plan, checkpoint, index)
        progress.checkpoints[index] = "completed"
        _persist(plan, progress, index, reason="completion_not_saved", replaced=applied)
        outcomes[index] = _Outcome("complete", "completed")


def _record_failure(
    prepared: list[_Checkpoint], outcomes: list[_Outcome], failure: ExecutionError
) -> None:
    item = prepared[failure.index]
    partial = (
        failure.replaced
        or item.effect_url is not None
        or (
            item.fork is not None
            and item.fork.disposition == "create"
            and item.fork.url is not None
        )
    )
    outcomes[failure.index] = _Outcome(
        failure.stage, "partially_applied" if partial else "failed", failure.reason
    )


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
        if item.cluster.fork is None:
            result["fork_disposition"] = "skip"
        else:
            result["fork_operation_id"] = item.cluster.fork.operation_id
        if item.fork is not None:
            if item.fork.candidates:
                result["fork_candidates"] = item.fork.candidates
            else:
                result["fork_disposition"] = item.fork.disposition
            if item.fork.url is not None:
                result["fork_url"] = item.fork.url
            if item.fork.source_cluster_id is not None:
                result["fork_source_cluster_id"] = item.fork.source_cluster_id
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
        before = _check_target(profile.log_path, plan.log_path) if prepared else None
        progress = _load_progress(plan)
        if before is not None:
            _prepare_posts(profile, plan, prepared)
            pii_passed = True
            if not write:
                _reconcile_then_preflight(profile, plan, prepared, progress, outcomes, write=False)
                _verify_targets(plan, prepared, progress)
                _preflight_forks(profile, plan, prepared, progress)
                outcomes = [_Outcome("preflight", "planned") for _ in prepared]
            else:
                if not (progress.effects or progress.fork_effects):
                    try:
                        _preflight(profile, plan, prepared, progress, outcomes)
                    except ExecutionError:
                        # The unlocked journal and log reads can straddle another checkpoint.
                        current = _check_target(profile.log_path, plan.log_path)
                        if _log_snapshot(before) == _log_snapshot(current) and (
                            progress == _load_progress(plan)
                        ):
                            raise
                    else:
                        _verify_targets(plan, prepared, progress)
                        _preflight_forks(profile, plan, prepared, progress)
                try:
                    with approval_lock(plan.log_path):
                        outcomes = [_Outcome("pending", "unattempted") for _ in prepared]
                        prepared = [replace(item, issue=None, fork=None) for item in prepared]
                        progress = _load_progress(plan)
                        already_applied = _reconcile_then_preflight(
                            profile, plan, prepared, progress, outcomes, write=True
                        )
                        _verify_targets(plan, prepared, progress)
                        _preflight_forks(profile, plan, prepared, progress)
                        _execute_checkpoints(
                            profile, plan, prepared, progress, already_applied, outcomes
                        )
                except JournalError as error:
                    raise ExecutionError("lock", str(error)) from None
                except OSError:
                    raise ExecutionError("lock", "lock_unavailable") from None
    except ExecutionError as failure:
        if outcomes:
            _record_failure(prepared, outcomes, failure)
        failure.receipt = _receipt(
            prepared,
            outcomes,
            dry_run=not write,
            pii_passed=pii_passed and failure.stage != "pii",
            failure=failure,
        )
        raise
    return _receipt(prepared, outcomes, dry_run=not write, pii_passed=pii_passed)
