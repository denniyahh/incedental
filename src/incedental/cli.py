"""Command-line entry point: argument parsing, profile loading and dispatch."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from incedental.config import load_profile
from incedental.models import ExitCode


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level parser with its required ``--config`` and subcommands."""
    parser = argparse.ArgumentParser(prog="incedental")
    parser.add_argument("--config", required=True, metavar="PATH")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("parse")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    load_profile(Path(args.config))
    sys.stderr.write(f"incedental: {args.command}: not implemented yet\n")
    return ExitCode.RUNTIME
