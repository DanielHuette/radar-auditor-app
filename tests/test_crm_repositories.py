from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from conftest import CUSTOMER_ID, FIXED_TIME
from postgrest import APIError
from test_report_repositories import RecordingQuery

from radarauditor.config import Settings
from radarauditor.db import repositories as repositories_module
from radarauditor.db.models import OptimizationChange, OptimizationChangeStatus
from radarauditor.db.repositories import Repositories
from radarauditor.errors import StorageError

QUOTE_ID = UUID("00000000-0000-4000-8000-0000000000a1")
ORDER_ID = UUID("00000000-0000-4000-8000-0000000000b1")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake = MagicMock()
    monkeypatch.setattr(repositories_module, "create_client", MagicMock(return_value=fake))
    return fake


def test_crm_reads_go_to_schema_crm_once(client: MagicMock, settings: Settings) -> None:
    crm = client.schema.return_value
    crm.table.return_value = RecordingQuery(
        [
            {
                "id": str(QUOTE_ID),
                "number": "AN-2026-0012",
                "customer_id": str(uuid4()),
                "status": "sent",
                "net": "100",
                "vat": "19",
                "gross": "119",
                "deal_id": None,
            }
        ]
    )
    repositories = Repositories(settings)

    quote = repositories.crm_quote(QUOTE_ID)
    repositories.crm_quote(QUOTE_ID)

    assert quote.number == "AN-2026-0012"
    client.schema.assert_called_once_with("crm")
    crm.table.assert_called_with("quotes")
    client.table.assert_not_called()


def test_missing_crm_row_is_a_storage_error(client: MagicMock, settings: Settings) -> None:
    client.schema.return_value.table.return_value = RecordingQuery([])

    with pytest.raises(StorageError, match="no row in crm.orders"):
        Repositories(settings).crm_order(ORDER_ID)


def test_quote_items_are_ordered_by_position(client: MagicMock, settings: Settings) -> None:
    query = RecordingQuery([])
    client.schema.return_value.table.return_value = query

    Repositories(settings).crm_quote_items(QUOTE_ID)

    assert ("eq", ("quote_id", str(QUOTE_ID))) in query.calls
    assert ("order", ("position",)) in query.calls


def test_wordpress_password_is_read_only_when_stored(client: MagicMock, settings: Settings) -> None:
    client.table.return_value = RecordingQuery([{"wordpress_app_password_encrypted": "ab cd"}])
    password = Repositories(settings).wordpress_password(CUSTOMER_ID)
    assert password is not None and password.get_secret_value() == "ab cd"

    client.table.return_value = RecordingQuery([{"wordpress_app_password_encrypted": " "}])
    assert Repositories(settings).wordpress_password(CUSTOMER_ID) is None


def test_replace_draft_changes_deletes_only_drafts(client: MagicMock, settings: Settings) -> None:
    delete = RecordingQuery([])
    insert = RecordingQuery([])
    client.table.side_effect = [delete, insert]
    draft = OptimizationChange(
        id=uuid4(),
        order_id=ORDER_ID,
        audit_id=None,
        check_id="b3",
        target="manual:x",
        before=None,
        after="y",
        status=OptimizationChangeStatus.DRAFT,
        error=None,
        created_at=FIXED_TIME,
        decided_at=None,
        applied_at=None,
    )

    Repositories(settings).replace_draft_changes(ORDER_ID, None, [draft])

    assert ("eq", ("status", "draft")) in delete.calls
    assert ("is_", ("audit_id", "null")) in delete.calls
    rows = insert.calls[0][1][0]
    assert rows[0]["target"] == "manual:x"
    assert "applied_at" not in rows[0]


def test_replace_draft_changes_keeps_the_drafts_of_other_audits(
    client: MagicMock, settings: Settings
) -> None:
    delete = RecordingQuery([])
    client.table.side_effect = [delete]
    audit_id = uuid4()

    Repositories(settings).replace_draft_changes(ORDER_ID, audit_id, [])

    assert ("eq", ("order_id", str(ORDER_ID))) in delete.calls
    assert ("eq", ("audit_id", str(audit_id))) in delete.calls


def test_finish_change_updates_only_an_approved_change(
    client: MagicMock, settings: Settings
) -> None:
    query = RecordingQuery([])
    client.table.return_value = query
    change_id = uuid4()

    Repositories(settings).finish_change(change_id, OptimizationChangeStatus.APPLIED)

    values = query.calls[0][1][0]
    assert values["status"] == "applied"
    assert "applied_at" in values
    assert ("eq", ("status", "approved")) in query.calls


def test_a_refusal_of_the_database_keeps_its_own_reason(
    client: MagicMock, settings: Settings
) -> None:
    refusal = APIError({"message": "Angebot nicht gefunden.", "code": "22023"})
    client.rpc.return_value = RecordingQuery(refusal)

    with pytest.raises(StorageError) as caught:
        Repositories(settings).claim_prospect_search()

    assert caught.value.reason == "Angebot nicht gefunden."


def test_an_error_postgres_raised_itself_has_no_reason_to_show(
    client: MagicMock, settings: Settings
) -> None:
    error = APIError(
        {"message": 'value "10000000000" is out of range for type integer', "code": "22003"}
    )
    client.rpc.return_value = RecordingQuery(error)

    with pytest.raises(StorageError) as caught:
        Repositories(settings).claim_prospect_search()

    assert caught.value.reason is None
