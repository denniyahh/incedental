"""Command-line entry point: argument parsing, profile loading and dispatch."""

import argparse
import json
import re
import sqlite3
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn, cast

from incedental.authority import AuthorityError, record_repository_policy, resolve_authority
from incedental.cluster import cluster_output
from incedental.config import Profile, ProfileError, ProfileReadError, load_profile
from incedental.decisions import DecisionError, read_decision_file, record_decision
from incedental.execution_plan import load_approved_plan
from incedental.executor import ExecutionError, execute_plan
from incedental.github import GitHubError, find_mirrors, list_issues, parse_issue_numbers
from incedental.intake import run_log
from incedental.intake_db import IntakeDatabaseError
from incedental.lookup import (
    BriefingResult,
    InspectionResult,
    LookupError,
    LookupResult,
    brief_issues,
    check_issue,
    list_records,
    read_briefing_request,
    read_lookup_request,
    search_records,
    show_record,
    unavailable_result,
)
from incedental.models import ExitCode
from incedental.parser import (
    MAX_LOG_BYTES,
    MAX_UPDATES_BYTES,
    InputError,
    InputReadError,
    LogWriteError,
    apply_output,
    apply_status_updates,
    load_updates,
    parse_log,
    parse_output,
    read_input,
)
from incedental.pii import MAX_PII_BYTES, ScanError, patterns_digest, pii_output, scan_input
from incedental.publication import PublicationError, ensure_issue, link_issue
from incedental.template import TemplateReadError, render_template, template_output

SUBCOMMANDS: tuple[str, ...] = (
    "parse",
    "cluster",
    "render-template",
    "pii-check",
    "check-fork-mirrors",
    "apply-status",
    "execute",
)
LOCAL_SUBCOMMANDS: tuple[str, ...] = (
    "log",
    "brief",
    "check",
    "record-decision",
    "record-policy",
    "ensure-issue",
    "link-issue",
    "route-authority",
    "list",
    "search",
    "show",
)
# Escape controls, format characters, line separators and surrogates before display.
UNSAFE_CHAR_CATEGORIES: frozenset[str] = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})


def _escaped(text: str, *, escape_backslashes: bool = False) -> str:
    """Return ``text`` with every unsafe character escaped repr-style, so it stays one line."""
    return "".join(
        char.encode("unicode_escape").decode("ascii")
        if (escape_backslashes and char == "\\")
        or unicodedata.category(char) in UNSAFE_CHAR_CATEGORIES
        else char
        for char in text
    )


class _Parser(argparse.ArgumentParser):
    """ArgumentParser whose usage errors exit 1; exit 2 is reserved for validation."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(ExitCode.RUNTIME, f"incedental: error: {_escaped(message)}\n")


def build_parser() -> argparse.ArgumentParser:
    """Build the parser; only local intake permits an omitted ``--config``."""
    parser = _Parser(prog="incedental", color=False)
    parser.add_argument("--config", metavar="PATH")
    subparsers = parser.add_subparsers(dest="command", required=True)
    commands = {name: subparsers.add_parser(name, color=False) for name in SUBCOMMANDS}
    commands.update({name: subparsers.add_parser(name, color=False) for name in LOCAL_SUBCOMMANDS})
    commands["pii-check"].add_argument("file", metavar="FILE")
    commands["check-fork-mirrors"].add_argument("--upstream-numbers", required=True, metavar="CSV")
    commands["apply-status"].add_argument("--updates", required=True, metavar="PATH")
    commands["apply-status"].add_argument("--write", action="store_true")
    commands["execute"].add_argument("--plan", required=True, metavar="PATH")
    commands["execute"].add_argument("--write", action="store_true")
    commands["log"].add_argument("--input", metavar="FILE", default=None)
    commands["log"].add_argument("--db", metavar="PATH", default=None)
    commands["brief"].add_argument("--input", metavar="FILE", default=None)
    commands["brief"].add_argument("--db", metavar="PATH", default=None)
    commands["brief"].add_argument("--format", default="json")
    commands["brief"].add_argument("--limit", default="10")
    commands["check"].add_argument("--input", metavar="FILE", default=None)
    commands["check"].add_argument("--db", metavar="PATH", default=None)
    commands["check"].add_argument("--format", default="json")
    commands["record-decision"].add_argument("--input", metavar="FILE", default=None)
    commands["record-decision"].add_argument("--db", metavar="PATH", default=None)
    commands["record-decision"].add_argument("--format", default="json")
    commands["record-policy"].add_argument("--input", metavar="FILE", default=None)
    commands["record-policy"].add_argument("--db", metavar="PATH", default=None)
    commands["record-policy"].add_argument("--format", default="json")
    for name in ("ensure-issue", "link-issue"):
        commands[name].add_argument("issue_id", metavar="ISSUE_ID")
        commands[name].add_argument("--db", metavar="PATH", default=None)
        commands[name].add_argument("--caller-actor")
        commands[name].add_argument("--caller-reference")
        commands[name].add_argument("--format", default="json")
    commands["link-issue"].add_argument("--number", required=True, metavar="N")
    commands["route-authority"].add_argument("issue_id", metavar="ISSUE_ID")
    commands["route-authority"].add_argument("--db", metavar="PATH", default=None)
    commands["route-authority"].add_argument("--immediate-remediation", action="store_true")
    commands["route-authority"].add_argument("--reporting-project")
    commands["route-authority"].add_argument("--reporting-fork")
    commands["route-authority"].add_argument("--caller-actor")
    commands["route-authority"].add_argument("--caller-reference")
    commands["route-authority"].add_argument("--format", default="json")
    commands["list"].add_argument("--db", metavar="PATH", default=None)
    commands["list"].add_argument("--resource", required=True)
    commands["list"].add_argument("--project")
    commands["list"].add_argument("--target")
    commands["list"].add_argument("--limit", default="10")
    commands["list"].add_argument("--format", default="json")
    commands["search"].add_argument("--db", metavar="PATH", default=None)
    commands["search"].add_argument("--query", required=True)
    commands["search"].add_argument("--resource", default="all")
    commands["search"].add_argument("--project")
    commands["search"].add_argument("--target")
    commands["search"].add_argument("--limit", default="10")
    commands["search"].add_argument("--format", default="json")
    commands["show"].add_argument("record_id", metavar="ID")
    commands["show"].add_argument("--db", metavar="PATH", default=None)
    commands["show"].add_argument("--decision-limit", default="10")
    commands["show"].add_argument("--decision-after")
    commands["show"].add_argument("--format", default="json")
    return parser


def _optional_profile_patterns(config: str | None) -> tuple[str, ...]:
    if config is None:
        return ()
    try:
        return load_profile(Path(config)).pii_patterns
    except ProfileReadError as error:
        raise LookupError(
            "profile_unavailable",
            field="config",
            exit_code=ExitCode.RUNTIME,
        ) from error
    except ProfileError as error:
        raise LookupError("invalid_profile", field="config") from error


def _render_lookup_human(result: LookupResult) -> str:
    document = result.as_dict()
    if result.status == "match":
        return f"match: {_escaped(str(document['issue_id']))}; next action: inspect_issue\n"
    if result.status == "candidates":
        lines = [f"candidates: {len(result.candidates)}; has more: {str(result.has_more).lower()}"]
        for candidate in result.candidates:
            candidate_reasons = cast(list[object], candidate["reason_codes"])
            lines.append(
                f"- {_escaped(str(candidate['issue_id']))}: "
                f"{','.join(_escaped(str(reason)) for reason in candidate_reasons)}"
            )
        return "\n".join(lines) + "\n"
    if result.status == "unavailable":
        return f"unavailable: {_escaped(str(document['reason_code']))}; continue local diagnosis\n"
    return "no_match: no known issue matched the supplied evidence\n"


def _run_check(
    *,
    input_path: str | None,
    db_path: Path | None,
    output_format: str,
    profile_patterns: Sequence[str],
) -> int:
    try:
        request = read_lookup_request(input_path)
        result = check_issue(request, db_path, profile_patterns=profile_patterns)
    except LookupError as error:
        if error.exit_code == ExitCode.RUNTIME and error.code == "output_screening_failed":
            result = LookupResult("unavailable", reason_code=error.code)
        else:
            sys.stderr.buffer.write(error.output())
            return error.exit_code
    except (IntakeDatabaseError, sqlite3.Error) as error:
        result = unavailable_result(error)
    if output_format == "human":
        sys.stdout.write(_render_lookup_human(result))
    else:
        sys.stdout.write(
            json.dumps(result.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n"
        )
    return ExitCode.RUNTIME if result.status == "unavailable" else ExitCode.OK


def _render_brief_human(result: BriefingResult) -> str:
    lines: list[str] = []
    for item in result.items:
        policy = item.policy
        next_action = _escaped(str(policy.get("next_action", "inspect_issue")))
        line = f"{_escaped(item.issue_id)}: {_escaped(item.target_name)}; {next_action}"
        guidance = policy.get("guidance")
        if isinstance(guidance, str):
            line += f"; workaround: {_escaped(guidance)}"
        fixed_version = policy.get("fixed_version")
        fixed_source = policy.get("fixed_source")
        if isinstance(fixed_version, str):
            line += f"; fixed version: {_escaped(fixed_version)}"
        elif isinstance(fixed_source, str):
            line += f"; fix: {_escaped(fixed_source)}"
        conflicts = policy.get("conflicts")
        if isinstance(conflicts, list):
            sources = [
                f"{_escaped(str(item.get('source_ref')))} "
                f"({_escaped(str(item.get('decision_date')))})"
                for item in conflicts
                if isinstance(item, dict)
            ]
            if sources:
                line += f"; review sources: {', '.join(sources)}"
        lines.append(line)
    return "\n".join(lines) + ("\n" if lines else "")


def _write_brief_unavailable(result: LookupResult, *, output_format: str) -> int:
    if output_format == "human":
        sys.stderr.write(_render_lookup_human(result))
    else:
        sys.stderr.write(json.dumps(result.as_dict(), separators=(",", ":")) + "\n")
    return ExitCode.RUNTIME


def _run_brief(
    *,
    input_path: str | None,
    db_path: Path | None,
    output_format: str,
    limit: int,
    profile_patterns: Sequence[str],
) -> int:
    try:
        request = read_briefing_request(input_path)
        result = brief_issues(
            request,
            db_path,
            limit=limit,
            profile_patterns=profile_patterns,
        )
    except LookupError as error:
        if error.exit_code == ExitCode.RUNTIME and error.code == "output_screening_failed":
            return _write_brief_unavailable(
                LookupResult("unavailable", reason_code=error.code), output_format=output_format
            )
        sys.stderr.buffer.write(error.output())
        return error.exit_code
    except (IntakeDatabaseError, sqlite3.Error) as error:
        return _write_brief_unavailable(unavailable_result(error), output_format=output_format)
    if output_format == "human":
        sys.stdout.write(_render_brief_human(result))
    else:
        sys.stdout.write(
            json.dumps(result.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n"
        )
    return ExitCode.OK


def _run_record_decision(
    *,
    input_path: str | None,
    db_path: Path | None,
    profile_patterns: Sequence[str],
) -> int:
    try:
        value = read_decision_file(input_path)
        event = record_decision(value, db_path, profile_patterns=profile_patterns)
    except DecisionError as error:
        sys.stderr.buffer.write(error.output())
        return error.exit_code
    sys.stdout.write(json.dumps(event.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n")
    return ExitCode.OK


def _strict_json_object(input_path: str | None) -> dict[str, object]:
    limit = 64 * 1024
    try:
        if input_path is None or input_path == "-":
            raw = sys.stdin.buffer.read(limit + 1)
        else:
            raw = read_input(Path(input_path), limit, require_regular=True)
    except InputError as error:
        raise AuthorityError("policy_input_too_large", field="input") from error
    except (OSError, InputReadError) as error:
        raise AuthorityError("policy_input_unavailable", field="input") from error
    if len(raw) > limit:
        raise AuthorityError("policy_input_too_large", field="input")

    def object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    try:
        document = json.loads(raw, object_pairs_hook=object_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as error:
        raise AuthorityError("invalid_policy_json", field="input") from error
    if not isinstance(document, dict):
        raise AuthorityError("invalid_policy_json", field="input")
    return cast(dict[str, object], document)


def _run_record_policy(
    *, input_path: str | None, db_path: Path | None, output_format: str, config: str | None
) -> int:
    if output_format != "json":
        failure: dict[str, object] = {"code": "invalid_value", "field": "format"}
        sys.stderr.write(json.dumps(failure, separators=(",", ":")) + "\n")
        return ExitCode.VALIDATION
    try:
        document = _strict_json_object(input_path)
        required = {
            "schema_version",
            "issue_id",
            "repository",
            "ownership",
            "permissions",
            "destination",
            "rule_source",
            "rule_revision",
            "template_required",
            "attribution",
        }
        optional = {
            "valid_from",
            "valid_until",
            "authorized_labels",
            "verification_sources",
            "verification_freshness_seconds",
            "template_profile",
            "template_digest",
            "template_fields",
            "no_template_rule",
        }
        if (
            not required <= set(document)
            or not set(document) <= required | optional
            or document.get("schema_version") != 1
        ):
            raise AuthorityError("invalid_policy_document", field="input")
        permissions = document["permissions"]
        attribution = document["attribution"]
        if not isinstance(permissions, dict) or set(permissions) != {
            "filing",
            "commenting",
            "remediation",
        }:
            raise AuthorityError("invalid_policy_document", field="permissions")
        if not isinstance(attribution, dict) or set(attribution) != {
            "section",
            "fields",
            "exempt",
        }:
            raise AuthorityError("invalid_policy_document", field="attribution")
        fields = attribution["fields"]
        if not isinstance(fields, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in fields.items()
        ):
            raise AuthorityError("invalid_policy_document", field="attribution.fields")
        for name in ("authorized_labels", "verification_sources"):
            entries = document.get(name, [])
            if not isinstance(entries, list) or not all(isinstance(item, str) for item in entries):
                raise AuthorityError("invalid_policy_document", field=name)
        template_map = document.get("template_fields", {})
        if not isinstance(template_map, dict) or not all(
            isinstance(value, str) for value in template_map.values()
        ):
            raise AuthorityError("invalid_policy_document", field="template_fields")
        result = record_repository_policy(
            db_path,
            issue_id=cast(str, document["issue_id"]),
            repository=cast(str, document["repository"]),
            ownership=cast(str, document["ownership"]),
            filing_permitted=cast(bool, permissions["filing"]),
            commenting_permitted=cast(bool, permissions["commenting"]),
            remediation_permitted=cast(bool, permissions["remediation"]),
            destination=cast(str, document["destination"]),
            rule_source=cast(str, document["rule_source"]),
            rule_revision=cast(str, document["rule_revision"]),
            template_required=cast(bool, document["template_required"]),
            attribution_section=cast(str | None, attribution["section"]),
            attribution_fields=cast(dict[str, str], fields),
            attribution_exempt=cast(bool, attribution["exempt"]),
            valid_from=cast(str | None, document.get("valid_from")),
            valid_until=cast(str | None, document.get("valid_until")),
            authorized_labels=cast(list[str], document.get("authorized_labels", [])),
            verification_sources=cast(
                list[str], document.get("verification_sources", ["trusted-verifier"])
            ),
            verification_freshness_seconds=cast(
                int, document.get("verification_freshness_seconds", 86400)
            ),
            template_profile=cast(str | None, document.get("template_profile")),
            template_digest=cast(str | None, document.get("template_digest")),
            template_fields=cast(dict[str, str], document.get("template_fields", {})),
            no_template_rule=cast(bool | None, document.get("no_template_rule")),
            screening_digest=(
                None if config is None else patterns_digest(load_profile(Path(config)).pii_patterns)
            ),
        )
    except ProfileReadError:
        sys.stderr.write('{"code":"profile_unavailable","field":"config"}\n')
        return ExitCode.RUNTIME
    except ProfileError:
        sys.stderr.write('{"code":"invalid_profile","field":"config"}\n')
        return ExitCode.VALIDATION
    except AuthorityError as error:
        failure = {"code": error.code, "field": error.field}
        sys.stderr.write(json.dumps(failure, separators=(",", ":"), ensure_ascii=True) + "\n")
        return ExitCode.VALIDATION
    except IntakeDatabaseError, sqlite3.Error:
        sys.stderr.write('{"code":"database_unavailable","field":"db"}\n')
        return ExitCode.RUNTIME
    output = {
        "schema_version": 1,
        "status": result.status,
        "issue_id": result.issue_id,
        "repository": result.repository,
        "policy_revision": result.policy_revision,
    }
    sys.stdout.write(json.dumps(output, separators=(",", ":"), ensure_ascii=True) + "\n")
    return ExitCode.OK


def _run_issue_handoff(args: argparse.Namespace) -> int:
    linking = args.command == "link-issue"
    invalid = "format" if args.format != "json" else None
    if linking and re.fullmatch(r"[1-9][0-9]{0,17}", args.number) is None:
        invalid = "number"
    if invalid is not None:
        failure = {"code": "invalid_value", "field": invalid}
        sys.stderr.write(json.dumps(failure, separators=(",", ":")) + "\n")
        return ExitCode.VALIDATION
    db_path = None if args.db is None else Path(args.db)
    try:
        if linking:
            result = link_issue(
                db_path,
                issue_id=args.issue_id,
                number=int(args.number),
                caller_actor=args.caller_actor,
                caller_reference=args.caller_reference,
            )
        else:
            result = ensure_issue(
                db_path,
                issue_id=args.issue_id,
                profile_patterns=(
                    None if args.config is None else _optional_profile_patterns(args.config)
                ),
                caller_actor=args.caller_actor,
                caller_reference=args.caller_reference,
            )
    except (
        AuthorityError,
        PublicationError,
        LookupError,
        IntakeDatabaseError,
        sqlite3.Error,
    ) as error:
        code = (
            error.code
            if isinstance(error, (AuthorityError, PublicationError, LookupError))
            else "database_unavailable"
        )
        result_document = {
            "schema_version": 1,
            "issue_id": args.issue_id,
            "disposition": "blocked",
            "repository": None,
            "number": None,
            "url": None,
            "attribution_status": "not_checked",
            "grant": None,
            "outcome": None,
            "remediation_authorized": False,
            "reason_code": code,
            "next_action": (
                "provide_profile_config" if isinstance(error, LookupError) else "inspect_authority"
            ),
        }
        exit_code = error.exit_code if isinstance(error, LookupError) else ExitCode.VALIDATION
        sys.stdout.write(
            json.dumps(result_document, separators=(",", ":"), ensure_ascii=True) + "\n"
        )
        return exit_code
    result_document = result.as_dict()
    sys.stdout.write(json.dumps(result_document, separators=(",", ":"), ensure_ascii=True) + "\n")
    return ExitCode.OK if result_document["disposition"] == "ready" else ExitCode.VALIDATION


def _run_route_authority(args: argparse.Namespace) -> int:
    if args.format != "json":
        sys.stderr.write('{"code":"invalid_value","field":"format"}\n')
        return ExitCode.VALIDATION
    try:
        result = resolve_authority(
            None if args.db is None else Path(args.db),
            issue_id=args.issue_id,
            immediate_remediation=args.immediate_remediation,
            reporting_project=args.reporting_project,
            reporting_fork=args.reporting_fork,
            caller_actor=args.caller_actor,
            caller_reference=args.caller_reference,
        )
    except (AuthorityError, IntakeDatabaseError, sqlite3.Error) as error:
        code = error.code if isinstance(error, AuthorityError) else "database_unavailable"
        document: dict[str, object] = {
            "schema_version": 1,
            "issue_id": args.issue_id,
            "route": "deferred",
            "reason_code": code,
            "next_action": "inspect_authority",
        }
    else:
        document = {
            "schema_version": 1,
            "issue_id": result.issue_id,
            "route": result.route,
            "reason_code": result.reason_code,
            "next_action": result.next_action,
            "repository": result.repository,
            "ownership": result.ownership,
            "permissions": {
                "filing": result.filing_permitted,
                "commenting": result.commenting_permitted,
                "remediation": result.remediation_permitted,
            },
        }
    sys.stdout.write(json.dumps(document, separators=(",", ":"), ensure_ascii=True) + "\n")
    return ExitCode.OK


def _render_inspection_human(result: InspectionResult) -> str:
    document = result.as_dict()
    if document["status"] == "not_found":
        return f"not_found: {_escaped(str(document['record_id']))}\n"
    records = document.get("records")
    if isinstance(records, list):
        lines = [
            _escaped(json.dumps(record, separators=(",", ":"), ensure_ascii=True))
            for record in records
        ]
        lines.append(f"has_more: {str(bool(document.get('has_more'))).lower()}")
        return "\n".join(lines) + "\n"
    record = document.get("record")
    if not isinstance(record, dict):
        return "not_found\n"
    lines = [_escaped(json.dumps(record, separators=(",", ":"), ensure_ascii=True))]
    cursor = record.get("next_cursor")
    if isinstance(cursor, str):
        lines.append(f"next_cursor: {_escaped(cursor)}")
    return "\n".join(lines) + "\n"


def _integer_argument(value: str, field: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise LookupError("invalid_value", field=field, rule="integer_1_to_32") from error


def _run_inspection(args: argparse.Namespace, profile_patterns: Sequence[str]) -> int:
    try:
        if args.command == "list":
            result = list_records(
                None if args.db is None else Path(args.db),
                resource=args.resource,
                project=args.project,
                target=args.target,
                limit=_integer_argument(args.limit, "limit"),
                profile_patterns=profile_patterns,
            )
        elif args.command == "search":
            result = search_records(
                None if args.db is None else Path(args.db),
                query=args.query,
                resource=args.resource,
                project=args.project,
                target=args.target,
                limit=_integer_argument(args.limit, "limit"),
                profile_patterns=profile_patterns,
            )
        else:
            result = show_record(
                None if args.db is None else Path(args.db),
                args.record_id,
                decision_limit=_integer_argument(args.decision_limit, "decision_limit"),
                decision_after=args.decision_after,
                profile_patterns=profile_patterns,
            )
    except LookupError as error:
        sys.stderr.buffer.write(error.output())
        return error.exit_code
    except IntakeDatabaseError, sqlite3.Error:
        unavailable = {
            "schema_version": 1,
            "status": "unavailable",
            "reason_code": "database_unavailable",
        }
        if args.format == "human":
            sys.stderr.write("unavailable: database_unavailable\n")
        else:
            sys.stderr.write(json.dumps(unavailable, separators=(",", ":")) + "\n")
        return ExitCode.RUNTIME
    if args.format == "human":
        sys.stdout.write(_render_inspection_human(result))
    else:
        sys.stdout.write(
            json.dumps(result.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n"
        )
    return ExitCode.OK


def _report_profile_failure(config: str, error: ProfileError | ProfileReadError) -> int:
    prefix = f"incedental: profile {_escaped(config)}"
    if isinstance(error, ProfileReadError):
        sys.stderr.write(f"{prefix}: cannot read: {_escaped(error.reason)}\n")
        return ExitCode.RUNTIME
    for problem in error.problems:
        sys.stderr.write(f"{prefix}: {_escaped(problem, escape_backslashes=True)}\n")
    return ExitCode.VALIDATION


def _report_input_failure(kind: str, path: str, error: InputError | InputReadError) -> int:
    prefix = f"incedental: {kind} {_escaped(path)}"
    if isinstance(error, InputReadError):
        sys.stderr.write(f"{prefix}: cannot read: {_escaped(error.reason)}\n")
        return ExitCode.RUNTIME
    for problem in error.problems:
        sys.stderr.write(f"{prefix}: {_escaped(problem)}\n")
    return ExitCode.VALIDATION


def _run_parse(profile: Profile, *, cluster: bool = False) -> int:
    try:
        result = parse_log(read_input(profile.log_path, MAX_LOG_BYTES), profile)
    except (InputError, InputReadError) as error:
        return _report_input_failure("log", str(profile.log_path), error)
    output = (
        cluster_output(result.entries, min_version_for_active=profile.min_version_for_active)
        if cluster
        else parse_output(profile.log_path, result)
    )
    sys.stdout.write(json.dumps(output, ensure_ascii=True) + "\n")
    return ExitCode.OK


def _run_apply_status(profile: Profile, updates_path: str, *, write: bool) -> int:
    try:
        updates = load_updates(read_input(Path(updates_path), MAX_UPDATES_BYTES))
    except (InputError, InputReadError) as error:
        return _report_input_failure("updates", updates_path, error)
    try:
        result = apply_status_updates(profile, updates, write=write)
    except (InputError, InputReadError) as error:
        return _report_input_failure("log", str(profile.log_path), error)
    except LogWriteError as error:
        prefix = f"incedental: log {_escaped(str(profile.log_path))}"
        failure = "replaced, but syncing its directory failed" if error.replaced else "cannot write"
        sys.stderr.write(f"{prefix}: {failure}: {_escaped(error.reason)}\n")
        if error.result is not None:
            # The log holds the new bytes, so the D-28 object is still printed.
            sys.stdout.write(json.dumps(apply_output(error.result)) + "\n")
        return ExitCode.RUNTIME
    sys.stdout.write(json.dumps(apply_output(result)) + "\n")
    return ExitCode.VALIDATION if result.conflicts else ExitCode.OK


def _run_render_template(profile: Profile) -> int:
    try:
        result = render_template(profile)
    except TemplateReadError as error:
        sys.stderr.write(f"incedental: template: {_escaped(str(error))}\n")
        return ExitCode.RUNTIME
    if result.fallback_used and result.template_source is not None:
        sys.stderr.write(
            f"incedental: template: using standard scaffold ({result.fallback_reason})\n"
        )
    sys.stdout.write(json.dumps(template_output(result), ensure_ascii=True) + "\n")
    return ExitCode.OK


def _run_check_fork_mirrors(profile: Profile, csv_numbers: str) -> int:
    try:
        numbers = parse_issue_numbers(csv_numbers)
    except GitHubError as error:
        sys.stderr.write(f"incedental: check-fork-mirrors: {error.reason}\n")
        return ExitCode.VALIDATION

    output: dict[str, object] = {
        "schema_version": 1,
        "fork_repo": profile.fork_repo,
        "skipped": profile.fork_repo is None,
        "mirrors": {},
        "missing": [],
        "ambiguous": {},
    }
    exit_code = ExitCode.OK
    if profile.fork_repo is not None:
        try:
            matches = find_mirrors(list_issues(profile.fork_repo), profile.upstream_repo, numbers)
        except GitHubError as error:
            output.update(missing=None, reason=error.reason)
            exit_code = ExitCode.RUNTIME
        else:
            mirrors: dict[int, dict[str, object]] = {}
            missing: list[int] = []
            ambiguous: dict[int, list[str]] = {}
            for number, candidates in matches.items():
                if not candidates:
                    missing.append(number)
                elif len(candidates) == 1:
                    issue = candidates[0]
                    mirrors[number] = {
                        "fork_number": issue.number,
                        "url": issue.url,
                        "state": issue.state.upper(),
                    }
                else:
                    ambiguous[number] = [issue.url for issue in candidates]
            output.update(mirrors=mirrors, missing=missing, ambiguous=ambiguous)
            if ambiguous:
                exit_code = ExitCode.VALIDATION
    sys.stdout.write(json.dumps(output, ensure_ascii=True) + "\n")
    return exit_code


def _run_execute(profile: Profile, plan_path: str, *, write: bool) -> int:
    try:
        plan = load_approved_plan(Path(plan_path), profile)
        receipt = execute_plan(profile, plan, write=write)
    except InputReadError as error:
        sys.stderr.write(f"incedental: execute: {_escaped(error.reason)}\n")
        return ExitCode.RUNTIME
    except InputError as error:
        for problem in error.problems:
            sys.stderr.write(f"incedental: execute: {_escaped(problem)}\n")
        return ExitCode.VALIDATION
    except ExecutionError as error:
        if error.receipt is not None:
            sys.stdout.write(json.dumps(error.receipt, ensure_ascii=True) + "\n")
        sys.stderr.write(f"incedental: execute: {_escaped(str(error))}\n")
        return ExitCode.VALIDATION
    sys.stdout.write(json.dumps(receipt, ensure_ascii=True) + "\n")
    return ExitCode.OK


def _run_pii_check(profile: Profile, path: str) -> int:
    target = Path(path)
    try:
        raw = read_input(target, MAX_PII_BYTES, require_regular=True)
        result = scan_input(raw, target.suffix, profile.pii_patterns)
    except OSError, InputReadError, ValueError:
        sys.stderr.write("incedental: pii-check: cannot read a regular input file\n")
        return ExitCode.RUNTIME
    except InputError:
        sys.stderr.write("incedental: pii-check: input exceeds the size limit\n")
        return ExitCode.VALIDATION
    except ScanError as error:
        message = _escaped(str(error)) if error.invalid_input else "scanner could not complete"
        sys.stderr.write(f"incedental: pii-check: {message}\n")
        return ExitCode.VALIDATION if error.invalid_input else ExitCode.RUNTIME
    sys.stdout.write(json.dumps(pii_output(result), ensure_ascii=True) + "\n")
    return ExitCode.VALIDATION if result.findings else ExitCode.OK


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "brief":
        if args.format not in {"json", "human"}:
            format_error = LookupError("invalid_value", field="format", rule="json_or_human")
            sys.stderr.buffer.write(format_error.output())
            return format_error.exit_code
        try:
            briefing_patterns = _optional_profile_patterns(args.config)
            briefing_limit = _integer_argument(args.limit, "limit")
        except LookupError as lookup_error:
            sys.stderr.buffer.write(lookup_error.output())
            return lookup_error.exit_code
        return _run_brief(
            input_path=args.input,
            db_path=None if args.db is None else Path(args.db),
            output_format=args.format,
            limit=briefing_limit,
            profile_patterns=briefing_patterns,
        )
    if args.command == "check":
        if args.format not in {"json", "human"}:
            format_error = LookupError("invalid_value", field="format", rule="json_or_human")
            sys.stderr.buffer.write(format_error.output())
            return format_error.exit_code
        try:
            lookup_patterns = _optional_profile_patterns(args.config)
        except LookupError as lookup_error:
            sys.stderr.buffer.write(lookup_error.output())
            return lookup_error.exit_code
        return _run_check(
            input_path=args.input,
            db_path=None if args.db is None else Path(args.db),
            output_format=args.format,
            profile_patterns=lookup_patterns,
        )
    if args.command == "log":
        log_patterns: tuple[str, ...] = ()
        if args.config is not None:
            try:
                log_patterns = load_profile(Path(args.config)).pii_patterns
            except ProfileReadError:
                profile_failure = {"code": "profile_unavailable", "field": "config"}
                sys.stderr.write(json.dumps(profile_failure, separators=(",", ":")) + "\n")
                return ExitCode.RUNTIME
            except ProfileError:
                profile_failure = {"code": "invalid_profile", "field": "config"}
                sys.stderr.write(json.dumps(profile_failure, separators=(",", ":")) + "\n")
                return ExitCode.VALIDATION
        exit_code, stdout, stderr = run_log(
            input_path=args.input,
            db_path=None if args.db is None else Path(args.db),
            profile_patterns=log_patterns,
        )
        sys.stdout.buffer.write(stdout)
        sys.stderr.buffer.write(stderr)
        return exit_code
    if args.command == "record-decision":
        if args.format != "json":
            failure = DecisionError("invalid_value", field="format", rule="json")
            sys.stderr.buffer.write(failure.output())
            return failure.exit_code
        try:
            decision_patterns = _optional_profile_patterns(args.config)
        except LookupError as lookup_error:
            sys.stderr.buffer.write(lookup_error.output())
            return lookup_error.exit_code
        return _run_record_decision(
            input_path=args.input,
            db_path=None if args.db is None else Path(args.db),
            profile_patterns=decision_patterns,
        )
    if args.command == "record-policy":
        return _run_record_policy(
            input_path=args.input,
            db_path=None if args.db is None else Path(args.db),
            output_format=args.format,
            config=args.config,
        )
    if args.command in {"ensure-issue", "link-issue"}:
        return _run_issue_handoff(args)
    if args.command == "route-authority":
        return _run_route_authority(args)
    if args.command in {"list", "search", "show"}:
        if args.format not in {"json", "human"}:
            format_error = LookupError("invalid_value", field="format", rule="json_or_human")
            sys.stderr.buffer.write(format_error.output())
            return format_error.exit_code
        try:
            inspection_patterns = _optional_profile_patterns(args.config)
        except LookupError as lookup_error:
            sys.stderr.buffer.write(lookup_error.output())
            return lookup_error.exit_code
        return _run_inspection(args, inspection_patterns)
    if args.config is None:
        parser.error("the following arguments are required: --config")
    try:
        profile = load_profile(Path(args.config))
    except (ProfileError, ProfileReadError) as error:
        if args.command == "pii-check":
            read_failed = isinstance(error, ProfileReadError)
            message = "cannot read profile" if read_failed else "invalid profile"
            sys.stderr.write(f"incedental: pii-check: {message}\n")
            return ExitCode.RUNTIME if read_failed else ExitCode.VALIDATION
        return _report_profile_failure(args.config, error)
    if args.command in {"parse", "cluster"}:
        return _run_parse(profile, cluster=args.command == "cluster")
    if args.command == "apply-status":
        return _run_apply_status(profile, args.updates, write=args.write)
    if args.command == "render-template":
        return _run_render_template(profile)
    if args.command == "pii-check":
        return _run_pii_check(profile, args.file)
    if args.command == "check-fork-mirrors":
        return _run_check_fork_mirrors(profile, args.upstream_numbers)
    return _run_execute(profile, args.plan, write=args.write)
