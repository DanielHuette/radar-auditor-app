from dataclasses import dataclass

from radarauditor.collectors import paid_rankings, serp
from radarauditor.collectors.browser import BrowserService
from radarauditor.collectors.quota import SourceGate
from radarauditor.collectors.snapshot import SerpResult
from radarauditor.config import Settings

TOP_RESULTS = 10


@dataclass(frozen=True)
class BingComparison:
    phrase: str
    browser: tuple[str, ...]
    dataforseo: tuple[str, ...]

    @property
    def shared(self) -> tuple[str, ...]:
        return tuple(site for site in self.browser if site in self.dataforseo)

    @property
    def foreign(self) -> tuple[str, ...]:
        return tuple(site for site in self.dataforseo if site not in self.browser)


def top_sites(result: SerpResult | None) -> tuple[str, ...]:
    if result is None:
        return ()
    return tuple(site for _, site in sorted(result.organic)[:TOP_RESULTS])


def compare(
    phrases: list[str], browser: list[SerpResult], dataforseo: list[SerpResult]
) -> list[BingComparison]:
    by_browser = {result.phrase: result for result in browser}
    by_dataforseo = {result.phrase: result for result in dataforseo}
    return [
        BingComparison(
            phrase,
            top_sites(by_browser.get(phrase)),
            top_sites(by_dataforseo.get(phrase)),
        )
        for phrase in phrases
    ]


async def compare_routes(
    settings: Settings, gate: SourceGate, phrases: list[str]
) -> list[BingComparison]:
    paid = await paid_rankings.search_bing(paid_rankings.DataForSeoClient(settings, gate), phrases)
    async with BrowserService(
        settings.browser_profile_dir, channel=settings.browser_channel
    ) as browser:
        searched = await serp.search_bing(browser, phrases)
    return compare(phrases, searched.results, paid.results)


def render(comparisons: list[BingComparison]) -> str:
    lines: list[str] = []
    for comparison in comparisons:
        lines.append(
            f"{comparison.phrase}: {len(comparison.shared)} von {len(comparison.browser)} "
            f"Browser-Treffern auch bei DataForSEO"
        )
        lines.append(f"  Browser:   {', '.join(comparison.browser) or '-'}")
        lines.append(f"  DataForSEO: {', '.join(comparison.dataforseo) or '-'}")
        if comparison.foreign:
            lines.append(f"  nur DataForSEO: {', '.join(comparison.foreign)}")
    return "\n".join(lines)
