import asyncio
import hashlib
import json
import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import HttpUrl

from radarauditor.collectors import legal_notice
from radarauditor.collectors.website import LEGAL_NOTICE_PATTERN, PRIVACY_PATTERN, crawl_website
from radarauditor.errors import SearchBlockedError
from radarauditor.quality import browser, pages
from radarauditor.quality.contrast import ContrastRules
from radarauditor.quality.models import PageQuality, QualityRaw, SkippedPage, SkipReason
from radarauditor.scoring.catalog import Catalogue, find_check

logger = logging.getLogger(__name__)

TIME_LIMIT_SECONDS = 90 * 60
PARALLEL_PAGES = 3
AXE_FILE = "axe.min.js"
AXE_LOCALE_FILE = "de.json"
TEMPLATE_KEY_CHARS = 10

Clock = Callable[[], float]


@dataclass(frozen=True)
class Limits:
    min_target: int
    narrow_width: int
    zoom_width: int
    tolerance: int
    contrast: ContrastRules


def limits_from(catalogue: Catalogue) -> Limits:
    targets = find_check(catalogue, "q14").thresholds
    narrow = find_check(catalogue, "q11").thresholds
    zoom = find_check(catalogue, "q12").thresholds
    images = find_check(catalogue, "q15").thresholds
    return Limits(
        min_target=int(targets["min_size_px"]),
        narrow_width=int(narrow["width_px"]),
        zoom_width=int(zoom["width_px"]),
        tolerance=int(narrow["tolerance_px"]),
        contrast=ContrastRules(
            normal_ratio=float(images["normal_ratio"]),
            large_ratio=float(images["large_ratio"]),
            large_px=float(images["large_px"]),
            large_bold_px=float(images["large_bold_px"]),
            min_background_share=float(images["min_background_share"]),
        ),
    )


def load_axe(axe_dir: Path) -> tuple[str, dict[str, Any] | None]:
    source = (axe_dir / AXE_FILE).read_text(encoding="utf-8")
    locale_file = axe_dir / AXE_LOCALE_FILE
    locale = json.loads(locale_file.read_text(encoding="utf-8")) if locale_file.exists() else None
    return source, locale


def template_key(signature: str) -> str:
    return hashlib.sha1(signature.encode("utf-8"), usedforsecurity=False).hexdigest()[
        :TEMPLATE_KEY_CHARS
    ]


def _bare(url: str) -> str:
    return url.split("#", 1)[0].rstrip("/")


def links_to(links: list[dict[str, Any]], target: str | None, pattern_text: str) -> bool:
    wanted = _bare(target) if target else None
    pattern = LEGAL_NOTICE_PATTERN if pattern_text == "legal" else PRIVACY_PATTERN
    for link in links:
        href = str(link.get("href", ""))
        if wanted is not None and _bare(href) == wanted:
            return True
        if pattern.search(str(link.get("text", ""))) or pattern.search(href):
            return True
    return False


@dataclass
class _Run:
    raw: QualityRaw
    deadline: float
    clock: Clock
    limits: Limits
    upload: browser.Upload
    seen: set[str] = field(default_factory=set)
    product_counts: Counter[str] = field(default_factory=Counter)
    placed: list[pages.Placed] = field(default_factory=list)
    unsure: dict[str, list[str]] = field(default_factory=dict)

    def out_of_time(self) -> bool:
        return self.clock() >= self.deadline

    def skip(self, url: str, reason: SkipReason) -> None:
        self.raw.skipped.append(SkippedPage(url=url, reason=reason))


async def collect_quality(
    start_url: str,
    quick: bool,
    limits: Limits,
    axe_dir: Path,
    channel: str,
    upload: browser.Upload,
    legal_browser: legal_notice.PageBrowser | None = None,
    clock: Clock = time.monotonic,
    time_limit: float = TIME_LIMIT_SECONDS,
) -> QualityRaw:
    snapshot = await crawl_website(
        HttpUrl(start_url), max_pages=1 if quick else pages.MAX_PAGES, browser=legal_browser
    )
    start = str(snapshot.pages[0].url) if snapshot.pages else start_url
    urls, capped = ([start], False) if quick else pages.candidate_urls(snapshot)
    if start not in urls:
        urls.insert(0, start)
    raw = QualityRaw(
        start_url=start,
        measured_at=datetime.now(UTC),
        quick=quick,
        legal_notice_url=str(snapshot.legal_notice_url) if snapshot.legal_notice_url else None,
        privacy_url=str(snapshot.privacy_url) if snapshot.privacy_url else None,
        crawl_capped=capped,
    )
    run = _Run(raw=raw, deadline=clock() + time_limit, clock=clock, limits=limits, upload=upload)
    axe_source, axe_locale = load_axe(axe_dir)
    async with browser.open_session(start, channel, axe_source, axe_locale) as session:
        raw.cookies = await browser.check_cookies(session, start)
        queue = [url for url in urls if not (url != start and pages.is_blog_post_path(url))]
        for url in urls:
            if url not in queue:
                run.skip(url, "blog")
        await _fast_pass(session, run, queue)
        chosen = [start] if quick else pages.representatives(run.placed, start)
        await _deep_pass(session, run, [url for url in chosen if raw.page(url) is not None])
    raw.templates = dict(Counter(page.template for page in raw.pages))
    raw.shop_detected = raw.shop_detected or any(page.kind == "produkt" for page in raw.pages)
    logger.info(
        "Quality scan of %s: %d pages measured, %d skipped", start, len(raw.pages), len(raw.skipped)
    )
    return raw


async def _fast_pass(session: browser.Session, run: _Run, urls: list[str]) -> None:
    gate = asyncio.Semaphore(PARALLEL_PAGES)

    async def one(url: str) -> None:
        async with gate:
            if run.out_of_time():
                run.raw.time_limit_hit = True
                run.skip(url, "zeit")
                return
            try:
                await _measure(session, run, url)
            except browser.PageFailedError as error:
                run.raw.failures.append(str(error))
                run.skip(url, "fehler")

    first, rest = urls[0], urls[1:]
    await one(first)
    if run.raw.page(first) is None:
        raise SearchBlockedError(f"start page {first} could not be measured", first)
    await asyncio.gather(*(one(url) for url in rest))


async def _measure(session: browser.Session, run: _Run, url: str) -> None:
    desktop = await session.desktop.new_page()
    try:
        loaded = await browser.load(session, desktop, url, "computer")
        final = loaded.final_url.split("#", 1)[0]
        if not pages.same_site(final, session.home):
            run.skip(url, "fremde_seite")
            return
        if final in run.seen:
            run.skip(url, "doppelt")
            return
        run.seen.add(final)
        facts = loaded.facts
        json_ld = list(facts.get("jsonLd", []))
        if final != run.raw.start_url and pages.is_blog_post(final, json_ld):
            run.skip(final, "blog")
            return
        kind = pages.page_kind(final, json_ld)
        template = template_key(str(facts.get("signature", "")))
        if kind == "produkt":
            if run.product_counts[template] >= pages.PRODUCT_SAMPLES:
                run.skip(final, "produkt_stichprobe")
                return
            run.product_counts[template] += 1
        desktop_scan = await browser.fast_scan(
            session, desktop, "computer", run.limits.min_target, run.raw.start_url
        )
    finally:
        await desktop.close()
    mobile = await session.mobile.new_page()
    try:
        await browser.load(session, mobile, final, "mobil")
        mobile_scan = await browser.fast_scan(
            session, mobile, "mobil", run.limits.min_target, run.raw.start_url
        )
    finally:
        await mobile.close()
    links: list[dict[str, Any]] = list(facts.get("links", []))
    hrefs = [str(link.get("href", "")) for link in links] + [
        str(f) for f in facts.get("frames", [])
    ]
    run.raw.shop_detected = run.raw.shop_detected or pages.detects_cart(hrefs)
    run.raw.booking_detected = run.raw.booking_detected or pages.detects_booking(
        hrefs, str(facts.get("text", ""))
    )
    run.unsure[final] = desktop_scan.unsure
    run.placed.append(pages.Placed(url=final, template=template, kind=kind))
    run.raw.pages.append(
        PageQuality(
            url=final,
            template=template,
            kind=kind,
            title=str(facts.get("title", ""))[:200],
            scans=[desktop_scan.scan, mobile_scan.scan],
            legal_notice_linked=links_to(links, run.raw.legal_notice_url, "legal"),
            privacy_linked=links_to(links, run.raw.privacy_url, "privacy"),
        )
    )


async def _deep_pass(session: browser.Session, run: _Run, urls: list[str]) -> None:
    for index, url in enumerate(urls, start=1):
        if run.out_of_time():
            run.raw.time_limit_hit = True
            return
        page = run.raw.page(url)
        if page is None:
            continue
        limits = run.limits
        try:
            page.deep = await browser.deep_scan(
                session,
                url,
                run.unsure.get(url, []),
                run.upload,
                f"{index:02d}",
                limits.contrast,
                limits.narrow_width,
                limits.zoom_width,
                limits.tolerance,
            )
        except browser.PageFailedError as error:
            run.raw.failures.append(str(error))
