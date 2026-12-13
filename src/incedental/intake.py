"""Bounded observation intake, screening, provenance, and CLI orchestration."""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from incedental.intake_db import (
    IntakeDatabaseError,
    initialize_schema,
    open_existing_intake_db,
    open_intake_db,
    write_transaction,
)
from incedental.intake_store import IntakeStoreError, inspect_submission, submit_observation
from incedental.models import ExitCode
from incedental.pii import ScanError, ScanSubject, scan_strings

MAX_OBSERVATION_BYTES = 256 * 1024
MAX_LIST_ENTRIES = 32
MAX_ISSUE_NUMBER = 9223372036854775807
SUBMISSION_KEY = re.compile(r"[A-Za-z0-9._:-]{1,128}")

ROOT_FIELDS = frozenset(
    {
        "submission_key",
        "target",
        "title",
        "observed_behavior",
        "operation",
        "expected_behavior",
        "reproduction",
        "diagnostic",
        "workaround",
        "external_links",
        "issue_ref",
        "dependency_version",
        "dependency_revision",
        "agent",
        "project",
        "publishable_text",
    }
)
REQUIRED_FIELDS = ("submission_key", "target", "title", "observed_behavior")
OPTIONAL_STRINGS = (
    "operation",
    "expected_behavior",
    "reproduction",
    "workaround",
    "dependency_version",
    "dependency_revision",
    "agent",
    "publishable_text",
)
NESTED_FIELDS: dict[str, frozenset[str]] = {
    "target": frozenset({"name", "ecosystem"}),
    "diagnostic": frozenset({"component", "condition", "code", "text"}),
    "issue_ref": frozenset({"repository", "number"}),
    "project": frozenset({"name", "repository", "revision"}),
}


class _Object(dict[str, object]):
    """Decoded JSON object retaining duplicate field names."""

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: list[str] = []
        for key, value in pairs:
            if key in self and key not in duplicates:
                duplicates.append(key)
            self[key] = value
        self.duplicates = tuple(duplicates)


class IntakeError(Exception):
    """A safe intake failure suitable for a machine-readable CLI error."""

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

    def output(self) -> bytes:
        result: dict[str, object] = {"code": self.code}
        if self.field is not None:
            result["field"] = self.field
        if self.rule is not None:
            result["rule"] = self.rule
        return (json.dumps(result, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


@dataclass(frozen=True, slots=True)
class ObservationInput:
    """One validated caller document and its canonical identity."""

    values: Mapping[str, object]
    caller_json: str
    caller_hash: str


def _fail(code: str, field: str, rule: str | None = None) -> NoReturn:
    raise IntakeError(code, field=field, rule=rule)


def _read_bounded(path: str | None) -> bytes:
    try:
        if path is None or path == "-":
            return sys.stdin.buffer.read(MAX_OBSERVATION_BYTES + 1)
        with Path(path).open("rb") as handle:
            return handle.read(MAX_OBSERVATION_BYTES + 1)
    except (OSError, ValueError) as error:
        raise IntakeError("input_unavailable", field="input", exit_code=ExitCode.RUNTIME) from error


def _reject_constant(_name: str) -> NoReturn:
    _fail("invalid_input", "root", "finite_json")


def _string(value: object, field: str, *, required: bool = False) -> str:
    if not isinstance(value, str):
        _fail("invalid_type", field, "string")
    if not value or (required and not value.strip()):
        _fail("invalid_value", field, "nonempty_string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _fail("invalid_unicode", field, "unicode_scalar")
    return value


def _validate_object(value: object, field: str, allowed: frozenset[str]) -> _Object:
    if not isinstance(value, _Object):
        _fail("invalid_type", field, "object")
    if value.duplicates:
        _fail("duplicate_field", f"{field}.{value.duplicates[0]}")
    for key in value:
        if key not in allowed:
            _fail("unknown_field", f"{field}.{key}")
    return value


def _validate_document(document: object) -> dict[str, object]:
    if not isinstance(document, _Object):
        _fail("invalid_input", "root", "object")
    if document.duplicates:
        _fail("duplicate_field", document.duplicates[0])
    for key in document:
        if key not in ROOT_FIELDS:
            _fail("unknown_field", key)
    for key in REQUIRED_FIELDS:
        if key not in document:
            _fail("missing_field", key)

    result: dict[str, object] = dict(document)
    key = _string(document["submission_key"], "submission_key", required=True)
    if SUBMISSION_KEY.fullmatch(key) is None:
        _fail("invalid_value", "submission_key", "ascii_token_1_to_128")
    _string(document["title"], "title", required=True)
    _string(document["observed_behavior"], "observed_behavior", required=True)
    for field in OPTIONAL_STRINGS:
        if field in document:
            _string(document[field], field, required=True)

    target = document["target"]
    if target is not None:
        target_object = _validate_object(target, "target", NESTED_FIELDS["target"])
        if "name" not in target_object:
            _fail("missing_field", "target.name")
        _string(target_object["name"], "target.name", required=True)
        if "ecosystem" in target_object:
            _string(target_object["ecosystem"], "target.ecosystem", required=True)

    if "diagnostic" in document:
        diagnostic = document["diagnostic"]
        diagnostic_object = _validate_object(diagnostic, "diagnostic", NESTED_FIELDS["diagnostic"])
        for field, value in diagnostic_object.items():
            _string(value, f"diagnostic.{field}", required=True)

    if "project" in document:
        project = document["project"]
        project_object = _validate_object(project, "project", NESTED_FIELDS["project"])
        if not project_object:
            _fail("invalid_value", "project", "nonempty_object")
        for field, value in project_object.items():
            _string(value, f"project.{field}", required=True)

    if "issue_ref" in document:
        issue_ref = document["issue_ref"]
        reference = _validate_object(issue_ref, "issue_ref", NESTED_FIELDS["issue_ref"])
        for field in ("repository", "number"):
            if field not in reference:
                _fail("missing_field", f"issue_ref.{field}")
        _string(reference["repository"], "issue_ref.repository", required=True)
        number = reference["number"]
        if type(number) is not int or not 1 <= number <= MAX_ISSUE_NUMBER:
            _fail(
                "invalid_value",
                "issue_ref.number",
                "integer_1_to_9223372036854775807",
            )

    if "external_links" in document:
        links = document["external_links"]
        if not isinstance(links, list):
            _fail("invalid_type", "external_links", "array")
        if len(links) > MAX_LIST_ENTRIES:
            _fail("invalid_value", "external_links", "at_most_32")
        for index, value in enumerate(links):
            _string(value, f"external_links[{index}]", required=True)
    return result


def read_observation(path: str | None) -> ObservationInput:
    """Read and strictly validate one bounded UTF-8 JSON observation."""
    raw = _read_bounded(path)
    if len(raw) > MAX_OBSERVATION_BYTES:
        raise IntakeError("input_too_large", field="root")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise IntakeError("invalid_utf8", field="root") from error
    try:
        document = json.loads(
            text,
            object_pairs_hook=_Object,
            parse_constant=_reject_constant,
        )
    except IntakeError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as error:
        raise IntakeError("invalid_input", field="root") from error
    values = _validate_document(document)
    canonical_values = {key: value for key, value in values.items() if key != "submission_key"}
    try:
        caller_json = json.dumps(
            canonical_values,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError, RecursionError) as error:
        raise IntakeError("invalid_input", field="root") from error
    return ObservationInput(
        values=values,
        caller_json=caller_json,
        caller_hash=hashlib.sha256(caller_json.encode()).hexdigest(),
    )


def _subjects(value: object, field: str) -> Iterator[ScanSubject]:
    if isinstance(value, str):
        yield ScanSubject(field, value)
    elif isinstance(value, Mapping):
        for key, nested in value.items():
            if not str(key).startswith("_"):
                yield from _subjects(nested, f"{field}.{key}" if field else str(key))
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            yield from _subjects(nested, f"{field}[{index}]")


def screen_observation(observation: Mapping[str, object], profile_patterns: Sequence[str]) -> None:
    """Screen caller evidence with trusted schema locations before persistence."""
    private_values = {
        key: value
        for key, value in observation.items()
        if key not in {"publishable_text", "_project_sources"}
    }
    groups = [tuple(_subjects(private_values, ""))]
    if "publishable_text" in observation:
        groups.append((ScanSubject("publishable_text", str(observation["publishable_text"])),))
    for subjects in groups:
        try:
            findings = scan_strings(subjects, profile_patterns)
        except ScanError as error:
            raise IntakeError("screening_incomplete", field="root") from error
        if findings:
            finding = findings[0]
            raise IntakeError(
                "screening_rejected",
                field=finding.location.lstrip("."),
                rule=finding.rule_id,
            )


def _canonical_remote(url: str) -> str | None:
    cleaned = url.strip()
    if not cleaned or any(character in cleaned for character in "\r\n"):
        return None
    if "://" in cleaned:
        tail = cleaned.split("://", 1)[1].split("/", 1)
        if len(tail) != 2:
            return None
        path = tail[1]
    elif ":" in cleaned:
        path = cleaned.split(":", 1)[1]
    else:
        path = cleaned
    path = path.removesuffix(".git").strip("/")
    parts = path.split("/")
    return "/".join(parts[-2:]) if len(parts) >= 2 and all(parts[-2:]) else None


def _git(cwd: Path, *arguments: str) -> str | None:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1")
    executable = shutil.which("git", path=environment.get("PATH"))
    if executable is None:
        return None
    try:
        result = subprocess.run(  # noqa: S603 - fixed git command with explicit argv
            [executable, "-c", "credential.helper=", "-C", str(cwd), *arguments],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=False,
            timeout=2,
            env=environment,
        )
    except OSError, subprocess.TimeoutExpired, ValueError:
        return None
    output = result.stdout.strip()
    return output if result.returncode == 0 and output and "\n" not in output else None


def discover_project(
    supplied: Mapping[str, object] | None, cwd: Path | None = None
) -> tuple[dict[str, object], dict[str, str]]:
    """Preserve supplied provenance and conservatively fill verified local Git fields."""
    project = dict(supplied or {})
    sources = {key: "caller" for key in project}
    working_directory = Path.cwd() if cwd is None else cwd
    remote = _git(working_directory, "remote", "get-url", "origin")
    repository = _canonical_remote(remote) if remote is not None else None
    revision = _git(working_directory, "rev-parse", "--verify", "HEAD")
    derived_name = repository.rsplit("/", 1)[1] if repository is not None else None
    supplied_repository = project.get("repository")
    supplied_name = project.get("name")
    identity_agrees = (
        repository is not None
        and (supplied_repository is None or supplied_repository == repository)
        and (supplied_name is None or supplied_name == derived_name)
    )
    if identity_agrees:
        if "repository" not in project:
            project["repository"] = repository
            sources["repository"] = "git"
        if "name" not in project and derived_name is not None:
            project["name"] = derived_name
            sources["name"] = "git"
        if (
            "revision" not in project
            and revision is not None
            and re.fullmatch(r"[0-9a-fA-F]{40,64}", revision)
        ):
            project["revision"] = revision.lower()
            sources["revision"] = "git"
    return project, sources


def _screen_receipt(receipt: bytes, profile_patterns: Sequence[str]) -> None:
    try:
        document = json.loads(receipt)
        findings = scan_strings(tuple(_subjects(document, "receipt")), profile_patterns)
    except (ScanError, ValueError, RecursionError) as error:
        raise IntakeError("receipt_screening_failed", field="receipt") from error
    if findings:
        raise IntakeError("receipt_screening_failed", field="receipt")


def run_log(
    *,
    input_path: str | None,
    db_path: Path | None,
    profile_patterns: Sequence[str] = (),
    cwd: Path | None = None,
) -> tuple[int, bytes, bytes]:
    """Accept one observation and return an exit code plus exact output streams."""
    connection: sqlite3.Connection | None = None
    try:
        caller = read_observation(input_path)
        values = dict(caller.values)
        screen_observation(values, profile_patterns)
        connection = open_existing_intake_db(db_path)
        if connection is not None:
            stored = inspect_submission(connection, str(values["submission_key"]))
            if stored is not None:
                stored_hash, receipt = stored
                if stored_hash != caller.caller_hash:
                    raise IntakeStoreError("submission_key_conflict", field="submission_key")
                connection.close()
                connection = None
                _screen_receipt(receipt, profile_patterns)
                return (ExitCode.OK, receipt, b"")
            connection.close()
            connection = None

        supplied_project = values.get("project")
        project, sources = discover_project(
            supplied_project if isinstance(supplied_project, Mapping) else None,
            cwd,
        )
        if project:
            values["project"] = project
            values["_project_sources"] = sources
            screen_observation(values, profile_patterns)
        connection = open_intake_db(db_path)
        with write_transaction(connection):
            initialize_schema(connection)
            result = submit_observation(
                connection,
                values,
                caller_hash=caller.caller_hash,
                caller_json=caller.caller_json,
                screen_receipt=lambda receipt: _screen_receipt(receipt, profile_patterns),
            )
        _screen_receipt(result.receipt, profile_patterns)
        return (ExitCode.OK, result.receipt, b"")
    except IntakeError as error:
        return (error.exit_code, b"", error.output())
    except IntakeStoreError as error:
        failure = IntakeError(error.code, field=error.field)
        return (ExitCode.VALIDATION, b"", failure.output())
    except IntakeDatabaseError as error:
        validation_reasons = {"foreign_database", "unsupported_schema"}
        exit_code = ExitCode.VALIDATION if error.reason in validation_reasons else ExitCode.RUNTIME
        failure = IntakeError(error.reason, field="database", exit_code=exit_code)
        return (exit_code, b"", failure.output())
    except sqlite3.Error:
        failure = IntakeError("database_unavailable", field="database", exit_code=ExitCode.RUNTIME)
        return (ExitCode.RUNTIME, b"", failure.output())
    finally:
        if connection is not None:
            connection.close()
