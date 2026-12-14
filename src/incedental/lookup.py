"""Bounded, profile-optional issue lookup over a verified read-only snapshot."""

from __future__ import annotations

import json
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from incedental.decisions import (
    DecisionError,
    evaluate_decision_policy,
    iter_decision_timeline,
)
from incedental.intake import IntakeError, screen_observation
from incedental.intake_db import IntakeDatabaseError, open_readonly_intake_db
from incedental.intake_match import ApplicabilityEvidence, IssueCandidate, scope_applies
from incedental.intake_store import MatchSelection, select_match
from incedental.models import ExitCode

MAX_LOOKUP_BYTES = 256 * 1024
LOOKUP_CANDIDATE_SCAN_LIMIT = 32
LOOKUP_PRESENTATION_LIMIT = 5
LOOKUP_SCHEMA_VERSION = 1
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
_OPTIONAL_STRINGS = ("operation", "dependency_version", "dependency_revision")
_MATCH_FIELDS = (
    "target",
    "operation",
    "diagnostic.component",
    "diagnostic.condition",
    "dependency_version",
    "dependency_revision",
)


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


def _candidate_output(
    candidate: IssueCandidate,
    issue: Mapping[str, object],
    request: Mapping[str, object],
) -> Mapping[str, object]:
    diagnostic = request.get("diagnostic")
    diagnostic_map = diagnostic if isinstance(diagnostic, Mapping) else {}
    supplied: dict[str, object] = {
        "target": request.get("target"),
        "operation": request.get("operation"),
        "diagnostic.component": diagnostic_map.get("component"),
        "diagnostic.condition": diagnostic_map.get("condition"),
        "dependency_version": request.get("dependency_version"),
        "dependency_revision": request.get("dependency_revision"),
    }
    matched = [field for field in _MATCH_FIELDS if supplied.get(field) is not None]
    missing = [field for field in _MATCH_FIELDS if supplied.get(field) is None]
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
