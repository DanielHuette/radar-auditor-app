from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
import respx
from tenacity import wait_none

from radarauditor.db.models import Event
from radarauditor.integrations import events
from radarauditor.integrations.events import deliver_pending, is_transient

ENDPOINT = "https://crm.example/hooks"


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(events.post_event.retry, "wait", wait_none())


def make_event(kind: str = "audit.reported") -> Event:
    return Event(
        id=uuid4(),
        kind=kind,
        payload={"customer_id": "c1", "month": "2026-10"},
        created_at=datetime(2026, 10, 1, tzinfo=UTC),
        delivered_at=None,
    )


@respx.mock
async def test_delivers_and_marks_events(fake_repositories: MagicMock) -> None:
    first, second = make_event(), make_event("audit.reported")
    fake_repositories.pending_events.return_value = [first, second]
    route = respx.post(ENDPOINT).mock(return_value=httpx.Response(204))

    delivered = await deliver_pending(fake_repositories, ENDPOINT)

    assert delivered == 2
    assert route.call_count == 2
    body = route.calls[0].request.content
    assert Event.model_validate_json(body) == first
    assert [c.args[0] for c in fake_repositories.mark_event_delivered.call_args_list] == [
        first.id,
        second.id,
    ]


@respx.mock
async def test_retries_server_errors(fake_repositories: MagicMock) -> None:
    fake_repositories.pending_events.return_value = [make_event()]
    route = respx.post(ENDPOINT).mock(
        side_effect=[httpx.Response(503), httpx.ConnectError("refused"), httpx.Response(200)]
    )

    assert await deliver_pending(fake_repositories, ENDPOINT) == 1
    assert route.call_count == 3


@respx.mock
async def test_gives_up_after_three_attempts(fake_repositories: MagicMock) -> None:
    fake_repositories.pending_events.return_value = [make_event()]
    route = respx.post(ENDPOINT).mock(return_value=httpx.Response(500))

    assert await deliver_pending(fake_repositories, ENDPOINT) == 0
    assert route.call_count == events.MAX_ATTEMPTS
    fake_repositories.mark_event_delivered.assert_not_called()


@respx.mock
async def test_client_errors_are_not_retried(fake_repositories: MagicMock) -> None:
    rejected, accepted = make_event(), make_event()
    fake_repositories.pending_events.return_value = [rejected, accepted]
    route = respx.post(ENDPOINT).mock(side_effect=[httpx.Response(422), httpx.Response(200)])

    assert await deliver_pending(fake_repositories, ENDPOINT) == 1
    assert route.call_count == 2
    fake_repositories.mark_event_delivered.assert_called_once_with(accepted.id)


async def test_nothing_pending(fake_repositories: MagicMock) -> None:
    assert await deliver_pending(fake_repositories, ENDPOINT) == 0


def test_is_transient() -> None:
    request = httpx.Request("POST", ENDPOINT)

    def status_error(code: int) -> httpx.HTTPStatusError:
        return httpx.HTTPStatusError(
            "status", request=request, response=httpx.Response(code, request=request)
        )

    assert is_transient(httpx.ConnectError("refused"))
    assert is_transient(httpx.ReadTimeout("slow"))
    assert is_transient(status_error(502))
    assert not is_transient(status_error(404))
    assert not is_transient(ValueError("other"))


def test_event_kinds_are_unique() -> None:
    assert len(set(events.EVENT_KINDS)) == len(events.EVENT_KINDS)
    assert {"audit.reported", "optimization.finished"} <= set(events.EVENT_KINDS)


def test_billing_is_no_event_of_the_radarauditor() -> None:
    assert "invoice.due" not in events.EVENT_KINDS
