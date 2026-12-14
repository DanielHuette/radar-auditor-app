import logging
import math
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup, Tag
from playwright.async_api import Page

from radarauditor.collectors.browser import BrowserService
from radarauditor.collectors.patterns import collapse_whitespace
from radarauditor.errors import LoginWallError, SearchBlockedError, TransientCollectionError

logger = logging.getLogger(__name__)

POLL_SECONDS = 3.0
COMPOSER_POLLS = 5
LOGIN_WALL_MAX_CHARS = 200
LOGIN_HOSTS = ("auth.openai.com", "accounts.google.com")
LOGIN_PHRASES = (
    "melde dich an",
    "melden sie sich an",
    "anmelden, um",
    "zum fortfahren anmelden",
    "log in to",
    "sign in to",
    "sign up to continue",
)
CHALLENGE_MARKERS = (
    "cf-chl",
    "challenge-form",
    "cf-turnstile",
    "<title>Just a moment",
    "<title>Einen Moment",
)
SORRY_PATH = "/sorry/"
FAVICON_PATH = "/s2/favicons"
SHARED_IGNORED_HOSTS = ("mapbox.com", "openstreetmap.org", "google.com", "gstatic.com")


@dataclass(frozen=True)
class AssistantSite:
    provider: str
    url: str
    composer: str
    answer: str
    done: str | None
    ignored_hosts: tuple[str, ...]
    mode_button: str | None = None
    mode_role: Literal["button", "link"] = "button"


@dataclass(frozen=True)
class PageAnswer:
    text: str
    sources: list[str]


@dataclass(frozen=True)
class AnswerReading:
    text: str
    sources: list[str]
    complete: bool


CHATGPT = AssistantSite(
    provider="chatgpt",
    url="https://chatgpt.com/?hints=search",
    composer='textarea[name="prompt"], #prompt-textarea',
    answer='[data-message-role="assistant"][id], [data-message-author-role="assistant"]',
    done='[data-message-role="assistant"][data-message-complete]',
    ignored_hosts=("chatgpt.com", "openai.com", "oaistatic.com", "oaiusercontent.com"),
)
GOOGLE_AI = AssistantSite(
    provider="google_ai",
    url="https://www.google.de/",
    composer='textarea[name="q"]',
    answer='div[role="main"]',
    done=None,
    ignored_hosts=("google.de", "googleusercontent.com"),
    mode_button="KI\u2011Modus",
    mode_role="link",
)
SITES: dict[str, AssistantSite] = {site.provider: site for site in (CHATGPT, GOOGLE_AI)}


async def ask_on_site(
    browser: BrowserService, site: AssistantSite, question: str, timeout_seconds: int
) -> PageAnswer:
    async with browser.page() as page:
        await browser.open(page, site.url)
        html = await settle(browser, page)
        await _wait_for_composer(browser, page, site, html)
        await switch_mode(browser, page, site)
        composer = page.locator(site.composer).first
        await browser.type_text(composer, question)
        await composer.press("Enter")
        answer = await _wait_for_answer(browser, page, site, timeout_seconds)
        await browser.linger(page)
    return answer


async def switch_mode(browser: BrowserService, page: Page, site: AssistantSite) -> None:
    if site.mode_button is None:
        return
    await page.get_by_role(site.mode_role, name=site.mode_button).first.click()
    await browser.pacing.sleep(POLL_SECONDS)


async def settle(browser: BrowserService, page: Page) -> str:
    await browser.pacing.sleep(POLL_SECONDS)
    html = await page.content()
    if await browser.answer_consent(page, html):
        html = await page.content()
    return html


async def _wait_for_composer(
    browser: BrowserService, page: Page, site: AssistantSite, html: str
) -> None:
    for attempt in range(COMPOSER_POLLS):
        ensure_answerable(page.url, html)
        if BeautifulSoup(html, "lxml").select_one(site.composer) is not None:
            return
        if attempt < COMPOSER_POLLS - 1:
            await browser.pacing.sleep(POLL_SECONDS)
            html = await page.content()
    raise LoginWallError(f"{site.provider} shows no question field at {_host(page.url)}")


async def _wait_for_answer(
    browser: BrowserService, page: Page, site: AssistantSite, timeout_seconds: int
) -> PageAnswer:
    reading = AnswerReading("", [], complete=False)
    previous = ""
    for _ in range(max(1, math.ceil(timeout_seconds / POLL_SECONDS))):
        await browser.pacing.sleep(POLL_SECONDS)
        html = await page.content()
        ensure_answerable(page.url, html)
        reading = read_answer(html, site)
        if is_login_request(reading.text):
            raise LoginWallError(f"{site.provider} asks to sign in: {reading.text[:80]}")
        if is_finished(reading, site, previous):
            return PageAnswer(reading.text, reading.sources)
        previous = reading.text
    detail = "no answer" if not reading.text else "the answer did not finish"
    raise TransientCollectionError(f"{site.provider}: {detail} within {timeout_seconds} s")


def is_finished(reading: AnswerReading, site: AssistantSite, previous: str) -> bool:
    if not reading.text:
        return False
    return reading.complete or (site.done is None and reading.text == previous)


def ensure_answerable(url: str, html: str) -> None:
    host = _host(url)
    if host in LOGIN_HOSTS:
        raise LoginWallError(f"redirected to the sign-in page {host}")
    if SORRY_PATH in urlsplit(url).path or any(marker in html for marker in CHALLENGE_MARKERS):
        raise SearchBlockedError(f"{host or 'page'} shows a bot check", url)


def is_login_request(text: str) -> bool:
    folded = text.casefold()
    return len(folded) <= LOGIN_WALL_MAX_CHARS and any(phrase in folded for phrase in LOGIN_PHRASES)


def read_answer(html: str, site: AssistantSite) -> AnswerReading:
    soup = BeautifulSoup(html, "lxml")
    answers = soup.select(site.answer)
    if not answers:
        return AnswerReading("", [], complete=False)
    answer = answers[-1]
    for hidden in answer.select("script, style, svg"):
        hidden.decompose()
    ignored = (*site.ignored_hosts, *SHARED_IGNORED_HOSTS)
    sources = _unique(
        [
            *_link_sources(answer, ignored),
            *_favicon_sources(answer, ignored),
        ]
    )
    return AnswerReading(
        text=collapse_whitespace(answer.get_text(" ")),
        sources=sources,
        complete=site.done is not None and soup.select_one(site.done) is not None,
    )


def _link_sources(answer: Tag, ignored: tuple[str, ...]) -> list[str]:
    links = [str(link.get("href", "")) for link in answer.select("a[href]")]
    return [link for link in links if link.startswith("http") and not _is_ignored(link, ignored)]


def _favicon_sources(answer: Tag, ignored: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for image in answer.select("img[src]"):
        address = urlsplit(str(image.get("src", "")))
        if address.path != FAVICON_PATH:
            continue
        domain = parse_qs(address.query).get("domain", [""])[0]
        site = domain if "://" in domain else f"https://{domain}"
        if domain and not _is_ignored(site, ignored):
            found.append(site)
    return found


def _is_ignored(url: str, ignored: tuple[str, ...]) -> bool:
    host = _host(url)
    return any(host == item or host.endswith(f".{item}") for item in ignored)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
