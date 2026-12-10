"""Local Issue Form rendering and containment checks."""

from incedental.config import Profile
from incedental.template import render_template


def _write_template(profile: Profile, template: str) -> None:
    assert profile.issue_template is not None
    profile.issue_template.parent.mkdir(parents=True, exist_ok=True)
    profile.issue_template.write_text(template, encoding="utf-8")


def test_render_template_input_section(loaded_profile: Profile) -> None:
    _write_template(
        loaded_profile,
        "name: Bug report\nbody:\n  - type: input\n    id: version\n"
        "    attributes:\n      label: Version\n",
    )
    result = render_template(loaded_profile)
    assert not result.fallback_used
    assert result.sections[0].id == "version"
    assert result.markdown_scaffold == "### Version\n"
