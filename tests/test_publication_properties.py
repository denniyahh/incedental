"""Property controls for publication authority invariants."""

from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import given, settings
from hypothesis import strategies as st

from incedental.authority import record_repository_policy, resolve_authority
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction

ISSUE_ID = "property-issue"
REPOSITORY = "example/project"


def _prepared_store(path: Path) -> None:
    connection = open_intake_db(path)
    with write_transaction(connection):
        initialize_schema(connection)
        connection.execute(
            """
            INSERT OR IGNORE INTO issues (
                issue_id, target_name, operation, diagnostic_component,
                diagnostic_condition, created_at
            ) VALUES (?, 'example-lib', 'build', 'resolver', 'missing', '2026-12-23T00:00:00Z')
            """,
            (ISSUE_ID,),
        )
    connection.close()
    record_repository_policy(
        path,
        issue_id=ISSUE_ID,
        repository=REPOSITORY,
        ownership="personal",
        filing_permitted=True,
        commenting_permitted=False,
        remediation_permitted=True,
        destination=REPOSITORY,
        rule_source="https://example.invalid/contributing",
        rule_revision="property-policy-r1",
        template_required=False,
        attribution_section="### Attribution",
        attribution_fields={"Introduced by": "example-author"},
    )


@settings(max_examples=12, deadline=None)
@given(
    actor=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="._-"),
        min_size=1,
        max_size=32,
    ),
    reference=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="._-"),
        min_size=1,
        max_size=32,
    ),
)
def test_caller_audit_text_never_supplies_task_authority(actor: str, reference: str) -> None:
    with TemporaryDirectory() as directory:
        db = Path(directory) / "private" / "intake.sqlite3"
        db.parent.mkdir(mode=0o700)
        _prepared_store(db)

        result = resolve_authority(
            db,
            issue_id=ISSUE_ID,
            grant_id=None,
            caller_actor=actor,
            caller_reference=reference,
        )

        assert result.status == "blocked"
        assert result.reason_code == "task_grant_required"
        connection = open_intake_db(db)
        assert connection.execute("SELECT COUNT(*) FROM task_grants").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM publication_actions").fetchone() == (0,)
        connection.close()
