"""Render an upstream Issue Form into a local Markdown scaffold."""

from dataclasses import asdict, dataclass
from pathlib import Path

from incedental.config import Profile
from incedental.parser import InputError, InputReadError, read_input

MAX_TEMPLATE_BYTES = 1024 * 1024
_TOP_LEVEL = frozenset(
    {"name", "description", "title", "labels", "assignees", "type", "projects", "body"}
)

type _Value = str | bool | list[_Value] | dict[str, _Value]
type _Line = tuple[int, str]


@dataclass(frozen=True, slots=True)
class Section:
    """One field scaffolded in source order."""

    id: str | None
    type: str
    label: str
    required: bool = False
    options: tuple[str, ...] = ()
    required_options: tuple[str, ...] = ()
    placeholder: str | None = None


@dataclass(frozen=True, slots=True)
class TemplateResult:
    """Versioned issue scaffold with source and fallback metadata."""

    schema_version: int
    template_source: str | None
    fallback_used: bool
    fallback_reason: str | None
    default_labels: tuple[str, ...]
    sections: tuple[Section, ...]
    markdown_scaffold: str


class TemplateError(Exception):
    """A template could not be read or scaffolded safely."""


class _UnsupportedForm(ValueError):
    pass


def _scalar(text: str) -> _Value:
    if text in {"true", "false"}:
        return text == "true"
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(item.strip()) for item in text[1:-1].split(",") if item.strip()]
    if not text or text[0] in "&*!{}[]|>":
        raise _UnsupportedForm
    return text


def _mapping(lines: list[_Line], start: int, indent: int) -> tuple[dict[str, _Value], int]:
    result: dict[str, _Value] = {}
    while start < len(lines) and lines[start][0] == indent:
        key, separator, raw = lines[start][1].partition(":")
        if not separator or not key.isidentifier() or key in result:
            raise _UnsupportedForm
        start += 1
        if raw.strip():
            result[key] = _scalar(raw.strip())
        elif start < len(lines) and lines[start][0] > indent:
            child_indent, child = lines[start]
            if child.startswith("- "):
                result[key], start = _sequence(lines, start, child_indent)
            else:
                result[key], start = _mapping(lines, start, child_indent)
        else:
            raise _UnsupportedForm
    return result, start


def _sequence(lines: list[_Line], start: int, indent: int) -> tuple[list[_Value], int]:
    result: list[_Value] = []
    while start < len(lines) and lines[start][0] == indent:
        item = lines[start][1]
        if not item.startswith("- "):
            break
        end = start + 1
        while end < len(lines) and lines[end][0] > indent:
            end += 1
        fields, used = _mapping([(indent + 2, item[2:]), *lines[start + 1 : end]], 0, indent + 2)
        if used != end - start:
            raise _UnsupportedForm
        result.append(fields)
        start = end
    return result, start


def _text(value: _Value | None) -> str:
    if not isinstance(value, str) or not value:
        raise _UnsupportedForm
    return value


def _map(value: _Value | None) -> dict[str, _Value]:
    if not isinstance(value, dict):
        raise _UnsupportedForm
    return value


def _form(text: str) -> tuple[tuple[str, ...], tuple[Section, ...]]:
    lines = [
        (len(line) - len(line.lstrip(" ")), line.strip())
        for line in text.splitlines()
        if line.strip()
    ]
    if "\t" in text:
        raise _UnsupportedForm
    document, used = _mapping(lines, 0, 0)
    body = document.get("body")
    labels = document.get("labels", [])
    if used != len(lines) or document.keys() - _TOP_LEVEL or not isinstance(body, list):
        raise _UnsupportedForm
    if not isinstance(labels, list) or len(body) != 1:
        raise _UnsupportedForm
    field = _map(body[0])
    attributes = _map(field.get("attributes"))
    validations = _map(field.get("validations", {}))
    required = validations.get("required", False)
    if field.get("type") != "input" or not isinstance(required, bool):
        raise _UnsupportedForm
    section = Section(
        _text(field.get("id")),
        "input",
        _text(attributes.get("label")),
        required,
        placeholder=_text(attributes["placeholder"]) if "placeholder" in attributes else None,
    )
    if "\n" in section.label or "\r" in section.label:
        raise _UnsupportedForm
    return tuple(_text(label) for label in labels), (section,)


def _template_path(checkout: Path, template: Path) -> tuple[Path, str]:
    try:
        root = checkout.resolve(strict=True)
        target = template.resolve(strict=True)
        if not root.is_dir() or not target.is_file() or target == root:
            raise TemplateError("expected a regular template file in the checkout")
        if not target.is_relative_to(root):
            raise TemplateError("template escapes the checkout")
        return target, target.relative_to(root).as_posix()
    except OSError as exc:
        raise TemplateError("cannot resolve the template") from exc


def render_template(profile: Profile) -> TemplateResult:
    """Read a contained form and construct its Markdown and structured sections."""
    if profile.issue_template is None:
        raise TemplateError("no issue template configured")
    target, source = _template_path(profile.local_checkout, profile.issue_template)
    try:
        text = read_input(target, MAX_TEMPLATE_BYTES).decode("utf-8")
        labels, sections = _form(text)
    except (InputError, InputReadError, UnicodeError) as exc:
        raise TemplateError("cannot read the template as bounded UTF-8") from exc
    except (RecursionError, _UnsupportedForm) as exc:
        raise TemplateError("unsupported issue form") from exc
    scaffold = "\n\n".join(
        f"### {field.label}" + ("\n\n<!-- required -->" if field.required else "")
        for field in sections
    )
    return TemplateResult(1, source, False, None, labels, sections, scaffold + "\n")


def template_output(result: TemplateResult) -> dict[str, object]:
    """Convert a template result for JSON serialization."""
    return asdict(result)
