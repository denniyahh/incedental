"""Local Issue Form rendering and containment checks."""

import json
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

import pytest

from incedental.config import Profile
from incedental.template import (
    MAX_TEMPLATE_BYTES,
    TemplateReadError,
    render_template,
    template_output,
)

INPUT_FORM = "body:\n  - type: input\n    id: version\n    attributes:\n      label: Version\n"


def _write_template(profile: Profile, template: str) -> None:
    assert profile.issue_template is not None
    profile.issue_template.parent.mkdir(parents=True, exist_ok=True)
    profile.issue_template.write_text(template, encoding="utf-8")


def test_render_template_input_section(loaded_profile: Profile) -> None:
    _write_template(loaded_profile, INPUT_FORM)
    result = render_template(loaded_profile)
    assert not result.fallback_used
    assert result.sections[0].id == "version"
    assert result.markdown_scaffold == "### Version\n"


@pytest.mark.parametrize(
    ("scalar", "label"),
    [
        ("It's broken # project's explanatory comment", "It's broken"),
        ("What broke # explanatory comment", "What broke"),
        ('"What broke # label text" # explanatory comment', "What broke # label text"),
        ("'It''s broken # label text' # explanatory comment", "It's broken # label text"),
    ],
)
def test_render_template_comments_after_label(
    loaded_profile: Profile, scalar: str, label: str
) -> None:
    _write_template(loaded_profile, INPUT_FORM.replace("label: Version", f"label: {scalar}"))
    result = render_template(loaded_profile)
    assert not result.fallback_used
    assert result.sections[0].label == label
    assert result.markdown_scaffold == f"### {label}\n"


def test_render_template_unsupported_field_uses_complete_fallback(loaded_profile: Profile) -> None:
    _write_template(
        loaded_profile,
        "body:\n  - type: input\n    id: version\n    attributes:\n      label: Version\n"
        "  - type: upload\n    attributes:\n      label: Upload\n",
    )
    result = None
    with suppress(TemplateReadError):
        result = render_template(loaded_profile)
    assert result is not None
    assert result.fallback_used
    assert result.fallback_reason == "unsupported_form"
    assert [section.label for section in result.sections] == [
        "Environment / Version",
        "What happened",
        "Expected behavior",
        "Steps to reproduce / Evidence",
    ]


def test_render_template_keeps_sections_and_unchecked_options(loaded_profile: Profile) -> None:
    _write_template(
        loaded_profile,
        """---
name: Bug # metadata
labels: [bug, "has, comma", 'it''s open']
body:
- type: markdown
  attributes:
    value: |-
      - type: upload
      # keep this within the banner
- type: input
  attributes:
    label: Channel
- type: textarea
  id: evidence
  attributes:
    label: Evidence
    render: shell
    placeholder: >-
      paste your
      logs here
  validations:
    required: true
- type: dropdown
  attributes:
    label: Version
    options:
      - stable
      - preview
    default: 0
- type: checkboxes
  attributes:
    label: Privacy
    options:
      - label: I confirm logs are redacted
        required: true
      - label: I can reproduce
""",
    )
    result = render_template(loaded_profile)
    assert not result.fallback_used
    assert result.default_labels == ("bug", "has, comma", "it's open")
    assert tuple(section.label for section in result.sections) == (
        "Channel",
        "Evidence",
        "Version",
        "Privacy",
    )
    assert result.sections[1].placeholder == "paste your logs here"
    checkbox = json.loads(json.dumps(template_output(result)))["sections"][-1]
    assert checkbox["options"] == ["I confirm logs are redacted", "I can reproduce"]
    assert checkbox["required_options"] == ["I confirm logs are redacted"]
    assert "### Evidence\n\n<!-- required -->\n\n```shell\n\n```" in result.markdown_scaffold
    assert result.markdown_scaffold.splitlines()[-2:] == [
        "- [ ] I confirm logs are redacted <!-- required -->",
        "- [ ] I can reproduce",
    ]


@pytest.mark.parametrize(
    "bad",
    [
        "  - type: upload\n    attributes:\n      label: Upload\n",
        "  - type: input\n    id: version\n    attributes:\n      label: Duplicate\n",
        "  - type: input\n    attributes: {label: Flow}\n",
        "  - type: input\n    attributes: &anchor\n      label: Anchor\n",
        "  - type: input\n    attributes: *anchor\n",
        "  - type: input\n    attributes: !tag\n      label: Tagged\n",
        "  - type: input\n    attributes:\n      label: 42\n",
        "  - type: input\n    attributes:\n      label: One\n      label: Two\n",
        "  - type: input\n\tattributes:\n      label: Tab\n",
        "---\nbody: []\n",
        "    attributes:\n       label: Broken indentation\n",
    ],
)
def test_render_template_rejects_partial_forms(loaded_profile: Profile, bad: str) -> None:
    _write_template(loaded_profile, INPUT_FORM + bad)
    result = render_template(loaded_profile)
    assert result.fallback_reason == "unsupported_form"
    assert "### Version" not in result.markdown_scaffold


def test_render_template_missing_and_omitted(loaded_profile: Profile) -> None:
    loaded_profile.local_checkout.mkdir()
    assert render_template(loaded_profile).fallback_reason == "missing"
    assert render_template(replace(loaded_profile, issue_template=None)).fallback_reason == (
        "not_configured"
    )


def test_render_template_legacy_markdown(loaded_profile: Profile) -> None:
    legacy = replace(loaded_profile, issue_template=loaded_profile.local_checkout / "issue.md")
    _write_template(legacy, "Private content that should not be read")
    result = render_template(legacy)
    assert result.fallback_reason == "legacy_markdown"
    assert "Private content" not in result.markdown_scaffold


def test_render_template_rejects_outside_symlink(loaded_profile: Profile, tmp_path: Path) -> None:
    assert loaded_profile.issue_template is not None
    outside = tmp_path / "outside.yml"
    outside.write_text(INPUT_FORM, encoding="utf-8")
    loaded_profile.issue_template.parent.mkdir(parents=True)
    loaded_profile.issue_template.symlink_to(outside)
    with pytest.raises(TemplateReadError, match="template escapes the checkout") as error:
        render_template(loaded_profile)
    assert str(outside) not in str(error.value)


def test_render_template_rejects_directory_target(loaded_profile: Profile) -> None:
    assert loaded_profile.issue_template is not None
    loaded_profile.issue_template.mkdir(parents=True)
    with pytest.raises(TemplateReadError, match="expected a regular template file"):
        render_template(loaded_profile)


def test_render_template_rejects_absent_checkout(loaded_profile: Profile) -> None:
    with pytest.raises(TemplateReadError, match="cannot resolve the template"):
        render_template(loaded_profile)


@pytest.mark.parametrize("extra", [0, 1])
def test_render_template_caps_reads(loaded_profile: Profile, extra: int) -> None:
    _write_template(
        loaded_profile, INPUT_FORM + "#" * (MAX_TEMPLATE_BYTES - len(INPUT_FORM) + extra)
    )
    if extra:
        with pytest.raises(TemplateReadError, match="cannot read the template as bounded UTF-8"):
            render_template(loaded_profile)
    else:
        assert not render_template(loaded_profile).fallback_used
