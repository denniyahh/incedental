"""Generated coverage for the intake decision scope contract."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hypothesis import given
from hypothesis import strategies as st
from test_intake_matching import _payload, _record_policy, _seed_issue, _submit


@given(
    release=st.integers(min_value=1, max_value=999),
    revision=st.integers(min_value=1, max_value=0xFFFFFF),
    changed=st.sampled_from(("different version", "different revision", "missing revision")),
)
def test_suppression_requires_matching_decision_coordinates(
    release: int, revision: int, changed: str
) -> None:
    version = f"1.{release}.0"
    commit = f"{revision:040x}"
    changed_version = f"1.{release + 1}.0" if changed == "different version" else version
    changed_revision: str | None
    match changed:
        case "different revision":
            changed_revision = f"{revision + 1:040x}"
        case "missing revision":
            changed_revision = None
        case _:
            changed_revision = commit

    with TemporaryDirectory() as directory, patch.dict("os.environ", {"PATH": ""}):
        root = Path(directory)
        db = root / "scoped" / "intake.sqlite3"
        _seed_issue(db, "issue-scoped", applicability=(("scope", version, commit, False),))
        decision_id = _record_policy(db, "issue-scoped", applicability_ids=["scope"])
        code, covered, _, stderr = _submit(
            root, db, _payload("covered", version=version, revision=commit)
        )
        assert code == 0 and stderr == b"" and covered is not None
        assert covered["status"] == "recurrence"
        policy = covered["policy_snapshot"]
        assert isinstance(policy, dict)
        assert policy["decision_id"] == decision_id
        assert policy["suppress"] is True

        code, uncovered, _, stderr = _submit(
            root, db, _payload("uncovered", version=changed_version, revision=changed_revision)
        )
        assert code == 0 and stderr == b"" and uncovered is not None
        assert uncovered["status"] == "pending"
        assert "policy_snapshot" not in uncovered


@given(release=st.integers(min_value=0, max_value=999))
def test_located_fix_preserves_reassessment_when_observation_has_no_coordinates(
    release: int,
) -> None:
    affected_version = f"1.{release}.0"
    with TemporaryDirectory() as directory, patch.dict("os.environ", {"PATH": ""}):
        root = Path(directory)
        db = root / "fixed" / "intake.sqlite3"
        _seed_issue(db, "issue-fixed", version=affected_version)
        decision_id = _record_policy(db, "issue-fixed", disposition="fixed", guidance=None)
        code, covered, _, stderr = _submit(root, db, _payload("covered", version=affected_version))
        assert code == 0 and stderr == b"" and covered is not None
        assert covered["status"] == "recurrence"

        code, unknown, _, stderr = _submit(root, db, _payload("unknown", version=None))
        assert code == 0 and stderr == b"" and unknown is not None
        assert unknown["status"] == "pending"
        assert unknown["pending_reason"] == "material_change"
        prior = unknown["prior_decision"]
        assert isinstance(prior, dict)
        assert prior["decision_id"] == decision_id
        assert prior["change_codes"] == ["applicability_changed"]
