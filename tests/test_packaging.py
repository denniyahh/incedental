"""Packaging and zero-runtime-dependency checks."""

import ast
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
PACKAGE_DIR = REPO_ROOT / "src" / "incedental"
OWN_PACKAGE = "incedental"
LOCK = REPO_ROOT / "uv.lock"
PYPI_SOURCE = {"registry": "https://pypi.org/simple"}
OWN_SOURCE = {"editable": "."}


def _load_pyproject() -> dict[str, Any]:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def _runtime_dependencies(pyproject_text: str) -> list[str]:
    dependencies: list[str] = tomllib.loads(pyproject_text)["project"]["dependencies"]
    return dependencies


def _foreign_sources(lock_text: str) -> list[str]:
    """Name every locked package whose source is not exactly PyPI or this project."""
    return [
        package["name"]
        for package in tomllib.loads(lock_text)["package"]
        if package.get("source") != (OWN_SOURCE if package["name"] == OWN_PACKAGE else PYPI_SOURCE)
    ]


def _third_party_imports(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        for name in names:
            top_level = name.split(".")[0]
            if top_level not in sys.stdlib_module_names and top_level != OWN_PACKAGE:
                found.append(top_level)
    return found


def test_runtime_dependencies_are_empty() -> None:
    assert _runtime_dependencies(PYPROJECT.read_text(encoding="utf-8")) == []


def test_dependency_check_reports_a_declared_dependency() -> None:
    text = '[project]\nname = "x"\ndependencies = ["requests"]\n'
    assert _runtime_dependencies(text) == ["requests"]


def test_lock_uses_only_pypi_and_the_project() -> None:
    assert _foreign_sources(LOCK.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "source",
    [
        'source = { url = "https://example.invalid/a-1-py3-none-any.whl" }',
        'source = { git = "https://example.invalid/a.git?rev=main#0123456" }',
        'source = { registry = "https://example.invalid/simple" }',
        'source = { editable = "." }',
        "",
    ],
    ids=["url", "git", "other-registry", "not-the-project", "missing"],
)
def test_lock_check_reports_a_foreign_source(source: str) -> None:
    clean = '[[package]]\nname = "b"\nsource = { registry = "https://pypi.org/simple" }\n'
    assert _foreign_sources(f'{clean}[[package]]\nname = "a"\n{source}\n') == ["a"]


def test_lock_check_reports_the_project_from_a_registry() -> None:
    registry = 'source = { registry = "https://pypi.org/simple" }'
    assert _foreign_sources(f'[[package]]\nname = "{OWN_PACKAGE}"\n{registry}\n') == [OWN_PACKAGE]


def test_requires_python_floor_is_3_15() -> None:
    assert _load_pyproject()["project"]["requires-python"] == ">=3.15"


def test_python_version_file_pins_3_15() -> None:
    assert (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.15"


def test_build_backend_is_uv_build() -> None:
    data = _load_pyproject()
    assert data["build-system"]["build-backend"] == "uv_build"


def test_console_script_targets_cli_main() -> None:
    data = _load_pyproject()
    assert data["project"]["scripts"]["incedental"] == "incedental.cli:main"


def test_package_imports_only_stdlib_modules() -> None:
    hits = {
        str(path.relative_to(REPO_ROOT)): imports
        for path in sorted(PACKAGE_DIR.rglob("*.py"))
        if (imports := _third_party_imports(path.read_text(encoding="utf-8")))
    }
    assert hits == {}


def test_import_scan_reports_a_third_party_module() -> None:
    assert _third_party_imports("import yaml\nfrom json import loads\n") == ["yaml"]
