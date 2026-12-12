"""Loader-backed and privacy controls for the tracked gsd-core example profile."""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "profiles" / "gsd-core.example.json"
EXPECTED_FIELDS = {
    "status": "Status",
    "version": "GSD version",
    "component": "Produced by",
    "artifact": "Artifact",
    "summary": "What was wrong",
    "evidence": "Evidence",
    "recurrence": "Recurrence",
}
EXPECTED_LABELS = {
    "default": ["dogfooding"],
    "bug": ["bug", "ready-to-fix"],
    "enhancement": ["enhancement", "ready-to-fix"],
    "needs_repro": ["bug", "needs-repro"],
}
EXPECTED_PATTERNS = ["(?i)EXAMPLE-PRIVATE/", "(?i)EXAMPLE-HOSTNAME"]
SECRET = re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")


def _policy_problems(document: dict[str, object]) -> tuple[str, ...]:
    """Return fixed field identifiers only; never reflect an unsafe value."""
    problems: list[str] = []
    encoded = json.dumps(document, sort_keys=True)
    if SECRET.search(encoded):
        problems.append("tracked_content: secret-shaped value")
    if document.get("log_path") != "~/.config/agents/incident-triage/gsd-core-incidents.md":
        problems.append("log_path: expected neutral example path")
    if document.get("local_checkout") != "~/src/gsd-core":
        problems.append("local_checkout: expected neutral example path")
    if document.get("upstream_repo") != "open-gsd/gsd-core":
        problems.append("upstream_repo: expected public repository")
    if document.get("fork_repo") != "denniyahh/gsd-core":
        problems.append("fork_repo: expected public repository")
    if document.get("fields") != EXPECTED_FIELDS:
        problems.append("fields: expected canonical mapping")
    if document.get("pii_patterns") != EXPECTED_PATTERNS:
        problems.append("pii_patterns: expected neutral example patterns")
    return tuple(problems)


class GsdCoreProfileTests(unittest.TestCase):
    def _document(self) -> tuple[bytes, dict[str, object]]:
        self.assertTrue(PROFILE_PATH.is_file(), "tracked gsd-core example profile is missing")
        raw = PROFILE_PATH.read_bytes()
        document = json.loads(raw)
        self.assertIsInstance(document, dict)
        return raw, document

    def test_example_profile_adapts_and_loads_under_temporary_home(self) -> None:
        original, document = self._document()
        self.assertEqual(_policy_problems(document), ())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            log = home / "incidents.md"
            log.write_text("# Incidents\n", encoding="utf-8")
            checkout = home / "checkout"
            (checkout / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
            adapted = copy.deepcopy(document)
            adapted["log_path"] = "~/incidents.md"
            adapted["local_checkout"] = "~/checkout"
            adapted_path = root / "gsd-core.json"
            adapted_path.write_text(json.dumps(adapted), encoding="utf-8")
            script = """
import json
import sys
from pathlib import Path
from incedental.config import load_profile

profile = load_profile(Path(sys.argv[1]))
print(json.dumps({
    "name": profile.name,
    "log_path": str(profile.log_path),
    "upstream_repo": profile.upstream_repo,
    "fork_repo": profile.fork_repo,
    "local_checkout": str(profile.local_checkout),
    "base_ref": profile.base_ref,
    "issue_template": profile.issue_template.relative_to(profile.local_checkout).as_posix(),
    "fork_labels": {key: list(value) for key, value in profile.fork_labels.items()},
    "pii_patterns": list(profile.pii_patterns),
    "min_version_for_active": list(profile.min_version_for_active or ()),
    "fields": {role.value: label for role, label in profile.fields.items()},
}, sort_keys=True))
"""
            environment = os.environ.copy()
            environment["HOME"] = str(home)
            environment["USERPROFILE"] = str(home)
            result = subprocess.run(
                [sys.executable, "-c", script, str(adapted_path)],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            loaded = json.loads(result.stdout)
            self.assertEqual(
                loaded,
                {
                    "base_ref": "upstream/next",
                    "fields": EXPECTED_FIELDS,
                    "fork_labels": EXPECTED_LABELS,
                    "fork_repo": "denniyahh/gsd-core",
                    "issue_template": ".github/ISSUE_TEMPLATE/bug_report.yml",
                    "local_checkout": str(checkout),
                    "log_path": str(log),
                    "min_version_for_active": [1, 22, 0],
                    "name": "gsd-core",
                    "pii_patterns": EXPECTED_PATTERNS,
                    "upstream_repo": "open-gsd/gsd-core",
                },
            )
        self.assertEqual(PROFILE_PATH.read_bytes(), original)

    def test_tracked_content_policy_rejects_isolated_mutations_without_echo(self) -> None:
        _, document = self._document()
        mutations: tuple[tuple[str, object, str], ...] = (
            ("log_path", "/home/private-person/incidents.md", "private-person"),
            ("local_checkout", "/opt/operator/gsd-core", "/opt/operator"),
            ("upstream_repo", "private-org/gsd-core", "private-org"),
            ("pii_patterns", ["ghp_" + "A" * 36], "ghp_"),
            ("pii_patterns", ["operator-internal/"], "operator-internal"),
        )
        for key, value, unsafe in mutations:
            with self.subTest(key=key, unsafe=unsafe):
                changed = copy.deepcopy(document)
                changed[key] = value
                problems = _policy_problems(changed)
                self.assertTrue(problems)
                self.assertNotIn(unsafe, " ".join(problems))

        missing_field = copy.deepcopy(document)
        fields = missing_field["fields"]
        if not isinstance(fields, dict):
            self.fail("Expected fields to be a JSON object")
        del fields["recurrence"]
        self.assertEqual(_policy_problems(missing_field), ("fields: expected canonical mapping",))


if __name__ == "__main__":
    unittest.main()
