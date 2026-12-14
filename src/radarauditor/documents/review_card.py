import logging
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

import segno

from radarauditor.config import Settings
from radarauditor.db.models import Customer, Document, DocumentKind
from radarauditor.db.repositories import Repositories
from radarauditor.documents.builder import DOCUMENT_ISSUED_EVENT, DOCUMENTS_BUCKET
from radarauditor.errors import RenderError
from radarauditor.rendering import filename_slug, render_template, write_pdf
from radarauditor.reporting.report import REPORT_TEMPLATE_DIR

logger = logging.getLogger(__name__)

TEMPLATE = "review_card.html"
PLACE_REVIEW_URL = "https://search.google.com/local/writereview?placeid="
GOOGLE_HOSTS = frozenset(
    {"g.page", "search.google.com", "www.google.com", "google.com", "maps.app.goo.gl"}
)
CARDS_PER_PAGE = 4
QR_SCALE = 5

MISSING_LINK = (
    "Für die Karte fehlt der Bewertungslink: bitte den Link „Rezensionen anfordern“ aus dem "
    "Google-Unternehmensprofil eintragen oder beim Standort die Google-Kennung hinterlegen."
)
FOREIGN_LINK = "Der Bewertungslink muss ein https-Link von Google sein: {url}"


@dataclass(frozen=True)
class ReviewCard:
    customer_name: str
    review_url: str
    qr_svg: str
    cards: int


def review_url(document: Document, place_id: str | None) -> tuple[str, str]:
    given = str(document.data.get("review_url") or "").strip()
    if given:
        parts = urlsplit(given)
        if parts.scheme != "https" or parts.hostname not in GOOGLE_HOSTS:
            raise RenderError(FOREIGN_LINK.format(url=given))
        return given, "profile"
    if place_id:
        return PLACE_REVIEW_URL + quote(place_id, safe=""), "place_id"
    raise RenderError(MISSING_LINK)


def qr_svg(url: str) -> str:
    return segno.make_qr(url, error="m").svg_inline(scale=QR_SCALE, border=2)


def card_html(templates_dir: Path, card: ReviewCard) -> str:
    return render_template(templates_dir / REPORT_TEMPLATE_DIR, TEMPLATE, {"card": card})


def build_review_card(
    document: Document, repositories: Repositories, settings: Settings
) -> Document:
    customer = repositories.customer(document.customer_id)
    place_id = next(
        (loc.google_place_id for loc in repositories.locations(customer.id) if loc.google_place_id),
        None,
    )
    url, source = review_url(document, place_id)
    card = ReviewCard(
        customer_name=customer.name, review_url=url, qr_svg=qr_svg(url), cards=CARDS_PER_PAGE
    )
    remote_path = _render_and_upload(document, customer, card, repositories, settings)
    completed = repositories.complete_document(
        document.model_copy(
            update={
                "issued_on": datetime.now(UTC).date(),
                "data": {"review_url": url, "source": source},
                "file_path": remote_path,
            }
        )
    )
    repositories.new_event(
        DOCUMENT_ISSUED_EVENT,
        {
            "document_id": str(completed.id),
            "customer_id": str(customer.id),
            "kind": DocumentKind.REVIEW_CARD.value,
            "file_path": remote_path,
        },
    )
    logger.info("Issued review card for customer %s from %s", customer.id, source)
    return completed


def _render_and_upload(
    document: Document,
    customer: Customer,
    card: ReviewCard,
    repositories: Repositories,
    settings: Settings,
) -> str:
    file_name = f"Bewertungskarte_{filename_slug(customer.name)}.pdf"
    with tempfile.TemporaryDirectory(prefix="radar-review-card-") as scratch:
        output = write_pdf(card_html(settings.templates_dir, card), Path(scratch) / file_name)
        return repositories.upload(
            DOCUMENTS_BUCKET, f"{customer.id}/{document.id}/{file_name}", output
        )
