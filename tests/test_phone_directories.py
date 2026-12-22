import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx
from apify_fake import apify_post
from pydantic import SecretStr

from radarauditor.collectors import phone_directories
from radarauditor.collectors.listings import Target
from radarauditor.collectors.quota import SourceGate
from radarauditor.config import Settings
from radarauditor.errors import CollectionError

MUSTER = Target(
    name="Dachdeckerei Muster",
    city="Münster",
    street="Hiltruper Str. 210",
    postal_code="48165",
    phone="0251 123456",
    website="https://www.dachdeckerei-muster.de/",
)
SEARCH_URL = "https://api.apify.com/v2/acts/apify~google-search-scraper/run-sync-get-dataset-items"
ENTRY_URL = "https://www.gelbeseiten.de/gsbiz/170ddb77-28f0-45a5-87fb-126474a6dfee"
OERTLICHE_HITS = """
<div class="hitlist"><div class="hit " id="entry_1"><h2>
<a href="https://www.dasoertliche.de/?form_name=detail&amp;id=1" class="hitlnk_name">
 Dachdeckerei Anders<span class="textblue">&nbsp;*</span></a></h2>
<address> Weg 1 <br> 48153 M&uuml;nster, Geist<br> </address>
<div class="phoneblock"><span>Tel. 0251 78 74 01</span><span>Gratis anrufen!</span></div></div>
<div class="hit " id="entry_2"><h2>
<a href="https://www.dasoertliche.de/?form_name=detail&amp;id=2">Dachdeckerei Muster GmbH</a></h2>
<address> Hiltruper Str. 210 <br> 48165 M&uuml;nster, Hiltrup<br> </address>
<div class="phoneblock"><span>Tel. 0251 12 34 56</span></div></div></div>
"""


def _entry_page() -> str:
    data = {
        "@type": ["LocalBusiness"],
        "name": "Dachdeckerei Muster",
        "telephone": "0251 12 34 56",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "Hiltruper Str. 210",
            "postalCode": "48165",
            "addressLocality": "Münster",
        },
    }
    crumbs = {"@graph": [{"@type": "BreadcrumbList"}]}
    return "".join(
        f'<script type="application/ld+json">{json.dumps(item)}</script>' for item in (crumbs, data)
    )


def _answer(*urls: str) -> list[dict[str, Any]]:
    results = [{"url": url, "title": "Dachdeckerei Muster in 48165 Münster"} for url in urls]
    return [
        {"searchQuery": {"term": term}, "organicResults": results}
        for term in phone_directories.gelbe_seiten_terms(MUSTER)
    ]


@pytest.fixture
def settings(collector_settings: Settings) -> Settings:
    return collector_settings.model_copy(update={"apify_token": SecretStr("token")})


def test_the_price_covers_one_start_and_two_result_pages() -> None:
    assert phone_directories.gelbe_seiten_cost_usd() == Decimal("0.00905")
    assert len(phone_directories.gelbe_seiten_terms(MUSTER)) == 2
    without_site = Target(name="Muster", city="Münster")
    assert len(phone_directories.gelbe_seiten_terms(without_site)) == 1


def test_only_entry_pages_are_opened_and_the_named_one_comes_first() -> None:
    results = [
        {"url": "https://www.gelbeseiten.de/suche/dachdecker/muenster", "title": "Dachdecker"},
        {"url": "https://www.gelbeseiten.de/gsbiz/a", "title": "Anders"},
        {"url": "https://www.gelbeseiten.de/gsbiz/b?x=1", "title": "Dachdeckerei Muster GmbH"},
        {"url": "https://www.example.de/gsbiz/c", "title": "Dachdeckerei Muster"},
    ]
    assert phone_directories.gelbe_seiten_pages(results, MUSTER) == [
        "https://www.gelbeseiten.de/gsbiz/b",
        "https://www.gelbeseiten.de/gsbiz/a",
    ]


@respx.mock
async def test_the_entry_in_gelbe_seiten_is_read_with_address_and_phone(
    settings: Settings, open_gate: SourceGate
) -> None:
    apify_post(SEARCH_URL).mock(return_value=httpx.Response(201, json=_answer(ENTRY_URL)))
    respx.get(ENTRY_URL).respond(200, html=_entry_page())

    async with httpx.AsyncClient() as client:
        hit = await phone_directories.find_gelbe_seiten(client, settings, open_gate, MUSTER)

    assert (hit.directory, hit.found, hit.delivered) == ("Gelbe Seiten", True, 1)
    assert (hit.address, hit.phone) == ("Hiltruper Str. 210, 48165 Münster", "0251 12 34 56")
    assert str(hit.listing_url) == ENTRY_URL


@respx.mock
async def test_no_result_in_gelbe_seiten_is_no_entry(
    settings: Settings, open_gate: SourceGate
) -> None:
    apify_post(SEARCH_URL).mock(return_value=httpx.Response(201, json=_answer()))

    async with httpx.AsyncClient() as client:
        hit = await phone_directories.find_gelbe_seiten(client, settings, open_gate, MUSTER)

    assert (hit.found, hit.delivered, hit.answered) == (False, 0, True)
    assert hit.search_text is not None and "gelbeseiten.de" in hit.search_text


@respx.mock
async def test_an_unreadable_entry_page_is_a_failure_and_not_a_missing_entry(
    settings: Settings, open_gate: SourceGate
) -> None:
    apify_post(SEARCH_URL).mock(return_value=httpx.Response(201, json=_answer(ENTRY_URL)))
    respx.get(ENTRY_URL).respond(200, html="<p>leer</p>")

    async with httpx.AsyncClient() as client:
        with pytest.raises(CollectionError, match="nicht lesbar"):
            await phone_directories.find_gelbe_seiten(client, settings, open_gate, MUSTER)


@respx.mock
async def test_a_search_without_an_answer_is_a_failure(
    settings: Settings, open_gate: SourceGate
) -> None:
    apify_post(SEARCH_URL).mock(return_value=httpx.Response(201, json=[{"#error": True}]))

    async with httpx.AsyncClient() as client:
        with pytest.raises(CollectionError):
            await phone_directories.find_gelbe_seiten(client, settings, open_gate, MUSTER)


@respx.mock
async def test_the_entry_in_das_oertliche_is_read_from_the_hit_list() -> None:
    respx.get(url__startswith=phone_directories.DAS_OERTLICHE_URL).respond(200, html=OERTLICHE_HITS)

    async with httpx.AsyncClient() as client:
        hit = await phone_directories.find_das_oertliche(client, MUSTER)

    assert (hit.directory, hit.found, hit.delivered) == ("Das Örtliche", True, 2)
    assert (hit.address, hit.phone) == (
        "Hiltruper Str. 210, 48165 Münster, Hiltrup",
        "0251 12 34 56",
    )
    assert hit.entries is not None
    assert (hit.entries[0].name, hit.entries[0].address) == (
        "Dachdeckerei Anders",
        "Weg 1, 48153 Münster, Geist",
    )


@respx.mock
async def test_the_answer_without_hits_in_das_oertliche_is_no_entry() -> None:
    respx.get(url__startswith=phone_directories.DAS_OERTLICHE_URL).respond(
        410, html="<div>Leider konnten wir nichts lesen und konnten keinen Treffer finden.</div>"
    )

    async with httpx.AsyncClient() as client:
        hit = await phone_directories.find_das_oertliche(client, MUSTER)

    assert (hit.found, hit.delivered, hit.answered) == (False, 0, True)


@respx.mock
async def test_a_changed_page_of_das_oertliche_is_a_failure() -> None:
    respx.get(url__startswith=phone_directories.DAS_OERTLICHE_URL).respond(200, html="<p>neu</p>")

    async with httpx.AsyncClient() as client:
        with pytest.raises(CollectionError, match="nicht lesbar"):
            await phone_directories.find_das_oertliche(client, MUSTER)
