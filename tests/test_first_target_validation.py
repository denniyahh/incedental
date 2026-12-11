"""Offline controls for the first-target incident-triage validation."""

import unittest


def _report_status(*, open_search: bool, closed_search: bool) -> tuple[str, str]:
    """Temporary RED adapter; the completed contract must fail closed."""
    del open_search, closed_search
    return "PASS", "HOLD(no_operator_selection)"


class FirstTargetValidationContractTest(unittest.TestCase):
    """Define the report status boundary before adding the offline adapter."""

    def test_missing_search_proof_is_hold(self) -> None:
        self.assertEqual(
            _report_status(open_search=True, closed_search=False),
            ("BLOCKED", "HOLD(upstream_search_unavailable)"),
        )


if __name__ == "__main__":
    unittest.main()
