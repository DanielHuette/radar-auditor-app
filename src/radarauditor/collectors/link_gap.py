from dataclasses import dataclass, field
from typing import Any, Protocol

from radarauditor.collectors.patterns import host_of

LINK_GAP_PATH = "/v3/backlinks/domain_intersection/live"
MAX_COMPETITORS = 3
ROWS_PER_COMPETITOR = 20
MAX_OPPORTUNITIES = 15


class Poster(Protocol):
    async def post(self, path: str, task: dict[str, Any]) -> list[dict[str, Any]]: ...


@dataclass
class LinkOpportunity:
    domain: str
    rank: int | None
    competitors: list[str] = field(default_factory=list)


def competitor_domains(own: str, websites: list[str | None]) -> list[str]:
    domains: list[str] = []
    for website in websites:
        domain = host_of(website)
        if domain is not None and domain != own and domain not in domains:
            domains.append(domain)
    return domains[:MAX_COMPETITORS]


def referring_domains(items: list[dict[str, Any]]) -> list[tuple[str, int | None]]:
    found: list[tuple[str, int | None]] = []
    for item in items:
        keyed = item.get("domain_intersection")
        if not isinstance(keyed, dict) or not keyed:
            continue
        first = keyed[min(keyed, key=str)]
        domain = host_of(first.get("target")) if isinstance(first, dict) else None
        if domain is None:
            continue
        rank = first.get("rank")
        found.append((domain, rank if isinstance(rank, int) else None))
    return found


def merge(
    own: str, per_competitor: dict[str, list[tuple[str, int | None]]]
) -> list[LinkOpportunity]:
    merged: dict[str, LinkOpportunity] = {}
    for competitor, domains in per_competitor.items():
        for domain, rank in domains:
            if domain == own or domain in per_competitor:
                continue
            opportunity = merged.setdefault(domain, LinkOpportunity(domain, rank))
            if competitor not in opportunity.competitors:
                opportunity.competitors.append(competitor)
    ranked = sorted(
        merged.values(), key=lambda item: (-len(item.competitors), -(item.rank or 0), item.domain)
    )
    return ranked[:MAX_OPPORTUNITIES]


async def link_opportunities(
    client: Poster, own: str, competitors: list[str]
) -> list[LinkOpportunity]:
    per_competitor: dict[str, list[tuple[str, int | None]]] = {}
    for competitor in competitors:
        result = await client.post(
            LINK_GAP_PATH,
            {
                "targets": {"1": competitor},
                "exclude_targets": [own],
                "limit": ROWS_PER_COMPETITOR,
                "order_by": ["1.rank,desc"],
                "backlinks_status_type": "live",
                "exclude_internal_backlinks": True,
            },
        )
        items = result[0].get("items") if result else None
        per_competitor[competitor] = referring_domains(items if isinstance(items, list) else [])
    return merge(own, per_competitor)
