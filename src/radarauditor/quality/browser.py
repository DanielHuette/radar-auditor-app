import logging
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright.async_api import Error as PlaywrightError

from radarauditor.collectors.browser import (
    IGNORED_DEFAULT_ARGUMENTS,
    LAUNCH_ARGUMENTS,
    LOCALE,
    TIMEZONE,
    realistic_user_agent,
)
from radarauditor.collectors.patterns import site_key
from radarauditor.errors import SearchBlockedError
from radarauditor.quality import contrast, scripts
from radarauditor.quality.models import (
    AutoplayVideo,
    AxeRule,
    CookieCheck,
    CookieSeen,
    DeepScan,
    FocusStop,
    Form,
    ImageContrast,
    ImageSample,
    KeyboardWalk,
    LinkSample,
    Reflow,
    SmallTarget,
    Spacing,
    Structure,
    Video,
    ViewportScan,
)

logger = logging.getLogger(__name__)

DESKTOP = {"width": 1366, "height": 768}
MOBILE = {"width": 390, "height": 844}
MOBILE_SCALE = 2
NAVIGATION_TIMEOUT_MS = 30000
SETTLE_MS = 1500
CONSENT_SETTLE_MS = 3000
MAX_TAB_STEPS = 300
STUCK_LIMIT = 3
FRAME_LIMIT = 60
MAX_STOPS = 150
MAX_UNREACHED = 20
MAX_IMAGE_CONTRAST = 15
IMAGES_PER_PAGE = 8
LINKS_PER_PAGE = 80
SCREENSHOT_MAX_HEIGHT = 4000
SCREENSHOT_QUALITY = 60
BLOCKED_STATUSES = frozenset({403, 429, 503})
CHALLENGE_MARKERS = ("cf-chl", "challenge-platform", "Just a moment...", "Attention Required!")
FAILED_STATUS = 400
TRACKER_PREFIXES = (
    "_ga",
    "_gid",
    "_gat",
    "_gcl",
    "_fbp",
    "_fbc",
    "_hj",
    "_clck",
    "_clsk",
    "_uet",
    "_pin",
    "_tt",
    "_ttp",
    "_pk_",
    "__hs",
    "hubspotutk",
    "IDE",
    "NID",
    "MUID",
    "fr",
    "test_cookie",
    "YSC",
    "VISITOR_INFO1_LIVE",
    "li_sugr",
    "bcookie",
    "lidc",
    "mp_",
)
MOBILE_AGENT = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/{version} Mobile Safari/537.36"
)
AXE_ERROR = "axe could not run"
TIMEOUT_NOTE = "Zeitüberschreitung"

Upload = Callable[[str, bytes], Awaitable[str]]


class PageFailedError(Exception):
    pass


@dataclass
class Session:
    desktop: BrowserContext
    mobile: BrowserContext
    axe_source: str
    axe_locale: dict[str, Any] | None
    home: str
    consent: dict[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class Loaded:
    facts: dict[str, Any]
    final_url: str


@dataclass(frozen=True)
class Fast:
    scan: ViewportScan
    unsure: list[str]


def is_tracker(name: str) -> bool:
    return any(name == prefix or name.startswith(prefix) for prefix in TRACKER_PREFIXES)


def _browser_version(agent: str) -> str:
    marker = "Chrome/"
    start = agent.find(marker)
    if start < 0:
        return "0.0.0.0"
    return agent[start + len(marker) :].split(" ", 1)[0]


@asynccontextmanager
async def open_session(
    start_url: str, channel: str, axe_source: str, axe_locale: dict[str, Any] | None
) -> AsyncIterator[Session]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel=channel,
            headless=True,
            args=list(LAUNCH_ARGUMENTS),
            ignore_default_args=list(IGNORED_DEFAULT_ARGUMENTS),
        )
        try:
            agent = await _desktop_agent(browser)
            desktop = await _context(browser, agent, DESKTOP, mobile=False)
            mobile = await _context(
                browser, MOBILE_AGENT.format(version=_browser_version(agent)), MOBILE, mobile=True
            )
            home = site_key(urlsplit(start_url).hostname or "")
            yield Session(desktop, mobile, axe_source, axe_locale, home)
        finally:
            await browser.close()


async def _desktop_agent(browser: Browser) -> str:
    probe = await browser.new_page()
    try:
        return realistic_user_agent(str(await probe.evaluate("navigator.userAgent")))
    finally:
        await probe.close()


async def _context(
    browser: Browser, agent: str, viewport: dict[str, int], *, mobile: bool
) -> BrowserContext:
    return await browser.new_context(
        user_agent=agent,
        viewport={"width": viewport["width"], "height": viewport["height"]},
        device_scale_factor=MOBILE_SCALE if mobile else 1,
        is_mobile=mobile,
        has_touch=mobile,
        locale=LOCALE,
        timezone_id=TIMEZONE,
        bypass_csp=True,
    )


async def check_cookies(session: Session, url: str) -> CookieCheck:
    page = await session.desktop.new_page()
    try:
        await _goto(page, url)
        await page.wait_for_timeout(CONSENT_SETTLE_MS)
        seen = [
            _cookie(str(cookie.get("name", "")), str(cookie.get("domain", "")), session.home)
            for cookie in await session.desktop.cookies()
        ]
        answer = await _answer_consent(page)
        session.consent["computer"] = answer["rejected"]
        return CookieCheck(
            before_consent=seen, banner_found=answer["banner"], rejected=answer["rejected"]
        )
    finally:
        await page.close()


def _cookie(name: str, domain: str, home: str) -> CookieSeen:
    host = site_key(domain.lstrip("."))
    own = host == home or host.endswith(f".{home}")
    return CookieSeen(name=name, domain=domain, third_party=not own, tracker=is_tracker(name))


async def _answer_consent(page: Page) -> dict[str, bool]:
    try:
        answer = await page.evaluate(scripts.REJECT_CONSENT)
    except PlaywrightError as error:
        logger.info("Consent dialog could not be answered on %s: %s", page.url, error)
        return {"banner": False, "rejected": False}
    if answer.get("rejected"):
        await page.wait_for_timeout(SETTLE_MS)
    return {"banner": bool(answer.get("banner")), "rejected": bool(answer.get("rejected"))}


async def _goto(page: Page, url: str) -> None:
    try:
        response = await page.goto(url, wait_until="load", timeout=NAVIGATION_TIMEOUT_MS)
    except PlaywrightError:
        try:
            response = await page.goto(
                url, wait_until="domcontentloaded", timeout=NAVIGATION_TIMEOUT_MS
            )
        except PlaywrightError as error:
            raise PageFailedError(f"{url}: {error.message.splitlines()[0]}") from error
    if response is None:
        raise PageFailedError(f"{url}: no answer")
    if response.status in BLOCKED_STATUSES:
        html = await page.content()
        if any(marker in html for marker in CHALLENGE_MARKERS):
            raise SearchBlockedError(f"{urlsplit(url).hostname} shows a bot check", url)
    if response.status >= FAILED_STATUS:
        raise PageFailedError(f"{url}: HTTP {response.status}")
    await page.wait_for_timeout(SETTLE_MS)


async def load(session: Session, page: Page, url: str, viewport: str) -> Loaded:
    await _goto(page, url)
    if viewport not in session.consent:
        answer = await _answer_consent(page)
        session.consent[viewport] = answer["rejected"]
    facts: dict[str, Any] = await page.evaluate(scripts.PAGE_FACTS)
    return Loaded(facts=facts, final_url=page.url)


async def run_axe(session: Session, page: Page) -> tuple[list[AxeRule], list[str]]:
    try:
        await page.evaluate(session.axe_source)
        result = await page.evaluate(scripts.AXE_RUN, session.axe_locale)
    except PlaywrightError as error:
        detail = error.message.splitlines()[0]
        raise PageFailedError(f"{page.url}: {AXE_ERROR}: {detail}") from error
    violations = [AxeRule.model_validate(item) for item in result["violations"]]
    return violations, [str(target) for target in result["unsure"]]


async def fast_scan(
    session: Session, page: Page, viewport: str, min_target: int, start_url: str
) -> Fast:
    violations, unsure = await run_axe(session, page)
    scan = ViewportScan(
        viewport="mobil" if viewport == "mobil" else "computer",
        violations=violations,
        structure=await structure(page, start_url),
    )
    if viewport == "mobil":
        targets = await page.evaluate(scripts.TARGETS, [scripts.INTERACTIVE_SELECTOR, min_target])
        scan.targets_total = int(targets["total"])
        scan.small_count = int(targets["count"])
        scan.small_targets = [SmallTarget.model_validate(item) for item in targets["small"]]
    return Fast(scan, unsure)


async def structure(page: Page, home: str) -> Structure:
    found = await page.evaluate(
        scripts.STRUCTURE,
        [
            home,
            scripts.TOP_PX,
            scripts.MENU_PATTERN,
            scripts.ABOUT_PATTERN,
            scripts.CONSENT_PATTERN,
            scripts.LAW_PATTERN,
            scripts.CURRENT_LAW_PATTERN,
        ],
    )
    return Structure(
        home_top_left=bool(found["homeTopLeft"]),
        top_links=int(found["topLinks"]),
        menu_button=bool(found["menuButton"]),
        cover=float(found["cover"]),
        cover_what=str(found["coverWhat"]),
        about_link=bool(found["aboutLink"]),
        https=bool(found["https"]),
        insecure=[str(item) for item in found["insecure"]],
        autoplay=[AutoplayVideo.model_validate(item) for item in found["autoplay"]],
        laws=[str(item) for item in found["laws"]],
        current_law=bool(found["currentLaw"]),
    )


async def keyboard_walk(page: Page) -> KeyboardWalk:
    marked = await page.evaluate(scripts.MARK_INTERACTIVE, scripts.INTERACTIVE_SELECTOR)
    await page.evaluate("() => { if (document.activeElement) document.activeElement.blur(); }")
    stops: list[FocusStop] = []
    seen: set[object] = set()
    first: object = None
    last: object = None
    repeats = 0
    trapped: str | None = None
    complete = False
    steps = 0
    while steps < MAX_TAB_STEPS:
        steps += 1
        await page.keyboard.press("Tab")
        info = await page.evaluate(scripts.FOCUS_NOW)
        if info is None:
            if stops:
                complete = True
                break
            continue
        key = _focus_key(info)
        if stops and key == first:
            complete = True
            break
        if key == last:
            repeats += 1
            if repeats >= (FRAME_LIMIT if info["frame"] else STUCK_LIMIT):
                trapped = str(info["description"])
                break
            continue
        repeats = 0
        if key in seen:
            if info["modal"]:
                complete = True
            else:
                trapped = str(info["description"])
            break
        if first is None:
            first = key
        seen.add(key)
        last = key
        if len(stops) < MAX_STOPS:
            stops.append(
                FocusStop(
                    description=str(info["description"]),
                    x=int(info["x"]),
                    y=int(info["y"]),
                    width=int(info["width"]),
                    height=int(info["height"]),
                    visible_change=None if info["frame"] else bool(info["changed"]),
                )
            )
    unreached = [
        str(item["description"]) for item in marked if complete and item["index"] not in seen
    ]
    return KeyboardWalk(
        steps=steps,
        stops=stops,
        unreached=unreached[:MAX_UNREACHED],
        trapped_at=trapped,
        complete=complete,
    )


def _focus_key(info: dict[str, Any]) -> object:
    if info["index"] is not None:
        return info["index"]
    return (info["description"], info["x"], info["y"])


async def reflow(
    page: Page, width: int, height: int, tolerance: int, baseline: list[str]
) -> Reflow:
    await page.set_viewport_size({"width": width, "height": height})
    await page.wait_for_timeout(SETTLE_MS)
    result = await page.evaluate(scripts.REFLOW, tolerance)
    clipped = await page.evaluate(scripts.CLIPPED_TEXT)
    return Reflow(
        width=width,
        overflow_px=int(result["overflow"]),
        offenders=[str(item) for item in result["offenders"]],
        clipped=newly(baseline, [str(item) for item in clipped]),
    )


def newly(before: list[str], after: list[str]) -> list[str]:
    remaining = Counter(before)
    found: list[str] = []
    for item in after:
        if remaining[item] > 0:
            remaining[item] -= 1
        else:
            found.append(item)
    return found


async def spacing(page: Page, baseline: list[str]) -> Spacing:
    await page.add_style_tag(content=scripts.SPACING_CSS)
    await page.wait_for_timeout(SETTLE_MS)
    after = [str(item) for item in await page.evaluate(scripts.CLIPPED_TEXT)]
    return Spacing(
        clipped_before=len(baseline), newly_clipped=newly(baseline, after)[:MAX_UNREACHED]
    )


async def image_contrast(
    page: Page, selectors: list[str], rules: contrast.ContrastRules
) -> list[ImageContrast]:
    found: list[ImageContrast] = []
    for selector in selectors[:MAX_IMAGE_CONTRAST]:
        element = await page.query_selector(selector)
        if element is None:
            continue
        style = await element.evaluate(scripts.ELEMENT_STYLE)
        colour = contrast.parse_rgb(str(style["color"]))
        if colour is None or style["width"] < 1 or style["height"] < 1:
            continue
        try:
            picture = await page.screenshot(
                type="png",
                full_page=True,
                clip={
                    "x": float(style["x"]),
                    "y": float(style["y"]),
                    "width": float(style["width"]),
                    "height": float(style["height"]),
                },
            )
        except PlaywrightError:
            continue
        measured = contrast.measure(
            picture, colour, float(style["size"]), int(style["weight"]), rules
        )
        found.append(
            ImageContrast(
                description=selector[:120],
                text=str(style["text"]),
                ratio=measured.ratio,
                required=measured.required,
                certain=measured.certain,
            )
        )
    return found


async def screenshot(page: Page, width: int) -> bytes:
    height = await page.evaluate("() => document.documentElement.scrollHeight")
    return await page.screenshot(
        type="jpeg",
        quality=SCREENSHOT_QUALITY,
        full_page=True,
        clip={"x": 0, "y": 0, "width": width, "height": min(int(height), SCREENSHOT_MAX_HEIGHT)},
    )


async def samples(
    page: Page, upload: Upload, prefix: str
) -> tuple[list[ImageSample], list[LinkSample]]:
    images: list[ImageSample] = []
    for item in await page.evaluate(scripts.IMAGES, IMAGES_PER_PAGE):
        element = await page.query_selector(f'img[data-q-image="{item["index"]}"]')
        if element is None:
            continue
        try:
            picture = await element.screenshot(type="jpeg", quality=SCREENSHOT_QUALITY)
        except PlaywrightError:
            continue
        path = await upload(f"{prefix}-bild-{item['index']}.jpg", picture)
        images.append(ImageSample(file=path, alt=str(item["alt"])))
    links = [
        LinkSample.model_validate(item)
        for item in await page.evaluate(scripts.LINKS, LINKS_PER_PAGE)
    ]
    return images, links


async def deep_scan(
    session: Session,
    url: str,
    unsure: list[str],
    upload: Upload,
    prefix: str,
    rules: contrast.ContrastRules,
    narrow_width: int,
    zoom_width: int,
    tolerance: int,
) -> DeepScan:
    deep = DeepScan()
    page = await session.desktop.new_page()
    try:
        await load(session, page, url, "computer")
        deep.walk = await _attempt(deep, "Tastatur", keyboard_walk(page))
        await _goto(page, url)
        media = await page.evaluate(scripts.MEDIA)
        deep.videos = [Video.model_validate(item) for item in media]
        deep.forms = [Form.model_validate(item) for item in await page.evaluate(scripts.FORMS)]
        page_text = await page.evaluate("() => document.body.innerText || ''")
        deep.text = str(page_text)[: scripts.TEXT_CHARS]
        measured = await _attempt(deep, "Kontrast auf Bildern", image_contrast(page, unsure, rules))
        deep.image_contrast = measured or []
        desktop_picture = await screenshot(page, DESKTOP["width"])
        deep.screenshots["computer"] = await upload(f"{prefix}-computer.jpg", desktop_picture)
        pictures = await _attempt(deep, "Bilder und Links", samples(page, upload, prefix))
        if pictures is not None:
            deep.images, deep.links = pictures
        baseline = [str(item) for item in await page.evaluate(scripts.CLIPPED_TEXT)]
        deep.zoomed = await _attempt(
            deep,
            "Vergrößerung",
            reflow(page, zoom_width, DESKTOP["height"] // 2, tolerance, baseline),
        )
        deep.narrow = await _attempt(
            deep,
            "Schmaler Bildschirm",
            reflow(page, narrow_width, DESKTOP["height"], tolerance, baseline),
        )
        await page.set_viewport_size({"width": DESKTOP["width"], "height": DESKTOP["height"]})
        await _goto(page, url)
        fresh = [str(item) for item in await page.evaluate(scripts.CLIPPED_TEXT)]
        deep.spacing = await _attempt(deep, "Textabstände", spacing(page, fresh))
    finally:
        await page.close()
    mobile = await session.mobile.new_page()
    try:
        await load(session, mobile, url, "mobil")
        mobile_picture = await screenshot(mobile, MOBILE["width"])
        deep.screenshots["mobil"] = await upload(f"{prefix}-mobil.jpg", mobile_picture)
    except PageFailedError as error:
        deep.failures.append(f"Handy-Bildschirmfoto: {error}")
    finally:
        await mobile.close()
    return deep


async def _attempt[T](deep: DeepScan, label: str, action: Awaitable[T]) -> T | None:
    try:
        return await action
    except (TimeoutError, PlaywrightError) as error:
        message = error.message if isinstance(error, PlaywrightError) else TIMEOUT_NOTE
        first_line = message.splitlines()[0] if message else type(error).__name__
        deep.failures.append(f"{label}: {first_line}")
        logger.info("Quality step %s failed: %s", label, error)
        return None
