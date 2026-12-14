import logging
from typing import Any

import httpx

from radarauditor.collectors.access import account_of
from radarauditor.collectors.transport import send
from radarauditor.optimization.targets import ProfileField

logger = logging.getLogger(__name__)

LOCATION_URL = "https://mybusinessbusinessinformation.googleapis.com/v1/{location}"
REPLY_URL = "https://mybusiness.googleapis.com/v4/{account}/{location}/reviews/{review}/reply"
REQUEST_TIMEOUT_SECONDS = 30
SOURCE = "Business Profile"


def profile_patch(field: ProfileField, value: str) -> tuple[str, dict[str, Any]]:
    if field is ProfileField.NAME:
        return "title", {"title": value}
    if field is ProfileField.DESCRIPTION:
        return "profile.description", {"profile": {"description": value}}
    if field is ProfileField.PHONE:
        return "phoneNumbers.primaryPhone", {"phoneNumbers": {"primaryPhone": value}}
    if field is ProfileField.WEBSITE:
        return "websiteUri", {"websiteUri": value}
    raise ValueError(f"{field.value} is not a location field")


async def _call(method: str, url: str, token: str, **arguments: Any) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        await send(client, method, url, source=SOURCE, headers=headers, **arguments)


async def update_field(token: str, location_name: str, field: ProfileField, value: str) -> None:
    mask, body = profile_patch(field, value)
    url = LOCATION_URL.format(location=location_name)
    await _call("PATCH", url, token, params={"updateMask": mask}, json=body)
    logger.info("Business Profile %s updated: %s", location_name, mask)


async def reply_to_review(token: str, location_name: str, review_id: str, reply: str) -> None:
    account = await account_of(token, location_name)
    url = REPLY_URL.format(account=account, location=location_name, review=review_id)
    await _call("PUT", url, token, json={"comment": reply})
    logger.info("Business Profile %s: replied to review %s", location_name, review_id)
