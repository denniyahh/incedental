"""Profile value formats: field roles, owner/name repos, numeric versions, pii regexes."""

from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.cli import main
from incedental.config import ProfileError, load_profile
from incedental.models import FieldRole

WriteProfile = Callable[[object], Path]

REQUIRED_ROLES = ("status", "component", "artifact", "summary")
UNKNOWN_ROLE_SUFFIX = (
    "unknown role (expected one of: artifact, component, evidence, recurrence, status, "
    "summary, version)"
)
BAD_PATTERN_ENTRY = "/home/secret-user/[a"
BAD_PATTERN_PROBLEM = "pii_patterns[1]: does not compile at position 18"
REPO_PROBLEM = "upstream_repo: must be in owner/name form"
VERSION_PROBLEM = "min_version_for_active: must be a numeric version X.Y.Z"
CYRILLIC_DZE = chr(0x0455)
ARABIC_INDIC_ONE = chr(0x0661)


def _problems(path: Path) -> tuple[str, ...]:
    with pytest.raises(ProfileError) as excinfo:
        load_profile(path)
    return excinfo.value.problems


def _fields(document: dict[str, object]) -> dict[str, object]:
    fields = document["fields"]
    assert isinstance(fields, dict)
    return fields


def test_accepts_fields_with_only_required_roles(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["fields"] = {role: role.title() for role in REQUIRED_ROLES}
    profile = load_profile(write_profile(valid_profile_dict))
    assert set(profile.fields) == {FieldRole(role) for role in REQUIRED_ROLES}


@pytest.mark.parametrize(
    "repo", ["example-org/example-repo", "a/b", "Org-1/repo.name_x", "owner/.github"]
)
def test_accepts_valid_repo_name(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, repo: str
) -> None:
    valid_profile_dict["upstream_repo"] = repo
    assert load_profile(write_profile(valid_profile_dict)).upstream_repo == repo


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1.22.0", (1, 22, 0)), ("0.0.0", (0, 0, 0)), ("10.200.3000", (10, 200, 3000))],
)
def test_accepts_numeric_version(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    text: str,
    expected: tuple[int, int, int],
) -> None:
    valid_profile_dict["min_version_for_active"] = text
    assert load_profile(write_profile(valid_profile_dict)).min_version_for_active == expected


def test_accepts_compilable_patterns(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    patterns = [r"\bsecret\b", "(?i)token", "/home/example-user"]
    valid_profile_dict["pii_patterns"] = patterns
    assert load_profile(write_profile(valid_profile_dict)).pii_patterns == tuple(patterns)


def test_rejects_unknown_role(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    _fields(valid_profile_dict)["owner"] = "Owner"
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == (f"fields.owner: {UNKNOWN_ROLE_SUFFIX}",)


@pytest.mark.parametrize("role", REQUIRED_ROLES)
def test_rejects_missing_required_role(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, role: str
) -> None:
    del _fields(valid_profile_dict)[role]
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == (f"fields.{role}: required role is missing",)


def test_rejects_role_name_differing_only_in_case(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    fields = _fields(valid_profile_dict)
    fields["Status"] = fields.pop("status")
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == (
        f"fields.Status: {UNKNOWN_ROLE_SUFFIX}",
        "fields.status: required role is missing",
    )


def test_rejects_homoglyph_role_name(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    homoglyph = CYRILLIC_DZE + "tatus"
    fields = _fields(valid_profile_dict)
    fields[homoglyph] = fields.pop("status")
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == (
        f"fields.{homoglyph}: {UNKNOWN_ROLE_SUFFIX}",
        "fields.status: required role is missing",
    )


@pytest.mark.parametrize(
    "repo",
    [
        "https://github.com/a/b",
        "example-repo",
        "-owner/repo",
        "owner-/repo",
        "a--b/repo",
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/repo",
        "owner/.",
        "owner/..",
        "owner/repo\n",
        "owner/re po",
    ],
)
def test_rejects_malformed_repo(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, repo: str
) -> None:
    valid_profile_dict["upstream_repo"] = repo
    assert _problems(write_profile(valid_profile_dict)) == (REPO_PROBLEM,)


def test_rejects_malformed_fork_repo(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["fork_repo"] = "example-user"
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == ("fork_repo: must be in owner/name form",)


@pytest.mark.parametrize(
    "version",
    ["1.2", "01.2.3", "1.2.3\n", "v1.2.3", "1.2.3-rc1", ARABIC_INDIC_ONE + ".2.3"],
)
def test_rejects_malformed_version(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, version: str
) -> None:
    valid_profile_dict["min_version_for_active"] = version
    assert _problems(write_profile(valid_profile_dict)) == (VERSION_PROBLEM,)


def test_rejects_uncompilable_pattern_by_index(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["pii_patterns"] = ["/home/example-user", BAD_PATTERN_ENTRY]
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == (BAD_PATTERN_PROBLEM,)
    assert not any("secret-user" in problem for problem in problems)


def test_rejects_pattern_with_oversized_repeat_count(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["pii_patterns"] = ["/home/example-user", "secret-user{4294967296}"]
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == ("pii_patterns[1]: does not compile",)
    assert not any("secret-user" in problem for problem in problems)


def test_rejects_multiline_pattern_without_line_suffix(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["pii_patterns"] = ["/home/example-user\n[a"]
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == ("pii_patterns[0]: does not compile at position 19",)


def test_rejects_uncompilable_pattern_through_cli_without_echo(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    capsys: pytest.CaptureFixture[str],
) -> None:
    valid_profile_dict["pii_patterns"] = ["/home/example-user", BAD_PATTERN_ENTRY]
    path = write_profile(valid_profile_dict)
    exit_code = main(["--config", str(path), "parse"])
    stderr = capsys.readouterr().err
    assert exit_code == 2
    assert stderr == f"incedental: profile {path}: {BAD_PATTERN_PROBLEM}\n"
    assert "secret-user" not in stderr


def test_rejects_format_problems_together(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["upstream_repo"] = "example-repo"
    valid_profile_dict["min_version_for_active"] = "1.2"
    valid_profile_dict["pii_patterns"] = ["/home/example-user", BAD_PATTERN_ENTRY]
    problems = _problems(write_profile(valid_profile_dict))
    assert len(problems) == 3
    assert REPO_PROBLEM in problems
    assert VERSION_PROBLEM in problems
    assert BAD_PATTERN_PROBLEM in problems


def test_rejects_pattern_without_quoting_its_group_name(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["pii_patterns"] = ["(?P=privatename)"]
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == ("pii_patterns[0]: does not compile at position 4",)
    assert not any("privatename" in problem for problem in problems)
