"""Render an upstream Issue Form into a local Markdown scaffold."""

import json
import re
import stat
from dataclasses import asdict, dataclass
from pathlib import Path

from incedental.config import Profile
from incedental.parser import InputError, InputReadError, read_input

MAX_TEMPLATE_BYTES = 1024 * 1024
_TOP_LEVEL = frozenset(
    {"name", "description", "title", "labels", "assignees", "type", "projects", "body"}
)
_SCALAR_LIST = re.compile(r"""\s*("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^,]+?)\s*(,|$)""")
_QUOTED = re.compile(r""""(?:[^"\\]|\\.)*"|'(?:[^']|'')*'""")
_KEY = re.compile(r"([a-zA-Z_][a-zA-Z0-9_-]*):(?:[ ](.*)|$)")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_ID = re.compile(r"[a-zA-Z0-9_-]+")
_LANGUAGE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.+#-]*")
_BLOCKS = frozenset({"|", "|-", "|+", ">", ">-", ">+"})
_FIELD_TYPES = frozenset({"input", "textarea", "dropdown", "checkboxes", "markdown"})
_FALLBACK = (
    ("environment", "Environment / Version"),
    ("actual", "What happened"),
    ("expected", "Expected behavior"),
    ("reproduction", "Steps to reproduce / Evidence"),
)

type _Value = str | bool | int | list[_Value] | dict[str, _Value] | None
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


class TemplateReadError(Exception):
    """A template could not be read or scaffolded safely."""


class _UnsupportedForm(ValueError):
    pass


def _flow_list(text: str) -> list[_Value]:
    items: list[_Value] = []
    while text.strip():
        match = _SCALAR_LIST.match(text)
        if match is None:
            raise _UnsupportedForm
        item = match[1].strip()
        if not item or item.startswith("["):
            raise _UnsupportedForm
        items.append(_scalar(item))
        text = text[match.end() :]
    return items


def _scalar(text: str) -> _Value:
    lowered = text.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"null", "~"}:
        return None
    if _NUMBER.fullmatch(text):
        # Numeric metadata is distinct from the strings used for rendering.
        return 0
    if text.startswith("[") and text.endswith("]"):
        return _flow_list(text[1:-1])
    if text.startswith('"'):
        result: object = json.loads(text)
        if not isinstance(result, str):
            raise _UnsupportedForm
        return result
    if text.startswith("'"):
        if re.fullmatch(r"'(?:[^']|'')*'", text) is None:
            raise _UnsupportedForm
        return text[1:-1].replace("''", "'")
    if not text or text[0] in "&*!{}[]|>@`%" or ": " in text or text.endswith(":"):
        raise _UnsupportedForm
    return text


def _without_comment(line: str) -> str:
    item = line.lstrip(" ").removeprefix("- ")
    start = len(line) - len(item)
    if (match := _KEY.fullmatch(item)) is not None and match[2] is not None:
        start += match.start(2)
    index = start
    while index < len(line) and line[index] == " ":
        index += 1
    flow = line[index : index + 1] == "["
    if flow:
        index += 1
    at_start = True
    while index < len(line):
        char = line[index]
        if char == "#" and (index == start or line[index - 1].isspace()):
            return line[:index].rstrip()
        if char in {"'", '"'} and at_start:
            quoted = _QUOTED.match(line, index)
            if quoted is None:
                raise _UnsupportedForm
            index = quoted.end()
            at_start = False
            continue
        if not char.isspace():
            at_start = flow and char == ","
        index += 1
    return line.rstrip()


def _block_value(lines: list[str], marker: str) -> str:
    nonblank = [line for line in lines if line.strip()]
    if not nonblank:
        return "\n" * len(lines) if marker.endswith("+") else ""
    indent = len(nonblank[0]) - len(nonblank[0].lstrip(" "))
    if any(len(line) - len(line.lstrip(" ")) < indent for line in nonblank):
        raise _UnsupportedForm
    parts = [line[indent:] for line in lines]
    if marker[0] == ">":
        folded: list[str] = []
        seen_content = False
        for index, part in enumerate(parts):
            folded.append(part)
            following = parts[index + 1] if index + 1 < len(parts) else ""
            if part and following and not part.startswith(" ") and not following.startswith(" "):
                folded.append(" ")
            elif part or not following or not seen_content:
                folded.append("\n")
            seen_content = seen_content or bool(part)
        value = "".join(folded)
    else:
        value = "\n".join(parts) + "\n"
    if marker.endswith("+"):
        return value
    return value.rstrip("\n") + ("" if marker.endswith("-") else "\n")


def _lines(text: str) -> list[_Line]:
    raw_lines = text.splitlines()
    if "\t" in text:
        raise _UnsupportedForm
    lines: list[_Line] = []
    started = False
    index = 0
    while index < len(raw_lines):
        raw = _without_comment(raw_lines[index])
        index += 1
        if not raw.strip():
            continue
        if raw == "---" and not started:
            started = True
            continue
        started = True
        indent = len(raw) - len(raw.lstrip(" "))
        content = raw[indent:]
        item: str = content.removeprefix("- ")
        if match := _KEY.fullmatch(item):
            marker = (match[2] or "").strip()
            if marker in _BLOCKS:
                block_indent = indent + (2 if content != item else 0)
                end = index
                while end < len(raw_lines):
                    candidate = raw_lines[end]
                    if (
                        candidate.strip()
                        and len(candidate) - len(candidate.lstrip(" ")) <= block_indent
                    ):
                        break
                    end += 1
                value = _block_value(raw_lines[index:end], marker)
                content = content[: len(content) - len(marker)] + json.dumps(value)
                index = end
        lines.append((indent, content))
    return lines


def _mapping(lines: list[_Line], start: int, indent: int) -> tuple[dict[str, _Value], int]:
    result: dict[str, _Value] = {}
    while start < len(lines) and lines[start][0] == indent:
        if lines[start][1].startswith("- "):
            break
        match = _KEY.fullmatch(lines[start][1])
        if match is None or match[1] in result:
            raise _UnsupportedForm
        key, raw = match[1], match[2] or ""
        start += 1
        if raw.strip():
            result[key] = _scalar(raw.strip())
        elif start < len(lines) and (
            lines[start][0] > indent
            or (lines[start][0] == indent and lines[start][1].startswith("- "))
        ):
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
        if _KEY.fullmatch(item[2:]):
            fields, used = _mapping(
                [(indent + 2, item[2:]), *lines[start + 1 : end]], 0, indent + 2
            )
            if used != end - start:
                raise _UnsupportedForm
            result.append(fields)
        elif end == start + 1:
            result.append(_scalar(item[2:]))
        else:
            raise _UnsupportedForm
        start = end
    return result, start


def _text(value: _Value | None) -> str:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise _UnsupportedForm
    return value


def _map(value: _Value | None) -> dict[str, _Value]:
    if not isinstance(value, dict):
        raise _UnsupportedForm
    return value


def _form(text: str) -> tuple[tuple[str, ...], tuple[Section, ...], str]:
    lines = _lines(text)
    document, used = _mapping(lines, 0, 0)
    body = document.get("body")
    labels = document.get("labels", [])
    if used != len(lines) or document.keys() - _TOP_LEVEL or not isinstance(body, list):
        raise _UnsupportedForm
    if isinstance(labels, str):
        labels = [label.strip() for label in labels.split(",")]
    if not isinstance(labels, list):
        raise _UnsupportedForm
    seen: set[str] = set()
    sections: list[Section] = []
    scaffold: list[str] = []
    for value in body:
        field = _map(value)
        kind = _text(field.get("type"))
        if kind not in _FIELD_TYPES:
            raise _UnsupportedForm
        if kind == "markdown":
            if not isinstance(_map(field.get("attributes")).get("value"), str):
                raise _UnsupportedForm
            continue
        section, render = _field(field, kind)
        if section.id is not None:
            if section.id in seen:
                raise _UnsupportedForm
            seen.add(section.id)
        sections.append(section)
        scaffold.append(_scaffold(section, render))
    if not sections:
        raise _UnsupportedForm
    return tuple(_text(label) for label in labels), tuple(sections), "\n\n".join(scaffold) + "\n"


def _field(field: dict[str, _Value], kind: str) -> tuple[Section, str | None]:
    attributes = _map(field.get("attributes"))
    validations = _map(field.get("validations", {}))
    required = validations.get("required", False)
    if field.keys() - {"id", "type", "attributes", "validations"} or not isinstance(required, bool):
        raise _UnsupportedForm
    field_id = _text(field["id"]) if "id" in field else None
    if field_id is not None and not _ID.fullmatch(field_id):
        raise _UnsupportedForm
    render = _text(attributes["render"]) if "render" in attributes else None
    if render is not None and (kind != "textarea" or not _LANGUAGE.fullmatch(render)):
        raise _UnsupportedForm
    placeholder = attributes.get("placeholder", "")
    if not isinstance(placeholder, str):
        raise _UnsupportedForm
    options, required_options = _options(kind, attributes.get("options"))
    return Section(
        field_id,
        kind,
        _text(attributes.get("label")),
        required,
        options,
        required_options,
        placeholder if "placeholder" in attributes else None,
    ), render


def _options(kind: str, value: _Value) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if kind not in {"dropdown", "checkboxes"}:
        return (), ()
    if not isinstance(value, list) or not value:
        raise _UnsupportedForm
    if kind == "dropdown":
        return tuple(_text(option) for option in value), ()
    labels: list[str] = []
    required_labels: list[str] = []
    for value_option in value:
        option = _map(value_option)
        label = _text(option.get("label"))
        required = option.get("required", False)
        if (
            option.keys() - {"label", "required"}
            or not isinstance(required, bool)
            or label in labels
        ):
            raise _UnsupportedForm
        labels.append(label)
        if required:
            required_labels.append(label)
    return tuple(labels), tuple(required_labels)


def _scaffold(field: Section, render: str | None = None) -> str:
    parts = [f"### {field.label}"]
    if field.required:
        parts.append("<!-- required -->")
    if render:
        parts.append(f"```{render}\n\n```")
    if field.type == "checkboxes":
        required = set(field.required_options)
        parts.append(
            "\n".join(
                f"- [ ] {label}" + (" <!-- required -->" if label in required else "")
                for label in field.options
            )
        )
    if field.type == "dropdown":
        parts.append("\n".join(f"- {option}" for option in field.options))
    return "\n\n".join(parts)


def _template_path(checkout: Path, template: Path) -> tuple[Path | None, str]:
    try:
        root = checkout.resolve(strict=True)
        if not stat.S_ISDIR(root.stat().st_mode):
            raise TemplateReadError("expected a checkout directory")
        try:
            target = template.resolve(strict=True)
        except FileNotFoundError:
            if not template.resolve().is_relative_to(root):
                raise TemplateReadError("template escapes the checkout") from None
            return None, template.relative_to(checkout).as_posix()
        if target == root or not target.is_relative_to(root):
            raise TemplateReadError("template escapes the checkout")
        if not stat.S_ISREG(target.stat().st_mode):
            raise TemplateReadError("expected a regular template file in the checkout")
        return target, target.relative_to(root).as_posix()
    except OSError as exc:
        raise TemplateReadError("cannot resolve the template") from exc


def _standard_fallback(source: str | None, reason: str) -> TemplateResult:
    sections = tuple(Section(key, "textarea", label) for key, label in _FALLBACK)
    scaffold = "\n\n".join(_scaffold(section) for section in sections) + "\n"
    return TemplateResult(1, source, True, reason, (), sections, scaffold)


def render_template(profile: Profile) -> TemplateResult:
    """Read a contained form and construct its Markdown and structured sections."""
    if profile.issue_template is None:
        return _standard_fallback(None, "not_configured")
    target, source = _template_path(profile.local_checkout, profile.issue_template)
    if target is None:
        return _standard_fallback(source, "missing")
    if profile.issue_template.suffix.lower() == ".md":
        return _standard_fallback(source, "legacy_markdown")
    try:
        text = read_input(target, MAX_TEMPLATE_BYTES).decode("utf-8")
    except (InputError, InputReadError, UnicodeError) as exc:
        raise TemplateReadError("cannot read the template as bounded UTF-8") from exc
    try:
        labels, sections, scaffold = _form(text)
    except RecursionError, ValueError:
        return _standard_fallback(source, "unsupported_form")
    return TemplateResult(1, source, False, None, labels, sections, scaffold)


def template_output(result: TemplateResult) -> dict[str, object]:
    """Convert a template result for JSON serialization."""
    return asdict(result)
