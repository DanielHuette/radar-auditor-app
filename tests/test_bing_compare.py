from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from radarauditor.collectors import bing_compare
from radarauditor.collectors.bing_compare import BingComparison, compare, render, top_sites
from radarauditor.collectors.paid_rankings import PaidSearchBatch
from radarauditor.collectors.serp import SearchBatch
from radarauditor.collectors.snapshot import SerpResult
from radarauditor.config import Settings


def _result(phrase: str, sites: list[str], route: str = "browser") -> SerpResult:
    return SerpResult(
        phrase=phrase,
        organic=list(enumerate(sites, start=1)),
        local_pack=[],
        ai_overview_present=False,
        ai_overview_mentions=[],
        people_also_ask=[],
        measured_at=datetime(2026, 11, 25, tzinfo=UTC),
        engine="bing",
        route=route,
    )


def test_top_sites_keep_the_order_of_the_positions_and_stop_at_ten() -> None:
    result = _result("x", [f"site{number}.de" for number in range(1, 13)])
    result = result.model_copy(update={"organic": list(reversed(result.organic))})

    assert top_sites(result) == tuple(f"site{number}.de" for number in range(1, 11))


def test_a_missing_result_has_no_sites() -> None:
    assert top_sites(None) == ()


def test_compare_pairs_the_routes_by_phrase_and_names_shared_and_foreign_sites() -> None:
    browser = [_result("Dachdecker Münster", ["a.de", "b.de", "c.de"])]
    paid = [_result("Dachdecker Münster", ["b.de", "forum.de", "a.de"], "dataforseo")]

    [comparison] = compare(["Dachdecker Münster"], browser, paid)

    assert comparison.shared == ("a.de", "b.de")
    assert comparison.foreign == ("forum.de",)


def test_a_phrase_one_route_did_not_search_is_still_listed() -> None:
    [comparison] = compare(["Maler Münster"], [], [_result("Maler Münster", ["a.de"])])

    assert comparison == BingComparison("Maler Münster", (), ("a.de",))


def test_render_states_the_share_and_both_lists() -> None:
    text = render([BingComparison("Dachdecker Münster", ("a.de", "b.de"), ("a.de", "forum.de"))])

    assert text.splitlines() == [
        "Dachdecker Münster: 1 von 2 Browser-Treffern auch bei DataForSEO",
        "  Browser:   a.de, b.de",
        "  DataForSEO: a.de, forum.de",
        "  nur DataForSEO: forum.de",
    ]


def test_render_without_foreign_sites_leaves_that_line_out() -> None:
    assert render([BingComparison("x", ("a.de",), ("a.de",))]).splitlines()[-1] == (
        "  DataForSEO: a.de"
    )


async def test_compare_routes_searches_both_routes_with_the_same_phrases(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    phrases = ["Dachdecker Münster"]
    paid = AsyncMock(
        return_value=PaidSearchBatch([_result(phrases[0], ["a.de"], "dataforseo")], [])
    )
    browser = AsyncMock(return_value=SearchBatch([_result(phrases[0], ["a.de", "b.de"])], []))
    service = MagicMock()
    service.return_value.__aenter__ = AsyncMock(return_value="browser")
    service.return_value.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(bing_compare.paid_rankings, "search_bing", paid)
    monkeypatch.setattr(bing_compare.paid_rankings, "DataForSeoClient", MagicMock())
    monkeypatch.setattr(bing_compare.serp, "search_bing", browser)
    monkeypatch.setattr(bing_compare, "BrowserService", service)

    result = await bing_compare.compare_routes(settings, MagicMock(), phrases)

    assert result == [BingComparison(phrases[0], ("a.de", "b.de"), ("a.de",))]
    assert paid.await_args.args[1] == phrases
    browser.assert_awaited_once_with("browser", phrases)
