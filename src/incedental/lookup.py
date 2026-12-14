"""Bounded, profile-optional issue lookup over a verified read-only snapshot."""

from __future__ import annotations

import base64
import binascii
import json
import sqlite3
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, cast

from incedental.decisions import (
    DecisionError,
    DecisionTimelineEvent,
    evaluate_decision_policy,
    iter_decision_timeline,
    load_decision_page,
)
from incedental.intake import IntakeError, screen_observation
from incedental.intake_db import IntakeDatabaseError, open_readonly_intake_db
from incedental.intake_match import (
    ApplicabilityEvidence,
    IssueCandidate,
    normalize_coordinate,
    normalize_repository,
    normalize_target,
    scope_applies,
)
from incedental.intake_store import (
    IntakeReceipt,
    IntakeStoreError,
    MatchSelection,
    select_match,
)
from incedental.models import ExitCode

MAX_LOOKUP_BYTES = 256 * 1024
LOOKUP_CANDIDATE_SCAN_LIMIT = 32
LOOKUP_PRESENTATION_LIMIT = 5
LOOKUP_SCHEMA_VERSION = 1
MAX_BRIEF_DEPENDENCIES = 32
BRIEF_LIMIT_DEFAULT = 10
BRIEF_LIMIT_MAX = 32
BRIEF_CANDIDATE_PAGE = 32
INSPECTION_LIMIT_DEFAULT = 10
INSPECTION_LIMIT_MAX = 32
SEARCH_QUERY_MAX_BYTES = 1024
CURSOR_VERSION = 1
_ROOT_FIELDS = frozenset(
    {
        "target",
        "operation",
        "diagnostic",
        "issue_ref",
        "dependency_version",
        "dependency_revision",
    }
)
_TARGET_FIELDS = frozenset({"name", "ecosystem"})
_DIAGNOSTIC_FIELDS = frozenset({"component", "condition", "code"})
_REFERENCE_FIELDS = frozenset({"repository", "number"})
_BRIEF_ROOT_FIELDS = frozenset({"project", "dependencies"})
_PROJECT_FIELDS = frozenset({"name", "repository", "revision"})
_DEPENDENCY_FIELDS = frozenset({"target", "dependency_version", "dependency_revision"})
_OPTIONAL_STRINGS = ("operation", "dependency_version", "dependency_revision")


class _Object(dict[str, object]):
    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: list[str] = []
        for key, value in pairs:
            if key in self and key not in duplicates:
                duplicates.append(key)
            self[key] = value
        self.duplicates = tuple(duplicates)


class LookupError(Exception):
    """A safe lookup input or output failure."""

    def __init__(
        self,
        code: str,
        *,
        field: str | None = None,
        rule: str | None = None,
        exit_code: int = ExitCode.VALIDATION,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.field = field
        self.rule = rule
        self.exit_code = exit_code

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {"code": self.code}
        if self.field is not None:
            result["field"] = self.field
        if self.rule is not None:
            result["rule"] = self.rule
        return result

    def output(self) -> bytes:
        return (
            json.dumps(self.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n"
        ).encode()


@dataclass(frozen=True, slots=True)
class LookupRequest:
    """Strictly validated dependency evidence for one local lookup."""

    values: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class BriefingDependency:
    """One normalized declared dependency tuple supplied by the caller."""

    target_name: str
    target_ecosystem: str | None
    dependency_version: str | None
    dependency_revision: str | None

    def sort_key(self) -> tuple[str, str, str, str]:
        return (
            self.target_name,
            self.target_ecosystem or "",
            self.dependency_version or "",
            self.dependency_revision or "",
        )


@dataclass(frozen=True, slots=True)
class BriefingRequest:
    """One project context and its bounded declared dependency tuples."""

    project: Mapping[str, object]
    dependencies: tuple[BriefingDependency, ...]

    def as_dict(self) -> dict[str, object]:
        dependencies: list[dict[str, object]] = []
        for dependency in self.dependencies:
            target: dict[str, object] = {"name": dependency.target_name}
            if dependency.target_ecosystem is not None:
                target["ecosystem"] = dependency.target_ecosystem
            item: dict[str, object] = {"target": target}
            for key, value in (
                ("dependency_version", dependency.dependency_version),
                ("dependency_revision", dependency.dependency_revision),
            ):
                if value is not None:
                    item[key] = value
            dependencies.append(item)
        return {"project": dict(self.project), "dependencies": dependencies}


@dataclass(frozen=True, slots=True)
class BriefingItem:
    """One issue whose live sourced policy applies to a declared dependency."""

    issue_id: str
    target_name: str
    target_ecosystem: str | None
    dependency_version: str | None
    dependency_revision: str | None
    policy: Mapping[str, object]

    def as_dict(self) -> dict[str, object]:
        target: dict[str, object] = {"name": self.target_name}
        if self.target_ecosystem is not None:
            target["ecosystem"] = self.target_ecosystem
        applicability = {
            key: value
            for key, value in (
                ("dependency_version", self.dependency_version),
                ("dependency_revision", self.dependency_revision),
            )
            if value is not None
        }
        result: dict[str, object] = {
            "issue_id": self.issue_id,
            "target": target,
            "policy": dict(self.policy),
        }
        if applicability:
            result["applicability"] = applicability
        return result


@dataclass(frozen=True, slots=True)
class BriefingResult:
    """One bounded briefing document shared by JSON and human rendering."""

    project: Mapping[str, object]
    items: tuple[BriefingItem, ...]
    has_more: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": LOOKUP_SCHEMA_VERSION,
            "status": "ok",
            "project": dict(self.project),
            "items": [item.as_dict() for item in self.items],
            "has_more": self.has_more,
        }


@dataclass(frozen=True, slots=True)
class LookupResult:
    """One typed result shared by JSON and human rendering."""

    status: str
    issue_id: str | None = None
    match_evidence: tuple[str, ...] = ()
    candidates: tuple[Mapping[str, object], ...] = ()
    has_more: bool = False
    reason_code: str | None = None
    policy: Mapping[str, object] | None = None

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "schema_version": LOOKUP_SCHEMA_VERSION,
            "status": self.status,
        }
        if self.status == "match":
            result.update(
                issue_id=self.issue_id,
                match_evidence=list(self.match_evidence),
                next_action="inspect_issue",
            )
            if self.policy is not None:
                result["policy"] = self.policy
        elif self.status == "candidates":
            result.update(candidates=list(self.candidates), has_more=self.has_more)
        elif self.status == "unavailable":
            result.update(
                reason_code=self.reason_code or "database_unavailable",
                message="lookup unavailable; continue local diagnosis",
            )
        return result


@dataclass(frozen=True, slots=True)
class InspectionResult:
    """One safe list, search, or show document shared by both renderers."""

    document: Mapping[str, object]

    def as_dict(self) -> dict[str, object]:
        return dict(self.document)


def _fail(code: str, field: str, rule: str | None = None) -> NoReturn:
    raise LookupError(code, field=field, rule=rule)


def _read_bounded(path: str | None) -> bytes:
    try:
        if path is None or path == "-":
            return sys.stdin.buffer.read(MAX_LOOKUP_BYTES + 1)
        with Path(path).open("rb") as handle:
            return handle.read(MAX_LOOKUP_BYTES + 1)
    except (OSError, RuntimeError, ValueError) as error:
        raise LookupError("input_unavailable", field="input", exit_code=ExitCode.RUNTIME) from error


def _reject_constant(_name: str) -> NoReturn:
    _fail("invalid_input", "root", "finite_json")


def _string(value: object, field: str) -> str:
    if not isinstance(value, str):
        _fail("invalid_type", field, "string")
    if not value.strip():
        _fail("invalid_value", field, "nonempty_string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _fail("invalid_unicode", field, "unicode_scalar")
    return value


def _object(value: object, field: str, allowed: frozenset[str]) -> _Object:
    if not isinstance(value, _Object):
        _fail("invalid_type", field, "object")
    if value.duplicates:
        _fail("duplicate_field", f"{field}.{value.duplicates[0]}")
    for key in value:
        if key not in allowed:
            _fail("unknown_field", f"{field}.{key}")
    return value


def _validate_document(document: object) -> Mapping[str, object]:
    root = _object(document, "root", _ROOT_FIELDS)
    if "target" not in root:
        _fail("missing_field", "target")
    target = _object(root["target"], "target", _TARGET_FIELDS)
    if "name" not in target:
        _fail("missing_field", "target.name")
    _string(target["name"], "target.name")
    if "ecosystem" in target:
        _string(target["ecosystem"], "target.ecosystem")
    for field in _OPTIONAL_STRINGS:
        if field in root:
            _string(root[field], field)

    diagnostic: _Object | None = None
    if "diagnostic" in root:
        diagnostic = _object(root["diagnostic"], "diagnostic", _DIAGNOSTIC_FIELDS)
        for field, value in diagnostic.items():
            _string(value, f"diagnostic.{field}")
        component_present = "component" in diagnostic
        condition_present = "condition" in diagnostic
        if component_present != condition_present:
            _fail("invalid_value", "diagnostic", "component_and_condition_together")

    if "issue_ref" in root:
        reference = _object(root["issue_ref"], "issue_ref", _REFERENCE_FIELDS)
        for field in ("repository", "number"):
            if field not in reference:
                _fail("missing_field", f"issue_ref.{field}")
        _string(reference["repository"], "issue_ref.repository")
        number = reference["number"]
        if type(number) is not int or not 1 <= number <= 9223372036854775807:
            _fail("invalid_value", "issue_ref.number", "integer_1_to_9223372036854775807")

    concrete_clue = (
        "operation" in root
        or "issue_ref" in root
        or (diagnostic is not None and "code" in diagnostic)
        or (diagnostic is not None and "component" in diagnostic and "condition" in diagnostic)
    )
    if not concrete_clue:
        _fail("missing_field", "clue", "operation_issue_ref_code_or_diagnostic_pair")
    return dict(root)


def read_lookup_request(path: str | None) -> LookupRequest:
    """Read one bounded, duplicate-aware UTF-8 lookup request."""
    raw = _read_bounded(path)
    if len(raw) > MAX_LOOKUP_BYTES:
        raise LookupError("input_too_large", field="root")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise LookupError("invalid_utf8", field="root") from error
    try:
        document = json.loads(text, object_pairs_hook=_Object, parse_constant=_reject_constant)
    except LookupError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as error:
        raise LookupError("invalid_input", field="root") from error
    return LookupRequest(_validate_document(document))


def _validate_briefing_document(document: object) -> BriefingRequest:
    root = _object(document, "root", _BRIEF_ROOT_FIELDS)
    for field in ("project", "dependencies"):
        if field not in root:
            _fail("missing_field", field)

    project_input = _object(root["project"], "project", _PROJECT_FIELDS)
    if "name" not in project_input and "repository" not in project_input:
        _fail("missing_field", "project", "name_or_repository")
    project: dict[str, object] = {}
    repository = None
    if "repository" in project_input:
        repository_text = _string(project_input["repository"], "project.repository")
        repository = normalize_repository(repository_text)
        if repository is None:
            _fail("invalid_value", "project.repository", "github_owner_repository")
        project["repository"] = repository
    elif "name" in project_input:
        project["name"] = _string(project_input["name"], "project.name")
    if "revision" in project_input:
        project["revision"] = _string(project_input["revision"], "project.revision")

    dependencies_input = root["dependencies"]
    if (
        not isinstance(dependencies_input, list)
        or not 1 <= len(dependencies_input) <= MAX_BRIEF_DEPENDENCIES
    ):
        _fail("invalid_value", "dependencies", "one_to_32_dependencies")
    dependencies: list[BriefingDependency] = []
    seen: set[tuple[str, str | None, str | None, str | None]] = set()
    for index, dependency_value in enumerate(dependencies_input):
        field = f"dependencies[{index}]"
        dependency = _object(dependency_value, field, _DEPENDENCY_FIELDS)
        if "target" not in dependency:
            _fail("missing_field", f"{field}.target")
        target = _object(dependency["target"], f"{field}.target", _TARGET_FIELDS)
        if "name" not in target:
            _fail("missing_field", f"{field}.target.name")
        target_name = _string(target["name"], f"{field}.target.name")
        target_ecosystem = (
            _string(target["ecosystem"], f"{field}.target.ecosystem")
            if "ecosystem" in target
            else None
        )
        normalized_name, normalized_ecosystem = normalize_target(target_name, target_ecosystem)
        if normalized_name is None:
            _fail("invalid_value", f"{field}.target.name", "normalized_target")
        version = (
            _string(dependency["dependency_version"], f"{field}.dependency_version")
            if "dependency_version" in dependency
            else None
        )
        revision = (
            _string(dependency["dependency_revision"], f"{field}.dependency_revision")
            if "dependency_revision" in dependency
            else None
        )
        key = (normalized_name, normalized_ecosystem, version, revision)
        if key in seen:
            raise LookupError("duplicate_dependency", field=field)
        seen.add(key)
        dependencies.append(BriefingDependency(*key))
    dependencies.sort(key=BriefingDependency.sort_key)
    return BriefingRequest(project, tuple(dependencies))


def read_briefing_request(path: str | None) -> BriefingRequest:
    """Read one bounded project/dependency briefing request."""
    raw = _read_bounded(path)
    if len(raw) > MAX_LOOKUP_BYTES:
        raise LookupError("input_too_large", field="root")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise LookupError("invalid_utf8", field="root") from error
    try:
        document = json.loads(text, object_pairs_hook=_Object, parse_constant=_reject_constant)
    except LookupError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as error:
        raise LookupError("invalid_input", field="root") from error
    return _validate_briefing_document(document)


def _brief_applicability(
    connection: sqlite3.Connection, issue_id: str
) -> tuple[ApplicabilityEvidence, ...]:
    if "issue_applicability" not in getattr(connection, "schema_tables", frozenset()):
        return ()
    return tuple(
        ApplicabilityEvidence(
            str(row[0]),
            None if row[1] is None else str(row[1]),
            None if row[2] is None else str(row[2]),
            bool(row[3]),
        )
        for row in connection.execute(
            "SELECT id, dependency_version, dependency_revision, version_independent "
            "FROM issue_applicability WHERE issue_id=? ORDER BY id",
            (issue_id,),
        )
    )


def _brief_candidates(
    connection: sqlite3.Connection,
    dependency: BriefingDependency,
) -> Iterator[Sequence[object]]:
    after = ""
    while True:
        if dependency.target_ecosystem is None:
            page = connection.execute(
                "SELECT issue_id, target_name, target_ecosystem, dependency_version, "
                "dependency_revision FROM issues WHERE lower(target_name)=lower(?) "
                "AND target_ecosystem IS NULL AND issue_id>? ORDER BY issue_id LIMIT ?",
                (dependency.target_name, after, BRIEF_CANDIDATE_PAGE),
            ).fetchall()
        else:
            page = connection.execute(
                "SELECT issue_id, target_name, target_ecosystem, dependency_version, "
                "dependency_revision FROM issues WHERE lower(target_name)=lower(?) "
                "AND lower(target_ecosystem)=lower(?) AND issue_id>? "
                "ORDER BY issue_id LIMIT ?",
                (
                    dependency.target_name,
                    dependency.target_ecosystem,
                    after,
                    BRIEF_CANDIDATE_PAGE,
                ),
            ).fetchall()
        yield from page
        if len(page) < BRIEF_CANDIDATE_PAGE:
            return
        after = str(page[-1][0])


def brief_issues(
    request: BriefingRequest,
    db_path: Path | None,
    *,
    limit: int = BRIEF_LIMIT_DEFAULT,
    profile_patterns: Sequence[str] = (),
) -> BriefingResult:
    """Return live sourced guidance for declared dependencies without recording history."""
    if type(limit) is not int or not 1 <= limit <= BRIEF_LIMIT_MAX:
        _fail("invalid_value", "limit", "integer_1_to_32")
    try:
        screen_observation(request.as_dict(), profile_patterns)
    except IntakeError as error:
        raise LookupError(error.code, field=error.field, rule=error.rule) from error

    def collect(connection: sqlite3.Connection) -> BriefingResult:
        selected: dict[str, BriefingItem] = {}
        for dependency in request.dependencies:
            for row in _brief_candidates(connection, dependency):
                issue_id = str(row[0])
                if issue_id in selected:
                    continue
                issue_version = None if row[3] is None else str(row[3])
                issue_revision = None if row[4] is None else str(row[4])
                if not _lookup_scope_applies(
                    supplied_version=dependency.dependency_version,
                    supplied_revision=dependency.dependency_revision,
                    issue_version=issue_version,
                    issue_revision=issue_revision,
                    applicability=_brief_applicability(connection, issue_id),
                ):
                    continue
                try:
                    policy = evaluate_decision_policy(
                        iter_decision_timeline(connection, issue_id),
                        supplied_version=dependency.dependency_version,
                        supplied_revision=dependency.dependency_revision,
                        profile_patterns=profile_patterns,
                    )
                except DecisionError as error:
                    raise LookupError(
                        error.code,
                        field=error.field,
                        rule=error.rule,
                        exit_code=error.exit_code,
                    ) from error
                if not policy.applicable or policy.state in {"none", "lead"}:
                    continue
                selected[issue_id] = BriefingItem(
                    issue_id,
                    str(row[1]),
                    None if row[2] is None else str(row[2]),
                    dependency.dependency_version,
                    dependency.dependency_revision,
                    policy.as_dict(),
                )
                if len(selected) > limit:
                    break
            if len(selected) > limit:
                break
        ordered = sorted(
            selected.values(),
            key=lambda item: (
                item.target_name.casefold(),
                (item.target_ecosystem or "").casefold(),
                item.issue_id,
            ),
        )
        result = BriefingResult(
            request.project,
            tuple(ordered[:limit]),
            len(ordered) > limit,
        )
        try:
            screen_observation(result.as_dict(), profile_patterns)
        except IntakeError as error:
            raise LookupError(
                "output_screening_failed",
                field="result",
                rule=error.rule,
                exit_code=ExitCode.RUNTIME,
            ) from error
        return result

    return _with_readonly_store(db_path, collect)


def _candidate_output(
    candidate: IssueCandidate,
    issue: Mapping[str, object],
    request: Mapping[str, object],
) -> Mapping[str, object]:
    diagnostic = request.get("diagnostic")
    diagnostic_map = diagnostic if isinstance(diagnostic, Mapping) else {}
    target = request.get("target")
    target_map = target if isinstance(target, Mapping) else {}
    ecosystem = target_map.get("ecosystem")
    if ecosystem is None and candidate.referenced:
        ecosystem = issue.get("target_ecosystem")
    supplied_target = normalize_target(target_map.get("name"), ecosystem)
    stored_target = normalize_target(issue.get("target_name"), issue.get("target_ecosystem"))
    values = (
        (
            "target",
            supplied_target if supplied_target[0] else None,
            stored_target if stored_target[0] else None,
        ),
        (
            "operation",
            normalize_coordinate(request.get("operation")),
            normalize_coordinate(issue.get("operation")),
        ),
        (
            "diagnostic.component",
            normalize_coordinate(diagnostic_map.get("component")),
            normalize_coordinate(issue.get("diagnostic_component")),
        ),
        (
            "diagnostic.condition",
            normalize_coordinate(diagnostic_map.get("condition")),
            normalize_coordinate(issue.get("diagnostic_condition")),
        ),
        (
            "dependency_version",
            normalize_coordinate(request.get("dependency_version")),
            normalize_coordinate(issue.get("dependency_version")),
        ),
        (
            "dependency_revision",
            normalize_coordinate(request.get("dependency_revision")),
            normalize_coordinate(issue.get("dependency_revision")),
        ),
    )
    matched: list[str] = []
    mismatched: list[str] = []
    missing: list[str] = []
    for field, supplied, stored in values:
        if supplied is None or stored is None:
            missing.append(field)
        elif supplied == stored:
            matched.append(field)
        else:
            mismatched.append(field)
    coordinates = {
        key: value
        for key, value in {
            "dependency_version": issue.get("dependency_version"),
            "dependency_revision": issue.get("dependency_revision"),
        }.items()
        if isinstance(value, str)
    }
    result: dict[str, object] = {
        "issue_id": candidate.issue_id,
        "reason_codes": list(candidate.reason_codes),
        "matched": matched,
        "mismatched": mismatched,
        "missing": missing,
    }
    if coordinates:
        result["coordinates"] = coordinates
    return result


def _selection_result(selection: MatchSelection, request: LookupRequest) -> LookupResult:
    decision = selection.decision
    if decision.issue_id is not None and not selection.has_more:
        diagnostic = request.values.get("diagnostic")
        diagnostic_map = diagnostic if isinstance(diagnostic, Mapping) else {}
        evidence = ["target"]
        if request.values.get("operation") is not None:
            evidence.append("operation")
        if diagnostic_map.get("component") is not None:
            evidence.extend(("diagnostic.component", "diagnostic.condition"))
        if request.values.get("dependency_version") is not None:
            evidence.append("dependency_version")
        if request.values.get("dependency_revision") is not None:
            evidence.append("dependency_revision")
        return LookupResult(
            "match",
            issue_id=decision.issue_id,
            match_evidence=tuple(evidence),
        )
    if decision.candidates or selection.has_more:
        candidates = tuple(
            _candidate_output(candidate, selection.issues[candidate.issue_id], request.values)
            for candidate in decision.candidates[:LOOKUP_PRESENTATION_LIMIT]
            if candidate.issue_id in selection.issues
        )
        return LookupResult(
            "candidates",
            candidates=candidates,
            has_more=selection.has_more or len(decision.candidates) > LOOKUP_PRESENTATION_LIMIT,
        )
    return LookupResult("no_match")


def _lookup_scope_applies(
    *,
    supplied_version: str | None,
    supplied_revision: str | None,
    issue_version: str | None,
    issue_revision: str | None,
    applicability: Sequence[ApplicabilityEvidence],
) -> bool:
    alternatives = (
        ApplicabilityEvidence("issue_coordinates", issue_version, issue_revision, False),
        *applicability,
    )
    return any(
        scope_applies(
            supplied_version=supplied_version,
            supplied_revision=supplied_revision,
            covered_version=evidence.dependency_version,
            covered_revision=evidence.dependency_revision,
            version_independent=evidence.version_independent,
        )
        for evidence in alternatives
    )


def check_issue(
    request: LookupRequest,
    db_path: Path | None,
    *,
    profile_patterns: Sequence[str] = (),
) -> LookupResult:
    """Check bounded evidence without creating an occurrence or changing the store."""
    try:
        screen_observation(request.values, profile_patterns)
    except IntakeError as error:
        raise LookupError(error.code, field=error.field, rule=error.rule) from error
    connection = open_readonly_intake_db(db_path)
    try:
        selection = select_match(
            connection,
            request.values,
            candidate_limit=LOOKUP_CANDIDATE_SCAN_LIMIT,
            applicability_predicate=_lookup_scope_applies,
        )
        result = _selection_result(selection, request)
        if result.status == "match" and result.issue_id is not None:
            try:
                policy = evaluate_decision_policy(
                    iter_decision_timeline(connection, result.issue_id),
                    supplied_version=(
                        str(request.values["dependency_version"])
                        if isinstance(request.values.get("dependency_version"), str)
                        else None
                    ),
                    supplied_revision=(
                        str(request.values["dependency_revision"])
                        if isinstance(request.values.get("dependency_revision"), str)
                        else None
                    ),
                    profile_patterns=profile_patterns,
                )
            except DecisionError as error:
                raise LookupError(
                    error.code,
                    field=error.field,
                    rule=error.rule,
                    exit_code=error.exit_code,
                ) from error
            if policy.state != "none":
                result = LookupResult(
                    result.status,
                    issue_id=result.issue_id,
                    match_evidence=result.match_evidence,
                    policy=policy.as_dict(),
                )
        try:
            screen_observation(result.as_dict(), profile_patterns)
        except IntakeError as error:
            raise LookupError(
                "output_screening_failed",
                field="result",
                exit_code=ExitCode.RUNTIME,
            ) from error
        return result
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        connection.close()


def unavailable_result(error: IntakeDatabaseError | sqlite3.Error) -> LookupResult:
    """Map storage failures to one safe visible result without exposing SQLite text."""
    reason = error.reason if isinstance(error, IntakeDatabaseError) else "database_unavailable"
    safe = {
        "database_unavailable",
        "database_parent_unavailable",
        "database_parent_unsafe",
        "database_metadata_unsafe",
        "unsupported_journal_format",
        "readonly_barrier_unavailable",
        "database_identity_changed",
        "unsupported_schema",
    }
    return LookupResult(
        "unavailable", reason_code=reason if reason in safe else "database_unavailable"
    )


def _inspection_limit(value: int, field: str = "limit") -> int:
    if type(value) is not int or not 1 <= value <= INSPECTION_LIMIT_MAX:
        _fail("invalid_value", field, "integer_1_to_32")
    return value


def _inspection_text(value: str | None, field: str, *, maximum: int | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_value", field, "nonempty_string")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError:
        _fail("invalid_unicode", field, "unicode_scalar")
    if maximum is not None and len(encoded) > maximum:
        _fail("invalid_value", field, f"utf8_bytes_at_most_{maximum}")
    return value


def _resource(value: str, *, allow_all: bool = False) -> str:
    allowed = {"issues", "observations"}
    if allow_all:
        allowed.add("all")
    if value not in allowed:
        _fail(
            "invalid_value",
            "resource",
            "issues_or_observations" if not allow_all else "all_issues_or_observations",
        )
    return value


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _project_clause(
    project: str | None,
    *,
    observation_alias: str,
) -> tuple[str, list[object]]:
    if project is None:
        return "", []
    selected = _inspection_text(project, "project")
    repository = normalize_repository(selected)
    if repository is not None:
        return f" AND {observation_alias}.project_repository = ?", [repository]
    return (
        f" AND {observation_alias}.project_name = ? "
        f"AND {observation_alias}.project_repository IS NULL",
        [selected],
    )


def _target_clause(connection: sqlite3.Connection, target: str | None, *, alias: str) -> str:
    if target is None:
        return ""
    selected = _inspection_text(target, "target")

    def target_matches(name: object, ecosystem: object) -> bool:
        return name is not None and normalize_target(name, ecosystem) == normalize_target(
            selected, ecosystem
        )

    connection.create_function("target_matches", 2, target_matches, deterministic=True)
    return f" AND target_matches({alias}.target_name, {alias}.target_ecosystem)"


def _issue_projection(row: Sequence[object]) -> dict[str, object]:
    target: dict[str, object] = {"name": str(row[1])}
    result: dict[str, object] = {
        "type": "issue",
        "issue_id": str(row[0]),
        "target": target,
    }
    if row[2] is not None:
        target["ecosystem"] = str(row[2])
    coordinates = {
        key: str(value)
        for key, value in (("dependency_version", row[3]), ("dependency_revision", row[4]))
        if value is not None
    }
    if coordinates:
        result["coordinates"] = coordinates
    return result


def _observation_projection(row: Sequence[object]) -> dict[str, object]:
    target: dict[str, object] | None = None
    if row[2] is not None:
        target = {"name": str(row[2])}
        if row[3] is not None:
            target["ecosystem"] = str(row[3])
    result: dict[str, object] = {
        "type": "observation",
        "observation_id": str(row[0]),
        "status": "confirmed" if row[1] is not None else "pending",
        "target": target,
    }
    if row[1] is not None:
        result["issue_id"] = str(row[1])
    project = {
        key: str(value)
        for key, value in (("name", row[4]), ("repository", row[5]), ("revision", row[6]))
        if value is not None
    }
    if project:
        result["project"] = project
    return result


def _screen_inspection(
    document: Mapping[str, object], profile_patterns: Sequence[str]
) -> InspectionResult:
    try:
        screen_observation(document, profile_patterns)
    except IntakeError as error:
        raise LookupError(
            "output_screening_failed",
            field="result",
            rule=error.rule,
            exit_code=ExitCode.RUNTIME,
        ) from error
    return InspectionResult(document)


def _collection_query(
    connection: sqlite3.Connection,
    *,
    resource: str,
    project: str | None,
    target: str | None,
    limit: int,
    query: str | None,
) -> tuple[list[dict[str, object]], bool]:
    search = None if query is None else f"%{_escape_like(query)}%"
    if resource == "issues":
        sql = (
            "SELECT i.issue_id, i.target_name, i.target_ecosystem, "
            "i.dependency_version, i.dependency_revision FROM issues i WHERE 1=1"
        )
        params: list[object] = []
        sql += _target_clause(connection, target, alias="i")
        if project is not None:
            selected_project = _inspection_text(project, "project")
            repository = normalize_repository(selected_project)
            if repository is not None:
                sql += (
                    " AND EXISTS (SELECT 1 FROM observations o "
                    "WHERE o.issue_id = i.issue_id AND o.project_repository = ?)"
                )
                params.append(repository)
            else:
                sql += (
                    " AND EXISTS (SELECT 1 FROM observations o "
                    "WHERE o.issue_id = i.issue_id AND o.project_name = ? "
                    "AND o.project_repository IS NULL)"
                )
                params.append(selected_project)
        if search is not None:
            sql += (
                " AND (i.issue_id LIKE ? ESCAPE '\\' OR i.target_name LIKE ? ESCAPE '\\' "
                "OR coalesce(i.target_ecosystem, '') LIKE ? ESCAPE '\\')"
            )
            params.extend((search, search, search))
        rows = connection.execute(
            sql + " ORDER BY i.issue_id LIMIT ?", (*params, limit + 1)
        ).fetchall()
        selected = [_issue_projection(row) for row in rows[:limit]]
    else:
        sql = (
            "SELECT o.observation_id, o.issue_id, o.target_name, o.target_ecosystem, "
            "o.project_name, o.project_repository, o.project_revision "
            "FROM observations o WHERE 1=1"
        )
        params = []
        sql += _target_clause(connection, target, alias="o")
        project_sql, project_params = _project_clause(project, observation_alias="o")
        sql += project_sql
        params.extend(project_params)
        if search is not None:
            sql += (
                " AND (o.observation_id LIKE ? ESCAPE '\\' OR o.target_name LIKE ? ESCAPE '\\' "
                "OR coalesce(o.target_ecosystem, '') LIKE ? ESCAPE '\\')"
            )
            params.extend((search, search, search))
        rows = connection.execute(
            sql + " ORDER BY o.observation_id LIMIT ?", (*params, limit + 1)
        ).fetchall()
        selected = [_observation_projection(row) for row in rows[:limit]]
    return selected, len(rows) > limit


def _with_readonly_store[T](
    db_path: Path | None,
    operation: Callable[[sqlite3.Connection], T],
) -> T:
    connection = open_readonly_intake_db(db_path)
    try:
        return operation(connection)
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        connection.close()


def list_records(
    db_path: Path | None,
    *,
    resource: str,
    project: str | None = None,
    target: str | None = None,
    limit: int = INSPECTION_LIMIT_DEFAULT,
    profile_patterns: Sequence[str] = (),
) -> InspectionResult:
    """List one bounded resource in deterministic stable-ID order."""
    selected_resource = _resource(resource)
    selected_limit = _inspection_limit(limit)

    def collect(connection: sqlite3.Connection) -> InspectionResult:
        records, has_more = _collection_query(
            connection,
            resource=selected_resource,
            project=project,
            target=target,
            limit=selected_limit,
            query=None,
        )
        return _screen_inspection(
            {
                "schema_version": LOOKUP_SCHEMA_VERSION,
                "status": "ok",
                "resource": selected_resource,
                "records": records,
                "has_more": has_more,
            },
            profile_patterns,
        )

    return _with_readonly_store(db_path, collect)


def search_records(
    db_path: Path | None,
    *,
    query: str,
    resource: str = "all",
    project: str | None = None,
    target: str | None = None,
    limit: int = INSPECTION_LIMIT_DEFAULT,
    profile_patterns: Sequence[str] = (),
) -> InspectionResult:
    """Search only displayed IDs and screened target coordinates using literal LIKE."""
    selected_query = _inspection_text(query, "query", maximum=SEARCH_QUERY_MAX_BYTES)
    selected_resource = _resource(resource, allow_all=True)
    selected_limit = _inspection_limit(limit)

    def collect(connection: sqlite3.Connection) -> InspectionResult:
        resources = (
            ("issues", "observations") if selected_resource == "all" else (selected_resource,)
        )
        records: list[dict[str, object]] = []
        has_more = False
        for item in resources:
            # A full page still probes the next resource with LIMIT 1.
            available = selected_limit - len(records)
            found, more = _collection_query(
                connection,
                resource=item,
                project=project,
                target=target,
                limit=available,
                query=selected_query,
            )
            records.extend(found)
            if more:
                has_more = True
                break
        records.sort(
            key=lambda item: (
                str(item["type"]),
                str(item.get("issue_id") or item.get("observation_id")),
            )
        )
        return _screen_inspection(
            {
                "schema_version": LOOKUP_SCHEMA_VERSION,
                "status": "ok",
                "resource": selected_resource,
                "query": selected_query,
                "records": records,
                "has_more": has_more,
            },
            profile_patterns,
        )

    return _with_readonly_store(db_path, collect)


def _encode_cursor(issue_id: str, generation: int, after: tuple[str, str, str]) -> str:
    raw = json.dumps(
        {
            "version": CURSOR_VERSION,
            "issue_id": issue_id,
            "generation": generation,
            "after": list(after),
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode_cursor(value: str, issue_id: str) -> tuple[int, tuple[str, str, str]]:
    try:
        encoded = _inspection_text(value, "decision_after", maximum=2048).encode("ascii")
        raw = base64.b64decode(encoded + b"=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        document = json.loads(raw)
    except (
        UnicodeEncodeError,
        UnicodeDecodeError,
        binascii.Error,
        json.JSONDecodeError,
        ValueError,
    ) as error:
        raise LookupError("invalid_cursor", field="decision_after") from error
    if (
        not isinstance(document, dict)
        or set(document) != {"version", "issue_id", "generation", "after"}
        or document.get("version") != CURSOR_VERSION
        or document.get("issue_id") != issue_id
        or type(document.get("generation")) is not int
        or int(document["generation"]) < 0
        or not isinstance(document.get("after"), list)
        or len(document["after"]) != 3
        or not all(isinstance(item, str) and item for item in document["after"])
    ):
        raise LookupError("invalid_cursor", field="decision_after")
    after = cast(list[str], document["after"])
    return int(document["generation"]), (after[0], after[1], after[2])


def _timeline_event(event: DecisionTimelineEvent) -> dict[str, object]:
    result: dict[str, object] = {
        "decision_id": event.decision_id,
        "source_ref": event.source_ref,
        "decision_date": event.decision_date,
        "recorded_at": event.recorded_at,
        "append_sequence": event.append_sequence,
        "attribution": event.attribution,
        "authoritative": event.authoritative,
        "disposition": event.disposition,
        "rationale": event.rationale,
        "applicability": [
            {
                "dependency_version": scope.dependency_version,
                "dependency_revision": scope.dependency_revision,
                "version_independent": scope.version_independent,
                "live": scope.live,
            }
            for scope in event.scopes
        ],
    }
    for key, value in (
        ("excerpt", event.excerpt),
        ("fixed_version", event.fixed_version),
        ("fixed_revision", event.fixed_revision),
        ("fixed_source", event.fixed_source),
        ("change_kind", event.change_kind),
        ("guidance", event.guidance),
    ):
        if value is not None:
            result[key] = value
    if event.prior_decision_ids:
        result["prior_decision_ids"] = list(event.prior_decision_ids)
    if event.guidance_scope is not None:
        result["guidance_scope"] = {
            "dependency_version": event.guidance_scope.dependency_version,
            "dependency_revision": event.guidance_scope.dependency_revision,
            "version_independent": event.guidance_scope.version_independent,
            "live": event.guidance_scope.live,
        }
    return result


def _decision_page(
    connection: sqlite3.Connection,
    issue_id: str,
    *,
    limit: int,
    cursor: str | None,
) -> tuple[list[dict[str, object]], str | None]:
    if "upstream_decisions" not in getattr(connection, "schema_tables", frozenset()):
        if cursor is not None:
            raise LookupError("invalid_cursor", field="decision_after")
        return [], None
    maximum = connection.execute(
        "SELECT coalesce(max(append_sequence), 0) FROM upstream_decisions WHERE issue_id=?",
        (issue_id,),
    ).fetchone()
    current_generation = int(maximum[0])
    if cursor is None:
        generation = current_generation
        after: tuple[str, str, str] | None = None
    else:
        generation, after = _decode_cursor(cursor, issue_id)
        if generation > current_generation:
            raise LookupError("invalid_cursor", field="decision_after")
    eligible: list[DecisionTimelineEvent] = []
    scan_after: tuple[str, ...] | None = after
    while len(eligible) <= limit:
        page = load_decision_page(connection, issue_id, after=scan_after, limit=32)
        eligible.extend(event for event in page.events if event.append_sequence <= generation)
        if page.next_cursor is None:
            break
        scan_after = page.next_cursor
    selected = eligible[:limit]
    next_cursor = None
    if len(eligible) > limit and selected:
        last = selected[-1]
        next_cursor = _encode_cursor(
            issue_id,
            generation,
            (last.decision_date, last.recorded_at, last.decision_id),
        )
    return [_timeline_event(event) for event in selected], next_cursor


def _issue_detail(
    connection: sqlite3.Connection,
    row: Sequence[object],
    *,
    decision_limit: int,
    decision_after: str | None,
) -> dict[str, object]:
    result = _issue_projection(row)
    issue_id = str(row[0])
    tables: frozenset[str] = getattr(connection, "schema_tables", frozenset())
    if "issue_links" in tables:
        result["links"] = [
            {"repository": str(link[0]), "issue_number": int(link[1])}
            for link in connection.execute(
                "SELECT repository, issue_number FROM issue_links WHERE issue_id=? "
                "ORDER BY repository, issue_number",
                (issue_id,),
            )
        ]
        result["applicability"] = [
            {
                "id": str(scope[0]),
                "dependency_version": None if scope[1] is None else str(scope[1]),
                "dependency_revision": None if scope[2] is None else str(scope[2]),
                "version_independent": bool(scope[3]),
            }
            for scope in connection.execute(
                "SELECT id, dependency_version, dependency_revision, version_independent "
                "FROM issue_applicability WHERE issue_id=? ORDER BY id",
                (issue_id,),
            )
        ]
        result["guidance"] = [
            {"disposition": str(item[0]), "text": str(item[1]), "applicability_id": str(item[2])}
            for item in connection.execute(
                "SELECT disposition, guidance_text, applicability_id FROM issue_guidance "
                "WHERE issue_id=? ORDER BY applicability_id",
                (issue_id,),
            )
        ]
    decisions, next_cursor = _decision_page(
        connection,
        issue_id,
        limit=decision_limit,
        cursor=decision_after,
    )
    result["decisions"] = decisions
    if next_cursor is not None:
        result["next_cursor"] = next_cursor
    policy = evaluate_decision_policy(
        iter_decision_timeline(connection, issue_id),
        supplied_version=None if row[3] is None else str(row[3]),
        supplied_revision=None if row[4] is None else str(row[4]),
    )
    result["current_policy"] = None if policy.state == "none" else policy.as_dict()
    return result


def _observation_detail(connection: sqlite3.Connection, row: Sequence[object]) -> dict[str, object]:
    result = _observation_projection((row[0], row[1], row[3], row[4], row[5], row[6], row[7]))
    try:
        accepted = IntakeReceipt.from_bytes(bytes(cast(bytes, row[2])))
    except IntakeStoreError as error:
        raise LookupError(
            "invalid_receipt", field="accepted_result", exit_code=ExitCode.RUNTIME
        ) from error
    result["accepted_result"] = accepted.as_dict()
    issue_id = None if row[1] is None else str(row[1])
    if issue_id is None:
        result["current_policy"] = None
    else:
        policy = evaluate_decision_policy(
            iter_decision_timeline(connection, issue_id),
            supplied_version=None if row[8] is None else str(row[8]),
            supplied_revision=None if row[9] is None else str(row[9]),
        )
        result["current_policy"] = None if policy.state == "none" else policy.as_dict()
    return result


def show_record(
    db_path: Path | None,
    record_id: str,
    *,
    decision_limit: int = INSPECTION_LIMIT_DEFAULT,
    decision_after: str | None = None,
    profile_patterns: Sequence[str] = (),
) -> InspectionResult:
    """Show exactly one stable issue, observation, or decision ID without private fields."""
    selected_id = _inspection_text(record_id, "id")
    selected_limit = _inspection_limit(decision_limit, "decision_limit")
    if decision_after is not None:
        _decode_cursor(decision_after, selected_id)

    def inspect(connection: sqlite3.Connection) -> InspectionResult:
        issue = connection.execute(
            "SELECT issue_id, target_name, target_ecosystem, dependency_version, "
            "dependency_revision FROM issues WHERE issue_id=?",
            (selected_id,),
        ).fetchone()
        observation = connection.execute(
            "SELECT observation_id, issue_id, receipt_json, target_name, target_ecosystem, "
            "project_name, project_repository, project_revision, dependency_version, "
            "dependency_revision FROM observations WHERE observation_id=?",
            (selected_id,),
        ).fetchone()
        decision = None
        if "upstream_decisions" in getattr(connection, "schema_tables", frozenset()):
            decision = connection.execute(
                "SELECT issue_id FROM upstream_decisions WHERE decision_id=?", (selected_id,)
            ).fetchone()
        found = sum(item is not None for item in (issue, observation, decision))
        if found > 1:
            raise LookupError("ambiguous_id", field="id")
        if found == 0:
            return _screen_inspection(
                {
                    "schema_version": LOOKUP_SCHEMA_VERSION,
                    "status": "not_found",
                    "record_id": selected_id,
                },
                profile_patterns,
            )
        if issue is not None:
            record = _issue_detail(
                connection,
                issue,
                decision_limit=selected_limit,
                decision_after=decision_after,
            )
        elif observation is not None:
            if decision_after is not None:
                raise LookupError("invalid_cursor", field="decision_after")
            record = _observation_detail(connection, observation)
        else:
            if decision_after is not None or decision is None:
                raise LookupError("invalid_cursor", field="decision_after")
            issue_row = connection.execute(
                "SELECT issue_id, target_name, target_ecosystem, dependency_version, "
                "dependency_revision FROM issues WHERE issue_id=?",
                (str(decision[0]),),
            ).fetchone()
            if issue_row is None:
                raise LookupError("not_found", field="id", exit_code=ExitCode.RUNTIME)
            matched_event = next(
                event
                for event in iter_decision_timeline(connection, str(decision[0]))
                if event.decision_id == selected_id
            )
            matched = _timeline_event(matched_event)
            record = {"type": "decision", "issue_id": str(decision[0]), **matched}
            policy = evaluate_decision_policy(
                iter_decision_timeline(connection, str(decision[0])),
                supplied_version=None if issue_row[3] is None else str(issue_row[3]),
                supplied_revision=None if issue_row[4] is None else str(issue_row[4]),
            )
            record["current_policy"] = None if policy.state == "none" else policy.as_dict()
        return _screen_inspection(
            {"schema_version": LOOKUP_SCHEMA_VERSION, "status": "ok", "record": record},
            profile_patterns,
        )

    return _with_readonly_store(db_path, inspect)
