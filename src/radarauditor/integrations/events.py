import logging

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from radarauditor.db.models import Event
from radarauditor.db.repositories import Repositories

logger = logging.getLogger(__name__)

EVENT_KINDS = (
    "customer.created",
    "audit.reported",
    "document.issued",
    "optimization.finished",
    "post.ready",
    "review.reply_ready",
)
TIMEOUT_SECONDS = 10.0
MAX_ATTEMPTS = 3


def is_transient(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500


@retry(
    retry=retry_if_exception(is_transient),
    stop=stop_after_attempt(MAX_ATTEMPTS),
    wait=wait_exponential(multiplier=1, max=10),
    reraise=True,
)
async def post_event(client: httpx.AsyncClient, endpoint: str, event: Event) -> None:
    response = await client.post(endpoint, json=event.model_dump(mode="json"))
    response.raise_for_status()


async def deliver_pending(repositories: Repositories, endpoint: str) -> int:
    events = repositories.pending_events()
    delivered = 0
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
        for event in events:
            try:
                await post_event(client, endpoint, event)
            except httpx.HTTPError as exc:
                logger.warning("Event %s (%s) not delivered: %s", event.id, event.kind, exc)
                continue
            repositories.mark_event_delivered(event.id)
            delivered += 1
    return delivered
