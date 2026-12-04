"""Closed vocabularies shared across incedental modules."""

from enum import IntEnum, StrEnum


class ExitCode(IntEnum):
    """Process exit codes the CLI returns.

    OK: the command succeeded.
    RUNTIME: a runtime or CLI usage error.
    VALIDATION: a profile validation or PII-gate failure.
    """

    OK = 0
    RUNTIME = 1
    VALIDATION = 2


class FieldRole(StrEnum):
    """Canonical roles a profile's ``fields`` mapping assigns log labels to."""

    STATUS = "status"
    VERSION = "version"
    COMPONENT = "component"
    ARTIFACT = "artifact"
    SUMMARY = "summary"
    EVIDENCE = "evidence"
    RECURRENCE = "recurrence"
