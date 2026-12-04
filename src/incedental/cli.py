"""Command-line entry point: argument parsing, profile loading and dispatch."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from incedental.config import ProfileError, ProfileReadError, load_profile
from incedental.models import ExitCode

SUBCOMMANDS: tuple[str, ...] = (
    "parse",
    "cluster",
    "render-template",
    "pii-check",
    "check-fork-mirrors",
    "apply-status",
    "execute",
)


class _Parser(argparse.ArgumentParser):
    """ArgumentParser whose usage errors exit 1; exit 2 is reserved for validation."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(ExitCode.RUNTIME, f"incedental: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level parser with its required ``--config`` and subcommands."""
    parser = _Parser(prog="incedental", color=False)
    parser.add_argument("--config", required=True, metavar="PATH")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in SUBCOMMANDS:
        subparsers.add_parser(name, color=False)
    return parser


def _report_profile_failure(config: str, error: ProfileError | ProfileReadError) -> int:
    if isinstance(error, ProfileReadError):
        sys.stderr.write(f"incedental: profile {config}: cannot read: {error.reason}\n")
        return ExitCode.RUNTIME
    for problem in error.problems:
        sys.stderr.write(f"incedental: profile {config}: {problem}\n")
    return ExitCode.VALIDATION


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    try:
        load_profile(Path(args.config))
    except (ProfileError, ProfileReadError) as error:
        return _report_profile_failure(args.config, error)
    sys.stderr.write(f"incedental: {args.command}: not implemented yet\n")
    return ExitCode.RUNTIME
