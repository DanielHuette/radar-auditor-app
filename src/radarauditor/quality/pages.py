import re
from collections import Counter
from dataclasses import dataclass
from urllib.parse import urlsplit

from radarauditor.collectors.patterns import site_key
from radarauditor.collectors.snapshot import WebsiteSnapshot
from radarauditor.quality.models import PageKind

MAX_PAGES = 400
MAX_TEMPLATES = 15
PRODUCT_SAMPLES = 3
BLOG_SEGMENTS = frozenset({"blog", "news", "aktuelles", "beitrag", "beitraege", "artikel"})
PRODUCT_SEGMENTS = frozenset({"product", "products", "produkt", "produkte"})
ARTICLE_TYPES = frozenset({"article", "blogposting", "newsarticle"})
PRODUCT_TYPES = frozenset({"product"})
CART_PATTERN = re.compile(r"warenkorb|/cart\b|checkout|/kasse\b", re.IGNORECASE)
BOOKING_HOSTS = (
    "calendly.com",
    "doctolib.de",
    "treatwell.de",
    "shore.com",
    "etermin.net",
    "timify.com",
    "simplybook.me",
    "booksy.com",
    "planity.com",
    "resmio.com",
    "opentable.de",
    "quandoo.de",
    "terminland.de",
)
BOOKING_TEXT = re.compile(
    r"online\s+(?:buchen|reservieren)|termin\s+(?:online\s+)?buchen|jetzt\s+buchen", re.IGNORECASE
)
HTML_STATUS = 200


def _segments(url: str) -> list[str]:
    return [segment.lower() for segment in urlsplit(url).path.split("/") if segment]


def is_blog_post_path(url: str) -> bool:
    segments = _segments(url)
    return any(
        segment in BLOG_SEGMENTS and index < len(segments) - 1
        for index, segment in enumerate(segments)
    )


def is_product_path(url: str) -> bool:
    segments = _segments(url)
    return any(
        segment in PRODUCT_SEGMENTS and index < len(segments) - 1
        for index, segment in enumerate(segments)
    )


def _types(item: object) -> set[str]:
    if not isinstance(item, dict):
        return set()
    declared = item.get("@type")
    names = declared if isinstance(declared, list) else [declared]
    found = {name.lower() for name in names if isinstance(name, str)}
    graph = item.get("@graph")
    if isinstance(graph, list):
        for part in graph:
            found |= _types(part)
    return found


def _dated_article(item: object) -> bool:
    if not isinstance(item, dict):
        return False
    if _types({"@type": item.get("@type")}) & ARTICLE_TYPES and item.get("datePublished"):
        return True
    graph = item.get("@graph")
    return isinstance(graph, list) and any(_dated_article(part) for part in graph)


def is_blog_post(url: str, json_ld: list[object]) -> bool:
    return is_blog_post_path(url) or any(_dated_article(item) for item in json_ld)


def page_kind(url: str, json_ld: list[object]) -> PageKind:
    if is_product_path(url) or any(_types(item) & PRODUCT_TYPES for item in json_ld):
        return "produkt"
    return "seite"


def same_site(url: str, home: str) -> bool:
    host = urlsplit(url).hostname
    return host is not None and site_key(host) == home


def candidate_urls(snapshot: WebsiteSnapshot, limit: int = MAX_PAGES) -> tuple[list[str], bool]:
    home = site_key(urlsplit(str(snapshot.start_url)).hostname or "")
    found: list[str] = []
    for page in snapshot.pages:
        if page.status_code == HTML_STATUS:
            found.append(str(page.url))
    for url in snapshot.sitemap_pages:
        if same_site(url, home):
            found.append(url.split("#", 1)[0])
    unique = list(dict.fromkeys(found))
    return unique[:limit], len(unique) > limit or snapshot.crawl_capped


@dataclass(frozen=True)
class Placed:
    url: str
    template: str
    kind: PageKind


def representatives(pages: list[Placed], start_url: str) -> list[str]:
    counts = Counter(page.template for page in pages)
    start = next((page for page in pages if page.url == start_url), None)
    ordered = sorted(counts, key=lambda template: (-counts[template], template))
    if start is not None:
        ordered.remove(start.template)
        ordered.insert(0, start.template)
    chosen: list[str] = [start.url] if start is not None else []
    for template in ordered[:MAX_TEMPLATES]:
        members = [page for page in pages if page.template == template and page.url not in chosen]
        wanted = PRODUCT_SAMPLES if members and members[0].kind == "produkt" else 1
        if start is not None and template == start.template:
            wanted -= 1
        chosen.extend(page.url for page in members[: max(wanted, 0)])
    return chosen


def detects_booking(links: list[str], text: str) -> bool:
    return any(host in link for link in links for host in BOOKING_HOSTS) or bool(
        BOOKING_TEXT.search(text)
    )


def detects_cart(links: list[str]) -> bool:
    return any(CART_PATTERN.search(link) for link in links)
