from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx

from radarauditor.collectors.apify import run_actor
from radarauditor.collectors.identity import compare_features, identity, names_agree
from radarauditor.collectors.patterns import collapse_whitespace, host_of, parse_http_url
from radarauditor.collectors.quota import SourceGate
from radarauditor.collectors.snapshot import DirectoryEntry, DirectoryHit
from radarauditor.config import Settings
from radarauditor.db.app_settings import Source
from radarauditor.errors import CollectionError

APPLE_ACTOR = "zen-studio~apple-maps-scraper-pro"
BING_ACTOR = "karamelo~bing-maps-scraper"
APPLE_SERVICE = "apple_maps"
BING_SERVICE = "bing_maps"
APPLE_NAME = "Apple Business Connect"
BING_NAME = "Bing Places"
APPLE_ROUTE = "apple_maps"
BING_ROUTE = "bing_maps"
MAPS_MAX_RESULTS = 8
SEARCH_RUN_TIMEOUT_SECONDS = 150
MAPS_RUN_TIMEOUT_SECONDS = 170
REQUEST_TIMEOUT_SECONDS = 20
APPLE_START_USD = Decimal("0.02")
APPLE_PLACE_USD = Decimal("0.004")
BING_START_USD = Decimal("0.005")
BING_RESULT_USD = Decimal("0.0005")
NO_TOKEN = "Der Apify-Zugang fehlt, APIFY_TOKEN ist nicht gesetzt"
APIFY_OFF = "Apify ist in den Einstellungen ausgeschaltet"
CAP_REACHED = "Apify: Tages- oder Monatslimit erreicht"


@dataclass(frozen=True)
class Target:
    name: str
    city: str
    street: str | None = None
    postal_code: str | None = None
    phone: str | None = None
    website: str | None = None

    @property
    def domain(self) -> str | None:
        return host_of(self.website)

    @property
    def location_text(self) -> str:
        parts = [self.street, " ".join(p for p in (self.postal_code, self.city) if p)]
        return ", ".join(part for part in parts if part) or self.city


@dataclass(frozen=True)
class RouteStatus:
    route: str
    ok: bool | None
    reason: str | None = None


@dataclass
class ListingResult:
    hits: list[DirectoryHit] = field(default_factory=list)
    routes: list[RouteStatus] = field(default_factory=list)


def business_matches(
    target: Target, *, name: str | None, website: str | None, phone: str | None, address: str | None
) -> bool:
    own = identity(
        name=target.name,
        website=target.website,
        phone=target.phone,
        street=target.street,
        postal_code=target.postal_code,
    )
    entry = identity(name=name, website=website, phone=phone, address=address)
    by_features = compare_features(own, entry)
    if by_features is not None:
        return by_features
    if not names_agree(target.name, name):
        return False
    text = (address or "").casefold()
    if target.postal_code:
        return target.postal_code in text
    return bool(target.city) and target.city.casefold() in text


def listed(
    directory: str,
    url: str | None,
    name: str | None,
    address: str | None,
    phone: str | None,
    delivered: int | None = None,
    search_text: str | None = None,
    entries: list[DirectoryEntry] | None = None,
) -> DirectoryHit:
    return DirectoryHit(
        directory=directory,
        found=True,
        listing_url=parse_http_url(url) if url else None,
        name=name,
        address=address,
        phone=phone,
        delivered=delivered,
        search_text=search_text,
        entries=entries,
    )


def absent(
    directory: str,
    delivered: int | None = None,
    search_text: str | None = None,
    entries: list[DirectoryEntry] | None = None,
) -> DirectoryHit:
    return DirectoryHit(
        directory=directory,
        found=False,
        listing_url=None,
        name=None,
        address=None,
        phone=None,
        delivered=delivered,
        search_text=search_text,
        entries=entries,
    )


def text_of(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _apple_entry(item: dict[str, Any]) -> DirectoryEntry:
    address = item.get("address")
    return DirectoryEntry(
        name=text_of(item.get("name")),
        address=text_of(address.get("full")) if isinstance(address, dict) else None,
        phone=text_of(item.get("phoneFormatted")) or text_of(item.get("phone")),
        website=text_of(item.get("website")),
    )


def _bing_entry(item: dict[str, Any]) -> DirectoryEntry:
    address = text_of(item.get("address"))
    return DirectoryEntry(
        name=text_of(item.get("name")),
        address=address and address.replace(" · ", ", "),
        phone=text_of(item.get("phone_number")),
        website=text_of(item.get("website")) or text_of(item.get("domain")),
    )


def entry_matches(target: Target, entry: DirectoryEntry) -> bool:
    return business_matches(
        target,
        name=entry.name,
        website=entry.website,
        phone=entry.phone,
        address=entry.address,
    )


def apple_hit(items: list[dict[str, Any]], target: Target) -> DirectoryHit:
    searched = f"{target.name}, {target.location_text}"
    entries = [_apple_entry(item) for item in items]
    for item, entry in zip(items, entries, strict=True):
        if entry_matches(target, entry):
            return listed(
                APPLE_NAME,
                text_of(item.get("appleUrl")),
                entry.name,
                entry.address,
                entry.phone,
                len(items),
                searched,
                entries,
            )
    return absent(APPLE_NAME, len(items), searched, entries)


def bing_hit(items: list[dict[str, Any]], target: Target) -> DirectoryHit:
    searched = f"{target.name} {target.city}"
    entries = [_bing_entry(item) for item in items]
    for item, entry in zip(items, entries, strict=True):
        if entry_matches(target, entry):
            return listed(
                BING_NAME,
                text_of(item.get("listing_url")),
                entry.name,
                entry.address,
                entry.phone,
                len(items),
                searched,
                entries,
            )
    return absent(BING_NAME, len(items), searched, entries)


def _book(
    settings: Settings, gate: SourceGate, service: str, calls: int
) -> Callable[[Decimal], None]:
    def book(cost_usd: Decimal) -> None:
        gate.record_cost(
            Source.APIFY, cost_usd * settings.apify_eur_per_usd, service=service, calls=calls
        )

    return book


async def run_apify(
    client: httpx.AsyncClient,
    settings: Settings,
    gate: SourceGate,
    actor: str,
    payload: dict[str, object],
    service: str,
    calls: int,
    timeout: int,
) -> list[dict[str, Any]]:
    if gate.acquire_up_to(Source.APIFY, 1) < 1 or settings.apify_token is None:
        raise CollectionError(CAP_REACHED)
    return await run_actor(
        client,
        settings.apify_token,
        actor,
        payload,
        timeout,
        _book(settings, gate, service, calls),
        step="listings",
    )


async def find_apple(
    client: httpx.AsyncClient, settings: Settings, gate: SourceGate, target: Target
) -> DirectoryHit:
    payload: dict[str, object] = {
        "searchQueries": [
            {"query": target.name, "location": target.location_text, "maxResults": MAPS_MAX_RESULTS}
        ],
        "countryCode": "DE",
        "language": "de-DE",
    }
    items = await run_apify(
        client, settings, gate, APPLE_ACTOR, payload, APPLE_SERVICE, 1, MAPS_RUN_TIMEOUT_SECONDS
    )
    return apple_hit(items, target)


async def find_bing(
    client: httpx.AsyncClient, settings: Settings, gate: SourceGate, target: Target
) -> DirectoryHit:
    payload: dict[str, object] = {
        "query": f"{target.name} {target.city} Deutschland",
        "maxLeads": MAPS_MAX_RESULTS,
    }
    items = await run_apify(
        client, settings, gate, BING_ACTOR, payload, BING_SERVICE, 1, MAPS_RUN_TIMEOUT_SECONDS
    )
    return bing_hit(items, target)


def search_results(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        query = item.get("searchQuery")
        results = item.get("organicResults")
        if item.get("#error") or not isinstance(query, dict) or not isinstance(results, list):
            continue
        term = query.get("term")
        if isinstance(term, str):
            found.setdefault(collapse_whitespace(term), []).extend(
                result for result in results if isinstance(result, dict)
            )
    return found
