import json
import logging
from decimal import Decimal
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel

from radarauditor.collectors.identity import names_agree
from radarauditor.collectors.listings import (
    SEARCH_RUN_TIMEOUT_SECONDS,
    Target,
    absent,
    entry_matches,
    listed,
    run_apify,
    search_results,
    text_of,
)
from radarauditor.collectors.patterns import collapse_whitespace, parse_http_url, site_key
from radarauditor.collectors.quota import SourceGate
from radarauditor.collectors.snapshot import (
    DAS_OERTLICHE,
    GELBE_SEITEN,
    DirectoryEntry,
    DirectoryHit,
)
from radarauditor.collectors.social_search import (
    GOOGLE_SEARCH_ACTOR,
    SEARCH_COUNTRY,
    SEARCH_LANGUAGE,
)
from radarauditor.collectors.transport import send
from radarauditor.config import Settings
from radarauditor.errors import CollectionError

logger = logging.getLogger(__name__)

GELBE_SEITEN_SERVICE = "directory_search"
GELBE_SEITEN_ROUTE = "gelbe_seiten"
DAS_OERTLICHE_ROUTE = "das_oertliche"
GELBE_SEITEN_SITE = "gelbeseiten.de"
GELBE_SEITEN_ENTRY_PATH = "/gsbiz/"
GELBE_SEITEN_MAX_SEARCHES = 2
GELBE_SEITEN_MAX_PAGES = 4
DAS_OERTLICHE_URL = "https://www.dasoertliche.de/"
DAS_OERTLICHE_NO_HITS_STATUS = 410
DAS_OERTLICHE_NO_HITS_TEXT = "konnten keinen treffer finden"
SEARCH_START_USD = Decimal("0.00005")
SEARCH_PAGE_USD = Decimal("0.0045")


class ListedPage(BaseModel):
    url: str | None
    entry: DirectoryEntry


def gelbe_seiten_cost_usd() -> Decimal:
    return SEARCH_START_USD + GELBE_SEITEN_MAX_SEARCHES * SEARCH_PAGE_USD


def gelbe_seiten_terms(target: Target) -> list[str]:
    terms = [f'site:{GELBE_SEITEN_SITE} "{target.name}" {target.city}']
    if target.domain:
        terms.append(f'site:{GELBE_SEITEN_SITE} "{target.domain}"')
    return terms


def gelbe_seiten_pages(results: list[dict[str, Any]], target: Target) -> list[str]:
    titles: dict[str, str | None] = {}
    for result in results:
        url = text_of(result.get("url"))
        if url is None:
            continue
        parts = urlsplit(url)
        if site_key(parts.hostname or "") != GELBE_SEITEN_SITE:
            continue
        if parts.path.startswith(GELBE_SEITEN_ENTRY_PATH):
            titles.setdefault(
                f"https://www.{GELBE_SEITEN_SITE}{parts.path}", text_of(result.get("title"))
            )
    ordered = sorted(titles, key=lambda url: not names_agree(target.name, titles[url]))
    return ordered[:GELBE_SEITEN_MAX_PAGES]


def gelbe_seiten_entry(html: str) -> DirectoryEntry | None:
    soup = BeautifulSoup(html, "lxml")
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.get_text())
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("address"), dict):
            continue
        address = data["address"]
        town = " ".join(
            part
            for part in (
                text_of(address.get("postalCode")),
                text_of(address.get("addressLocality")),
            )
            if part
        )
        line = ", ".join(part for part in (text_of(address.get("streetAddress")), town) if part)
        return DirectoryEntry(
            name=text_of(data.get("name")),
            address=line or None,
            phone=text_of(data.get("telephone")),
            website=text_of(data.get("sameAs")),
        )
    return None


async def find_gelbe_seiten(
    client: httpx.AsyncClient, settings: Settings, gate: SourceGate, target: Target
) -> DirectoryHit:
    terms = gelbe_seiten_terms(target)
    payload: dict[str, object] = {
        "queries": "\n".join(terms),
        "maxPagesPerQuery": 1,
        "countryCode": SEARCH_COUNTRY,
        "languageCode": SEARCH_LANGUAGE,
    }
    items = await run_apify(
        client,
        settings,
        gate,
        GOOGLE_SEARCH_ACTOR,
        payload,
        GELBE_SEITEN_SERVICE,
        len(terms),
        SEARCH_RUN_TIMEOUT_SECONDS,
    )
    answers = search_results(items)
    if not answers:
        raise CollectionError("Gelbe Seiten: Die Google-Suche hat keine Antwort geliefert")
    pages = gelbe_seiten_pages([row for rows in answers.values() for row in rows], target)
    read: list[ListedPage] = []
    failures: list[str] = []
    for url in pages:
        try:
            response = await send(client, "GET", url, source=GELBE_SEITEN)
        except CollectionError as error:
            logger.warning("Gelbe Seiten entry %s could not be read: %s", url, error)
            failures.append(str(error))
            continue
        entry = gelbe_seiten_entry(response.text)
        if entry is None:
            failures.append(f"{url} nennt keine Firmendaten")
            continue
        read.append(ListedPage(url=url, entry=entry))
    hit = _hit(GELBE_SEITEN, read, target, " | ".join(terms))
    if failures and not hit.found:
        raise CollectionError(f"Gelbe Seiten: Einträge nicht lesbar ({'; '.join(failures)})")
    return hit


def das_oertliche_entries(html: str) -> list[ListedPage]:
    soup = BeautifulSoup(html, "lxml")
    entries: list[ListedPage] = []
    for block in soup.select("div.hit"):
        link = block.select_one("h2 a")
        if link is None:
            continue
        href = link.get("href")
        address = block.select_one("address")
        phone = block.select_one(".phoneblock span")
        entries.append(
            ListedPage(
                url=urljoin(DAS_OERTLICHE_URL, href) if isinstance(href, str) else None,
                entry=DirectoryEntry(
                    name=_name(link),
                    address=_address(address),
                    phone=_phone(phone),
                ),
            )
        )
    return entries


def _name(link: Tag) -> str | None:
    return collapse_whitespace(link.get_text(" ")).rstrip("* ").strip() or None


def _address(address: Tag | None) -> str | None:
    if address is None:
        return None
    for line_break in address.find_all("br"):
        line_break.replace_with(", ")
    parts = [collapse_whitespace(part) for part in address.get_text().split(",")]
    return ", ".join(part for part in parts if part) or None


def _phone(phone: Tag | None) -> str | None:
    if phone is None:
        return None
    return collapse_whitespace(phone.get_text(" ")).removeprefix("Tel.").strip() or None


async def find_das_oertliche(client: httpx.AsyncClient, target: Target) -> DirectoryHit:
    response = await send(
        client,
        "GET",
        DAS_OERTLICHE_URL,
        source=DAS_OERTLICHE,
        accepted_statuses=frozenset({DAS_OERTLICHE_NO_HITS_STATUS}),
        params={"form_name": "search_nat", "action": "43", "kw": target.name, "ci": target.city},
    )
    entries = das_oertliche_entries(response.text)
    if not entries and DAS_OERTLICHE_NO_HITS_TEXT not in response.text.casefold():
        raise CollectionError("Das Örtliche: Die Trefferliste ist nicht lesbar")
    return _hit(DAS_OERTLICHE, entries, target, f"{target.name}, {target.city}")


def _hit(directory: str, pages: list[ListedPage], target: Target, searched: str) -> DirectoryHit:
    entries = [page.entry for page in pages]
    for page in pages:
        if entry_matches(target, page.entry):
            url = page.url if page.url and parse_http_url(page.url) else None
            entry = page.entry
            return listed(
                directory,
                url,
                entry.name,
                entry.address,
                entry.phone,
                len(pages),
                searched,
                entries,
            )
    return absent(directory, len(pages), searched, entries)
