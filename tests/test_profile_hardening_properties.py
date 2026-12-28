"""Generated coverage for the oversized-input test's launch guard."""

from unittest.mock import patch

import test_profile_hardening as hardening
from hypothesis import example, given
from hypothesis import strategies as st


@example(without_limit=3, with_limit=0)
@example(without_limit=0, with_limit=0)
@example(without_limit=3, with_limit=3)
@given(
    without_limit=st.none() | st.integers(min_value=-128, max_value=255),
    with_limit=st.none() | st.integers(min_value=-128, max_value=255),
)
def test_enforcement_requires_a_successful_control_and_limited_refusal(
    without_limit: int | None, with_limit: int | None
) -> None:
    with patch.object(hardening, "_address_space_probe", side_effect=(without_limit, with_limit)):
        enforced = hardening._address_space_limit_is_enforced()

    assert enforced == ((without_limit, with_limit) == (3, 0))
