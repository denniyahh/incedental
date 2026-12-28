"""Profile diagnostics stay one line per problem, and bad profiles exit 2 without a traceback."""

import json
import resource
import subprocess
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

import pytest

WriteProfile = Callable[[object], Path]

CHILD_TIMEOUT_SECONDS = 60
VALIDATION_EXIT = 2
STUB_EXIT = 1
LINE_BREAKING_CATEGORIES = frozenset({"Cc", "Zl", "Zp"})
FORGED_LINE = "incedental: profile /etc/passwd: forged"
CHECKOUT_PROBLEM = "local_checkout: must be an absolute path or start with ~"
TEMPLATE_PROBLEM = "issue_template: must be a relative path inside local_checkout"
REGEX_VERDICT_SNIPPET = (
    "import json\n"
    "import re\n"
    "import sys\n"
    "from pathlib import Path\n"
    "from incedental.config import ProfileError, load_profile\n"
    "def verdict():\n"
    "    try:\n"
    "        load_profile(Path(sys.argv[1]))\n"
    "    except ProfileError as error:\n"
    "        return list(error.problems)\n"
    "    return []\n"
    "first = verdict()\n"
    "try:\n"
    "    re.compile(sys.argv[2])\n"
    "except re.error:\n"
    "    pass\n"
    "second = verdict()\n"
    "re.purge()\n"
    "third = verdict()\n"
    "print(json.dumps([first, second, third]))\n"
)
UNUSABLE_PATH_PROBLEM = "contains a character that cannot be used in a path"
PROFILE_SIZE_CAP_BYTES = 1024 * 1024
OVERSIZED_PROBLEM = f"(root): profile is larger than {PROFILE_SIZE_CAP_BYTES} bytes"
CHILD_ADDRESS_SPACE_BYTES = 1024 * 1024 * 1024
# Maps more address space than the limit allows without touching the mapped pages.
# Exit 0 means ENOMEM, 3 means success, and other failures are inconclusive.
ADDRESS_SPACE_PROBE = (
    "import errno, mmap\n"
    "try:\n"
    f"    mmap.mmap(-1, {2 * CHILD_ADDRESS_SPACE_BYTES}, access=mmap.ACCESS_COPY)\n"
    "except OSError as error:\n"
    "    raise SystemExit(0 if error.errno == errno.ENOMEM else 1)\n"
    "raise SystemExit(3)\n"
)


def _run_cli(
    config: Path | str, preexec: Callable[[], None] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(config), "parse"],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
        preexec_fn=preexec,
    )


def _problem_lines(result: subprocess.CompletedProcess[str], count: int) -> list[str]:
    """Assert exit 2, no traceback and exactly ``count`` clean stderr lines; return them."""
    assert result.returncode == VALIDATION_EXIT
    assert "Traceback" not in result.stdout + result.stderr
    assert result.stderr.count("\n") == count
    lines = result.stderr.splitlines()
    assert len(lines) == count
    for line in lines:
        assert not any(unicodedata.category(char) in LINE_BREAKING_CATEGORIES for char in line)
    return lines


@pytest.mark.parametrize("separator", ["\n", "\r", "\x1b[2K", "\x85", "\u2028"])
def test_unknown_key_cannot_forge_a_diagnostic_line(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, separator: str
) -> None:
    valid_profile_dict["typo" + separator + FORGED_LINE] = 1
    lines = _problem_lines(_run_cli(write_profile(valid_profile_dict)), 1)
    assert lines[0].endswith(": unknown key")


def test_fields_role_cannot_forge_a_diagnostic_line(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    fields = valid_profile_dict["fields"]
    assert isinstance(fields, dict)
    fields["typo\n" + FORGED_LINE] = "Label"
    lines = _problem_lines(_run_cli(write_profile(valid_profile_dict)), 1)
    assert "unknown role" in lines[0]


def test_plain_unknown_key_reports_one_readable_line(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["typo"] = 1
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 1) == [f"incedental: profile {path}: typo: unknown key"]


def test_unknown_key_escapes_format_characters(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["typo\u202e"] = 1
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 1) == [
        rf"incedental: profile {path}: typo\u202e: unknown key"
    ]


@pytest.mark.parametrize(("key", "escaped"), [("typo\n", r"typo\n"), (r"typo\n", r"typo\\n")])
def test_unknown_key_distinguishes_control_characters_from_escape_text(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, key: str, escaped: str
) -> None:
    valid_profile_dict[key] = 1
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 1) == [
        f"incedental: profile {path}: {escaped}: unknown key"
    ]


# The absolute path is only validated as text, never opened.
@pytest.mark.parametrize("template", ["/tmp/wrong.yml", "../x.yml"])  # noqa: S108
def test_relative_checkout_does_not_hide_template_problem(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, template: str
) -> None:
    valid_profile_dict["local_checkout"] = "repo"
    valid_profile_dict["issue_template"] = template
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 2) == [
        f"incedental: profile {path}: {CHECKOUT_PROBLEM}",
        f"incedental: profile {path}: {TEMPLATE_PROBLEM}",
    ]


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("[[a]", ["pii_patterns[0]: does not compile (ambiguous syntax)"]),
        ("[a", ["pii_patterns[0]: does not compile at position 0"]),
    ],
)
def test_pattern_verdict_ignores_regex_cache(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    pattern: str,
    expected: list[str],
) -> None:
    valid_profile_dict["pii_patterns"] = [pattern]
    path = write_profile(valid_profile_dict)
    result = subprocess.run(
        [sys.executable, "-c", REGEX_VERDICT_SNIPPET, str(path), pattern],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
    )
    assert "Traceback" not in result.stderr
    assert json.loads(result.stdout) == [expected, expected, expected]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("log_path", "/var/log/a\x00b.md"),
        ("log_path", "/var/log/\ud800.md"),
        ("local_checkout", "/srv/a\x00b"),
        ("local_checkout", "/srv/\ud800"),
        ("issue_template", "a\x00b.yml"),
        ("issue_template", "\ud800.yml"),
    ],
)
def test_unusable_path_character_is_a_profile_error(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, key: str, value: str
) -> None:
    valid_profile_dict[key] = value
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 1) == [
        f"incedental: profile {path}: {key}: {UNUSABLE_PATH_PROBLEM}"
    ]


def _limit_address_space() -> None:
    limit = (CHILD_ADDRESS_SPACE_BYTES, CHILD_ADDRESS_SPACE_BYTES)
    resource.setrlimit(resource.RLIMIT_AS, limit)


def _address_space_probe(preexec: Callable[[], None] | None = None) -> int | None:
    try:
        probe = subprocess.run(
            [sys.executable, "-c", ADDRESS_SPACE_PROBE],
            capture_output=True,
            check=False,
            timeout=CHILD_TIMEOUT_SECONDS,
            preexec_fn=preexec,
        )
    except subprocess.TimeoutExpired:
        raise  # A slow host is not an unsupported platform.
    except subprocess.SubprocessError:
        return None
    return probe.returncode


def _address_space_limit_is_enforced() -> bool:
    """Treat refusal as evidence only if the same mapping succeeds without the limit."""
    return _address_space_probe() == 3 and _address_space_probe(_limit_address_space) == 0


def _padded_profile(profile: dict[str, object], tmp_path: Path, size: int) -> Path:
    text = json.dumps(profile)
    path = tmp_path / "padded.json"
    path.write_text(text + " " * (size - len(text.encode("utf-8"))), encoding="utf-8")
    return path


def test_profile_over_size_cap_is_a_profile_error(
    valid_profile_dict: dict[str, object], tmp_path: Path
) -> None:
    path = _padded_profile(valid_profile_dict, tmp_path, PROFILE_SIZE_CAP_BYTES + 1)
    assert _problem_lines(_run_cli(path), 1) == [f"incedental: profile {path}: {OVERSIZED_PROBLEM}"]


def test_profile_at_size_cap_is_accepted(
    valid_profile_dict: dict[str, object], tmp_path: Path
) -> None:
    log_path = valid_profile_dict["log_path"]
    assert isinstance(log_path, str)
    Path(log_path).write_bytes(b"")
    path = _padded_profile(valid_profile_dict, tmp_path, PROFILE_SIZE_CAP_BYTES)
    result = _run_cli(path)
    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout)["entry_count"] == 0


INHERITED_LIMIT = pytest.mark.skipif(
    resource.getrlimit(resource.RLIMIT_AS)[0] != resource.RLIM_INFINITY,
    reason="this process already has an address-space limit",
)


def _refuse_limit(*_args: object) -> NoReturn:
    raise ValueError("current limit exceeds maximum limit")


def _ignore_limit(*_args: object) -> None:
    return None


def _report_launch(*_args: object, **_kwargs: object) -> NoReturn:
    pytest.fail("launched the child without an enforced memory limit")


@INHERITED_LIMIT
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux enforces RLIMIT_AS")
def test_address_space_limit_is_enforced_on_linux() -> None:
    if _address_space_probe() != 3:
        pytest.skip("the address-space mapping is unavailable without the test limit")
    assert _address_space_limit_is_enforced()


@INHERITED_LIMIT
@pytest.mark.parametrize("setrlimit", [_refuse_limit, _ignore_limit], ids=["refused", "ignored"])
def test_unenforceable_limit_never_launches_the_unbounded_child(
    monkeypatch: pytest.MonkeyPatch, setrlimit: Callable[..., None]
) -> None:
    monkeypatch.setattr(resource, "setrlimit", setrlimit)
    monkeypatch.setattr(sys.modules[__name__], "_run_cli", _report_launch)
    with pytest.raises(pytest.skip.Exception, match="RLIMIT_AS"):
        test_unbounded_profile_does_not_exhaust_memory()


def test_unrelated_mapping_refusal_never_launches_the_unbounded_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = sys.modules[__name__]
    failing_probe = (
        "import errno, mmap\n"
        "def refuse_mapping(*args, **kwargs):\n"
        "    raise OSError(errno.ENOMEM, 'mapping refused independently of RLIMIT_AS')\n"
        "mmap.mmap = refuse_mapping\n"
    )
    monkeypatch.setattr(module, "ADDRESS_SPACE_PROBE", failing_probe + ADDRESS_SPACE_PROBE)
    monkeypatch.setattr(resource, "setrlimit", _ignore_limit)
    monkeypatch.setattr(module, "_run_cli", _report_launch)
    with pytest.raises(pytest.skip.Exception, match="RLIMIT_AS"):
        test_unbounded_profile_does_not_exhaust_memory()


def test_enforced_limit_is_passed_to_the_unbounded_child(monkeypatch: pytest.MonkeyPatch) -> None:
    launches: list[object] = []

    def record(config: str, preexec: object = None) -> subprocess.CompletedProcess[str]:
        launches.append((config, preexec))
        problem = f"incedental: profile {config}: {OVERSIZED_PROBLEM}\n"
        return subprocess.CompletedProcess([], VALIDATION_EXIT, "", problem)

    module = sys.modules[__name__]
    monkeypatch.setattr(module, "_address_space_limit_is_enforced", lambda: True)
    monkeypatch.setattr(module, "_run_cli", record)
    try:
        test_unbounded_profile_does_not_exhaust_memory()
    except pytest.skip.Exception:
        pytest.fail("skipped although the limit is enforced")
    assert launches == [("/dev/zero", _limit_address_space)]


def test_unbounded_profile_does_not_exhaust_memory() -> None:
    if not _address_space_limit_is_enforced():
        pytest.skip("this platform cannot enforce RLIMIT_AS")
    result = _run_cli("/dev/zero", preexec=_limit_address_space)
    assert _problem_lines(result, 1) == [f"incedental: profile /dev/zero: {OVERSIZED_PROBLEM}"]


def test_extra_argument_cannot_forge_a_usage_error_line() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "incedental",
            "--config",
            "unused.yml",
            "parse",
            "x\n" + FORGED_LINE + "\x1b[31m",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
    )
    assert result.returncode == STUB_EXIT
    lines = result.stderr.splitlines()
    assert [line for line in lines if line.startswith("incedental: error:")] == [
        "incedental: error: unrecognized arguments: x\\n" + FORGED_LINE + "\\x1b[31m"
    ]
    for line in lines:
        assert not any(unicodedata.category(char) == "Cc" for char in line)
