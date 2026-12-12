"""Audit every pinned package exported from the committed uv lockfile."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


class AuditError(Exception):
    """An export or scan that could not be verified."""


def run_tool(name: str, args: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    executable = shutil.which(name)
    if executable is None:
        raise AuditError(f"{name} is required")
    try:
        return subprocess.run(  # noqa: S603 - fixed tools and arguments
            [executable, *args],
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise AuditError(f"{name} timed out") from None
    except OSError:
        raise AuditError(f"{name} could not be started") from None


def package_pair(row: object, error: str) -> tuple[str, str]:
    if not isinstance(row, dict) or "skip_reason" in row:
        raise AuditError(error)
    name, version = row.get("name"), row.get("version")
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name)
        or not isinstance(version, str)
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.!+-]*", version)
    ):
        raise AuditError(error)
    return re.sub(r"[-_.]+", "-", name).lower(), version


def export_pairs(directory: Path) -> set[tuple[str, str]]:
    lockfile = directory / "pylock.toml"
    export = run_tool(
        "uv",
        [
            "export",
            "--locked",
            "--offline",
            "--all-groups",
            "--no-emit-project",
            "--format",
            "pylock.toml",
            "--output-file",
            str(lockfile),
            "--quiet",
        ],
        timeout=30,
    )
    if export.returncode:
        raise AuditError(f"uv export failed (exit {export.returncode})")
    try:
        with lockfile.open("rb") as handle:
            packages = tomllib.load(handle)["packages"]
    except OSError, KeyError, ValueError:
        raise AuditError("uv did not produce a valid PyLock export") from None
    if not isinstance(packages, list):
        raise AuditError("uv did not produce a PyLock package list")
    return {package_pair(row, "invalid locked dependency") for row in packages}


def advisory_ids(vulnerability: object) -> list[str]:
    error = "pip-audit reported an invalid advisory"
    if not isinstance(vulnerability, dict) or not isinstance(vulnerability.get("aliases"), list):
        raise AuditError(error)
    ids = [vulnerability.get("id"), *vulnerability["aliases"]]
    if any(
        not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", value) for value in ids
    ):
        raise AuditError(error)
    return ids


def parse_report(
    audit: subprocess.CompletedProcess[str], expected: set[tuple[str, str]]
) -> list[str]:
    if audit.returncode not in (0, 1):
        raise AuditError(f"pip-audit failed (exit {audit.returncode})")
    try:
        report = json.loads(audit.stdout)
    except ValueError, RecursionError:
        raise AuditError("pip-audit returned invalid JSON") from None
    if not isinstance(report, dict) or not isinstance(report.get("dependencies"), list):
        raise AuditError("pip-audit did not return a dependency list")

    reported: set[tuple[str, str]] = set()
    findings: list[str] = []
    for row in report["dependencies"]:
        name, version = package_pair(row, "pip-audit reported a skipped or invalid dependency")
        pair = (name, version)
        if pair in reported or not isinstance(row.get("vulns"), list):
            raise AuditError("pip-audit reported a duplicate or invalid result")
        reported.add(pair)
        for vulnerability in row["vulns"]:
            ids = ", ".join(advisory_ids(vulnerability))
            findings.append(f"{name}=={version}: {ids}")

    if reported != expected:
        raise AuditError("pip-audit package coverage does not match the exported lock")
    if audit.returncode != int(bool(findings)):
        raise AuditError("pip-audit exit status disagrees with its report")
    return findings


def write_job_summary(scanned: str, outcome: str, findings: list[str]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return

    markdown = f"\n## Dependency audit\n\n{scanned}\n\n{outcome}\n"
    if findings:
        markdown += "\n" + "".join(f"- `{finding}`\n" for finding in findings)
    try:
        with Path(summary_path).open("a", encoding="utf-8") as summary:
            summary.write(markdown)
    except OSError:
        print(
            "Dependency audit completed, but the job summary could not be written.", file=sys.stderr
        )


def main() -> int:
    try:
        with tempfile.TemporaryDirectory(prefix="incedental-audit-") as scratch:
            directory = Path(scratch)
            expected = export_pairs(directory)
            audit = run_tool(
                "pip-audit",
                [
                    "--locked",
                    "--strict",
                    "--format",
                    "json",
                    "--desc",
                    "off",
                    "--aliases",
                    "on",
                    "--vulnerability-service",
                    "pypi",
                    "--progress-spinner",
                    "off",
                    "--cache-dir",
                    str(directory / "cache"),
                    "--output",
                    "-",
                    str(directory),
                ],
                timeout=100,
            )
            findings = sorted(parse_report(audit, expected))
    except (AuditError, OSError, UnicodeError) as error:
        print(f"Dependency audit failed: {error}", file=sys.stderr)
        return 1

    scanned = f"Scanned {len(expected)} locked package versions."
    outcome = "Dependency advisories" if findings else "No known vulnerabilities found."
    print(scanned)
    print(f"{outcome}:" if findings else outcome)
    for finding in findings:
        print(f"  {finding}")
    write_job_summary(scanned, outcome, findings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
