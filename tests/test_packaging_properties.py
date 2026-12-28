"""Generated coverage for the lockfile's artifact origin rule."""

import json

from hypothesis import given
from hypothesis import strategies as st
from test_packaging import _foreign_artifacts


@given(
    kind=st.sampled_from(("wheels", "sdist")),
    scheme=st.sampled_from(("http", "https")),
    host=st.sampled_from(
        ("files.pythonhosted.org", "files.pythonhosted.org.example.invalid", "pypi.org")
    ),
    filename=st.from_regex(r"[a-z][a-z0-9-]{0,20}", fullmatch=True),
)
def test_locked_artifacts_require_the_pypi_https_origin(
    kind: str, scheme: str, host: str, filename: str
) -> None:
    url = f"{scheme}://{host}/packages/{filename}"
    artifact = f"{{ url = {json.dumps(url)} }}"
    value = f"[{artifact}]" if kind == "wheels" else artifact
    lock_text = f'[[package]]\nname = "a"\n{kind} = {value}\n'
    expected = [] if (scheme, host) == ("https", "files.pythonhosted.org") else [f"a: {url}"]
    assert _foreign_artifacts(lock_text) == expected
