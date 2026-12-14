import json
from datetime import date, datetime

import httpx

from radarauditor.collectors.transport import USER_AGENT, send
from radarauditor.errors import CollectionError

CDX_ENDPOINT = "https://web.archive.org/cdx/search/cdx"
REQUEST_TIMEOUT_SECONDS = 30
TIMESTAMP_DATE_DIGITS = 8
SOURCE_NAME = "Wayback Machine"


async def first_capture(domain: str) -> date | None:
    params = {"url": domain, "output": "json", "fl": "timestamp", "limit": "1"}
    async with httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}
    ) as client:
        response = await send(client, "GET", CDX_ENDPOINT, source=SOURCE_NAME, params=params)
    return parse_first_capture(response.text)


def parse_first_capture(body: str) -> date | None:
    if not body.strip():
        return None
    try:
        rows = json.loads(body)
    except ValueError as error:
        raise CollectionError(f"{SOURCE_NAME} answer is not JSON") from error
    if not isinstance(rows, list):
        raise CollectionError(f"{SOURCE_NAME} answer is not a capture list")
    if len(rows) < 2:
        return None
    capture = rows[1]
    if not isinstance(capture, list) or not capture or not isinstance(capture[0], str):
        raise CollectionError(f"{SOURCE_NAME} capture row is malformed")
    try:
        return datetime.strptime(capture[0][:TIMESTAMP_DATE_DIGITS], "%Y%m%d").date()
    except ValueError as error:
        raise CollectionError(f"{SOURCE_NAME} timestamp {capture[0]!r} is malformed") from error
