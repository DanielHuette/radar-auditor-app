import asyncio
import time
from typing import Any

from radarauditor.collectors.google_ai_mode import AiModeAnswer, AiModeBatch, overview_answer
from radarauditor.collectors.paid_rankings import (
    GERMANY_LOCATION_CODE,
    LANGUAGE_CODE,
    Clock,
    DataForSeoClient,
    Sleep,
    run_tasks,
)
from radarauditor.errors import CollectionError

BING_PATH = "/v3/serp/bing/organic"
POST_PATH = f"{BING_PATH}/task_post"
OVERVIEW_TYPE = "ai_overview"
DEVICE = "desktop"
NO_ANSWER_REASON = "Bing showed no Copilot answer for this question"


async def ask_copilot(
    client: DataForSeoClient,
    questions: list[str],
    *,
    timeout_seconds: float,
    poll_seconds: float,
    sleep: Sleep = asyncio.sleep,
    clock: Clock = time.monotonic,
) -> AiModeBatch:
    tasks = [
        {
            "keyword": question,
            "location_code": GERMANY_LOCATION_CODE,
            "language_code": LANGUAGE_CODE,
            "device": DEVICE,
            "tag": str(index),
        }
        for index, question in enumerate(questions)
    ]
    batch = await run_tasks(
        client,
        BING_PATH,
        tasks,
        priority=None,
        repeat_failed=False,
        timeout_seconds=timeout_seconds,
        poll_seconds=poll_seconds,
        sleep=sleep,
        clock=clock,
    )
    answers: dict[int, AiModeAnswer] = {}
    failed = dict(batch.failed)
    for index, rows in batch.results.items():
        try:
            answer = overview_answer([_overviews_only(row) for row in rows])
        except CollectionError as error:
            failed[index] = str(error)
            continue
        if answer is None:
            failed[index] = NO_ANSWER_REASON
        else:
            answers[index] = answer
    return AiModeBatch(answers, failed)


def _overviews_only(row: dict[str, Any]) -> dict[str, Any]:
    items = row.get("items") or []
    overviews = [
        item for item in items if isinstance(item, dict) and item.get("type") == OVERVIEW_TYPE
    ]
    return {"items": overviews}
