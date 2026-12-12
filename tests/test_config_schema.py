"""Profile schema shape: required, optional, unknown and duplicate keys, JSON types."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.cli import main
from incedental.config import ProfileError, load_profile
from incedental.models import FieldRole

REQUIRED_KEYS = ("name", "log_path", "upstream_repo", "local_checkout", "base_ref", "fields")
OPTIONAL_KEYS = (
    "fork_repo",
    "issue_template",
    "fork_labels",
    "pii_patterns",
    "min_version_for_active",
)
UNMATCHABLE_LABEL_PROBLEM = 'fields.status: label must not contain "*" or a newline'

WriteProfile = Callable[[object], Path]


def _problems(path: Path) -> tuple[str, ...]:
    with pytest.raises(ProfileError) as excinfo:
        load_profile(path)
    return excinfo.value.problems


def _write_text(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "profile.json"
    path.write_text(text, encoding="utf-8")
    return path


def _set_at(document: dict[str, object], key_path: tuple[str, ...], value: object) -> None:
    target = document
    for key in key_path[:-1]:
        child = target[key]
        assert isinstance(child, dict)
        target = child
    target[key_path[-1]] = value


def test_rejects_a_field_label_that_cannot_be_encoded_as_utf8(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    _set_at(valid_profile_dict, ("fields", "status"), "\ud800")
    assert _problems(write_profile(valid_profile_dict)) == (
        "fields.status: label must be encodable as UTF-8",
    )


def test_accepts_a_utf8_field_label(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    _set_at(valid_profile_dict, ("fields", "status"), "État")
    assert load_profile(write_profile(valid_profile_dict)).fields[FieldRole.STATUS] == "État"


def test_accepts_full_profile_with_every_field(
    valid_profile_dict: dict[str, object], valid_profile_path: Path
) -> None:
    profile = load_profile(valid_profile_path)
    fields = valid_profile_dict["fields"]
    fork_labels = valid_profile_dict["fork_labels"]
    pii_patterns = valid_profile_dict["pii_patterns"]
    assert isinstance(fields, dict)
    assert isinstance(fork_labels, dict)
    assert isinstance(pii_patterns, list)
    local_checkout = Path(str(valid_profile_dict["local_checkout"]))
    assert profile.name == valid_profile_dict["name"]
    assert profile.log_path == Path(str(valid_profile_dict["log_path"]))
    assert profile.upstream_repo == valid_profile_dict["upstream_repo"]
    assert profile.fork_repo == valid_profile_dict["fork_repo"]
    assert profile.local_checkout == local_checkout
    assert profile.base_ref == valid_profile_dict["base_ref"]
    assert profile.issue_template == local_checkout / ".github/ISSUE_TEMPLATE/bug_report.yml"
    assert dict(profile.fields) == {FieldRole(role): label for role, label in fields.items()}
    assert dict(profile.fork_labels) == {key: tuple(val) for key, val in fork_labels.items()}
    assert profile.pii_patterns == tuple(pii_patterns)
    assert profile.min_version_for_active == (1, 22, 0)


def test_accepts_profile_with_required_keys_only(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    for key in OPTIONAL_KEYS:
        del valid_profile_dict[key]
    profile = load_profile(write_profile(valid_profile_dict))
    assert profile.fork_repo is None
    assert profile.issue_template is None
    assert dict(profile.fork_labels) == {}
    assert profile.pii_patterns == ()
    assert profile.min_version_for_active is None


def test_accepts_null_fork_repo(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["fork_repo"] = None
    assert load_profile(write_profile(valid_profile_dict)).fork_repo is None


def test_accepts_empty_optional_collections(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["pii_patterns"] = []
    valid_profile_dict["fork_labels"] = {}
    profile = load_profile(write_profile(valid_profile_dict))
    assert profile.pii_patterns == ()
    assert dict(profile.fork_labels) == {}


@pytest.mark.parametrize(
    ("document", "type_name"),
    [([], "array"), (None, "null"), ("x", "string"), (1, "number"), (True, "boolean")],
)
def test_rejects_non_object_root(
    write_profile: WriteProfile, document: object, type_name: str
) -> None:
    assert _problems(write_profile(document)) == (
        f"(root): expected a JSON object, got {type_name}",
    )


def test_rejects_empty_object_listing_every_required_key(write_profile: WriteProfile) -> None:
    assert _problems(write_profile({})) == tuple(
        f"{key}: required key is missing" for key in REQUIRED_KEYS
    )


@pytest.mark.parametrize("key", REQUIRED_KEYS)
def test_rejects_missing_required_key(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, key: str
) -> None:
    del valid_profile_dict[key]
    assert _problems(write_profile(valid_profile_dict)) == (f"{key}: required key is missing",)


def test_rejects_unknown_top_level_key(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["fork_lables"] = {}
    assert _problems(write_profile(valid_profile_dict)) == ("fork_lables: unknown key",)


def test_rejects_duplicate_top_level_key(
    valid_profile_dict: dict[str, object], tmp_path: Path
) -> None:
    text = json.dumps(valid_profile_dict)[:-1] + ', "pii_patterns": ["only-this"]}'
    assert _problems(_write_text(tmp_path, text)) == ("pii_patterns: duplicate key",)


def test_rejects_duplicate_key_inside_fields(
    valid_profile_dict: dict[str, object], tmp_path: Path
) -> None:
    fields_text = json.dumps(valid_profile_dict.pop("fields"))[:-1] + ', "status": "Other"}'
    text = json.dumps(valid_profile_dict)[:-1] + f', "fields": {fields_text}}}'
    assert _problems(_write_text(tmp_path, text)) == ("fields.status: duplicate key",)


@pytest.mark.parametrize(
    ("key_path", "value", "expected"),
    [
        (("name",), 1, "name: expected a string, got number"),
        (("fields",), [], "fields: expected an object, got array"),
        (("fields", "status"), 1, "fields.status: expected a string, got number"),
        (("fork_repo",), 1, "fork_repo: expected a string or null, got number"),
        (("issue_template",), None, "issue_template: expected a string, got null"),
        (("pii_patterns",), "x", "pii_patterns: expected an array, got string"),
        (("pii_patterns",), [1], "pii_patterns[0]: expected a string, got number"),
        (("fork_labels", "bug"), "x", "fork_labels.bug: expected an array, got string"),
        (("fork_labels", "bug"), [True], "fork_labels.bug[0]: expected a string, got boolean"),
        (
            ("min_version_for_active",),
            1.22,
            "min_version_for_active: expected a string, got number",
        ),
    ],
)
def test_rejects_wrong_json_type(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    key_path: tuple[str, ...],
    value: object,
    expected: str,
) -> None:
    _set_at(valid_profile_dict, key_path, value)
    assert _problems(write_profile(valid_profile_dict)) == (expected,)


@pytest.mark.parametrize(
    ("key_path", "value", "expected"),
    [
        (("name",), "", "name: must be a non-empty string"),
        (("base_ref",), "", "base_ref: must be a non-empty string"),
        (("fields", "status"), "", "fields.status: must be a non-empty string"),
        (("pii_patterns",), [""], "pii_patterns[0]: must be a non-empty string"),
        (("fork_labels", "bug"), [""], "fork_labels.bug[0]: must be a non-empty string"),
    ],
)
def test_rejects_empty_string_value(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    key_path: tuple[str, ...],
    value: object,
    expected: str,
) -> None:
    _set_at(valid_profile_dict, key_path, value)
    assert _problems(write_profile(valid_profile_dict)) == (expected,)


def test_rejects_profile_reporting_every_problem_at_once(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["extra"] = True
    valid_profile_dict["name"] = 1
    del valid_profile_dict["base_ref"]
    problems = _problems(write_profile(valid_profile_dict))
    assert problems == (
        "extra: unknown key",
        "base_ref: required key is missing",
        "name: expected a string, got number",
    )


def test_rejects_schema_problem_through_cli_with_exit_2(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    capsys: pytest.CaptureFixture[str],
) -> None:
    valid_profile_dict["fork_lables"] = {}
    path = write_profile(valid_profile_dict)
    exit_code = main(["--config", str(path), "parse"])
    stderr = capsys.readouterr().err
    assert exit_code == 2
    assert stderr == f"incedental: profile {path}: fork_lables: unknown key\n"
    assert "not implemented yet" not in stderr


def test_field_label_containing_an_asterisk_is_rejected(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    _set_at(valid_profile_dict, ("fields", "status"), "Sta*tus")
    assert _problems(write_profile(valid_profile_dict)) == (UNMATCHABLE_LABEL_PROBLEM,)


def test_field_label_containing_a_newline_is_rejected(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    _set_at(valid_profile_dict, ("fields", "status"), "Sta\ntus")
    assert _problems(write_profile(valid_profile_dict)) == (UNMATCHABLE_LABEL_PROBLEM,)
