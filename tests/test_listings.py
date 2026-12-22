from typing import Any

import pytest

from radarauditor.collectors import listings
from radarauditor.collectors.listings import Target

KATJA = Target(
    name="Katja Karsch",
    city="Münster",
    street="Hauptstraße 5",
    postal_code="48143",
    phone="0251 123456",
    website="https://www.katjakarsch.de/",
)


def test_a_name_alone_is_not_the_business() -> None:
    assert not listings.business_matches(
        KATJA, name="Katja Karsch", website=None, phone=None, address="Hamburg"
    )


def test_name_with_postal_code_is_the_business() -> None:
    assert listings.business_matches(
        KATJA, name="Katja Karsch", website=None, phone=None, address="48143 Münster"
    )
    assert not listings.business_matches(
        KATJA, name="Katja Karsch", website=None, phone=None, address="20095 Münster"
    )


def test_another_street_with_the_same_name_is_another_business() -> None:
    assert not listings.business_matches(
        KATJA, name="Katja Karsch", website=None, phone=None, address="Weg 1, 48143 Münster"
    )
    assert listings.business_matches(
        KATJA,
        name="Katja Karsch",
        website=None,
        phone=None,
        address="Hauptstr. 5, 48143 Münster",
    )


def test_the_same_name_with_another_phone_or_domain_is_another_business() -> None:
    assert not listings.business_matches(
        KATJA, name="Katja Karsch", website=None, phone="040 999999", address="48143 Münster"
    )
    assert not listings.business_matches(
        KATJA,
        name="Katja Karsch",
        website="https://katja-karsch.com",
        phone=None,
        address="48143 Münster",
    )


def test_the_city_decides_only_when_no_postal_code_is_known() -> None:
    without_code = Target(name="Katja Karsch", city="Münster")
    assert listings.business_matches(
        without_code, name="Katja Karsch", website=None, phone=None, address="Weg 1, Münster"
    )
    assert not listings.business_matches(
        without_code, name="Katja Karsch", website=None, phone=None, address="Weg 1, Hamburg"
    )


@pytest.mark.parametrize("found", ["Katja", "Karsch", "Atelier", "Katja K"])
def test_a_name_that_is_only_a_part_of_ours_is_not_the_business(found: str) -> None:
    assert not listings.business_matches(
        KATJA, name=found, website=None, phone=None, address="Weg 1, 48143 Münster"
    )


def test_our_whole_name_with_further_words_is_the_business() -> None:
    assert listings.business_matches(
        KATJA,
        name="Atelier Katja Karsch Keramik",
        website=None,
        phone=None,
        address="48143 Münster",
    )


def test_a_hit_keeps_what_was_searched_and_how_many_entries_came_back() -> None:
    hit = listings.apple_hit([{"name": "Anders", "address": {"full": "Hamburg"}}], KATJA)
    assert (hit.found, hit.delivered) == (False, 1)
    assert hit.search_text is not None and "Katja Karsch" in hit.search_text
    empty = listings.bing_hit([], KATJA)
    assert (empty.found, empty.delivered) == (False, 0)
    assert empty.search_text is not None and "Münster" in empty.search_text


def test_every_delivered_apple_entry_is_kept_with_address_and_phone() -> None:
    items = [
        {
            "name": "Anders",
            "address": {"full": "Hamburg"},
            "phone": "040 123",
            "website": "https://a.de",
        },
        {"name": "  "},
        {"address": {"full": "ohne Namen"}},
        {"name": "Noch anders"},
    ]
    hit = listings.apple_hit(items, KATJA)
    assert hit.delivered == 4
    assert hit.entries is not None
    assert [entry.name for entry in hit.entries] == ["Anders", None, None, "Noch anders"]
    assert hit.entries[0].address == "Hamburg"
    assert hit.entries[0].phone == "040 123"
    assert hit.entries[2].address == "ohne Namen"


def test_every_delivered_bing_entry_is_kept_with_address_and_phone() -> None:
    items = [
        {"name": "Anders", "address": "Weg 1 · Hamburg", "phone_number": "040 123"},
        {"address": "ohne Namen"},
        {"name": "Noch anders"},
    ]
    hit = listings.bing_hit(items, KATJA)
    assert hit.delivered == 3
    assert hit.entries is not None
    assert [entry.name for entry in hit.entries] == ["Anders", None, "Noch anders"]
    assert hit.entries[0].address == "Weg 1, Hamburg"
    assert hit.entries[0].phone == "040 123"


def test_website_or_phone_alone_is_the_business() -> None:
    assert listings.business_matches(
        KATJA, name="Anders", website="https://katjakarsch.de/kontakt", phone=None, address=None
    )
    assert listings.business_matches(
        KATJA, name="Anders", website=None, phone="0251/123456", address=None
    )
    assert not listings.business_matches(
        KATJA, name="Anders", website="https://anders.de", phone="0251 999", address="Münster"
    )


def test_apple_hit_reads_the_matching_place() -> None:
    items: list[dict[str, Any]] = [
        {"name": "Katja Karsch", "address": {"full": "Hamburg"}},
        {
            "name": "Katja Karsch",
            "website": "https://www.katjakarsch.de",
            "phone": "0251 123456",
            "appleUrl": "https://maps.apple.com/place?auid=1",
            "address": {"full": "Hauptstraße 5, 48143 Münster"},
        },
    ]
    hit = listings.apple_hit(items, KATJA)
    assert hit.found
    assert hit.directory == listings.APPLE_NAME
    assert str(hit.listing_url) == "https://maps.apple.com/place?auid=1"
    assert not listings.apple_hit(items[:1], KATJA).found
    assert not listings.apple_hit([], KATJA).found


def test_bing_hit_reads_the_matching_place() -> None:
    items: list[dict[str, Any]] = [
        {
            "name": "Katja Karsch",
            "website": "https://www.katjakarsch.de/",
            "phone_number": "0251 123456",
            "address": "Hauptstraße 5 · 48143 Münster",
            "listing_url": "https://www.bing.com/maps?cp=1",
        }
    ]
    hit = listings.bing_hit(items, KATJA)
    assert hit.found
    assert hit.address == "Hauptstraße 5, 48143 Münster"
    assert not listings.bing_hit([{"name": "Katja Karsch", "address": "Berlin"}], KATJA).found


def test_search_results_are_grouped_by_term_and_errors_are_dropped() -> None:
    items = [
        {"searchQuery": {"term": "a  b"}, "organicResults": [{"url": "u1"}]},
        {"searchQuery": {"term": "a b"}, "organicResults": [{"url": "u2"}]},
        {"#error": True, "searchQuery": {"term": "c"}, "organicResults": [{"url": "u3"}]},
        {"searchQuery": {"term": "d"}},
    ]
    assert listings.search_results(items) == {"a b": [{"url": "u1"}, {"url": "u2"}]}
