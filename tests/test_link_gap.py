from typing import Any

import pytest

from radarauditor.collectors import link_gap


def _item(domain: str, rank: int | None = 100) -> dict[str, Any]:
    return {
        "domain_intersection": {
            "1": {"type": "backlinks_domain_intersection", "target": domain, "rank": rank}
        }
    }


def test_referring_domains_read_target_and_rank() -> None:
    items = [
        _item("handwerk-muenster.de", 320),
        _item("www.Innung.de", None),
        {"domain_intersection": {}},
        {},
    ]

    assert link_gap.referring_domains(items) == [("handwerk-muenster.de", 320), ("innung.de", None)]


def test_competitor_domains_skip_own_site_doubles_and_empty() -> None:
    websites = [
        "https://www.mein-betrieb.de/",
        None,
        "https://rivale.de/kontakt",
        "http://rivale.de",
        "https://b.de",
        "https://c.de",
        "https://d.de",
    ]

    assert link_gap.competitor_domains("mein-betrieb.de", websites) == ["rivale.de", "b.de", "c.de"]


def test_merge_ranks_domains_linking_to_more_competitors_first() -> None:
    merged = link_gap.merge(
        "mein-betrieb.de",
        {
            "a.de": [("verband.de", 100), ("blog.de", 900), ("mein-betrieb.de", 50), ("b.de", 10)],
            "b.de": [("verband.de", 100)],
        },
    )

    assert [(item.domain, item.competitors) for item in merged] == [
        ("verband.de", ["a.de", "b.de"]),
        ("blog.de", ["a.de"]),
    ]


class FakeClient:
    def __init__(self, answers: dict[str, list[dict[str, Any]]]) -> None:
        self.answers = answers
        self.tasks: list[dict[str, Any]] = []

    async def post(self, path: str, task: dict[str, Any]) -> list[dict[str, Any]]:
        assert path == link_gap.LINK_GAP_PATH
        self.tasks.append(task)
        return [{"items": self.answers[task["targets"]["1"]]}]


async def test_one_request_per_competitor_excluding_the_own_site() -> None:
    client = FakeClient(
        {"a.de": [_item("verband.de")], "b.de": [_item("verband.de"), _item("presse.de", 5)]}
    )

    found = await link_gap.link_opportunities(client, "mein-betrieb.de", ["a.de", "b.de"])

    assert [task["exclude_targets"] for task in client.tasks] == [
        ["mein-betrieb.de"],
        ["mein-betrieb.de"],
    ]
    assert [item.domain for item in found] == ["verband.de", "presse.de"]


@pytest.mark.parametrize("answer", [[], [{"items": None}]])
async def test_an_empty_answer_gives_no_opportunities(answer: list[dict[str, Any]]) -> None:
    class Empty(FakeClient):
        async def post(self, path: str, task: dict[str, Any]) -> list[dict[str, Any]]:
            return answer

    assert await link_gap.link_opportunities(Empty({}), "x.de", ["a.de"]) == []
