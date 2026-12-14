from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from conftest import CUSTOMER_ID

from radarauditor.config import Settings
from radarauditor.db.models import Document, DocumentKind, Location
from radarauditor.documents import review_card
from radarauditor.documents.requests import fulfil_request
from radarauditor.errors import RenderError

DOCUMENT_ID = UUID("00000000-0000-4000-8000-0000000000d8")
PROFILE_LINK = "https://g.page/r/CQx1Abc/review"


def _request(data: dict[str, object] | None = None) -> Document:
    return Document(
        id=DOCUMENT_ID,
        customer_id=CUSTOMER_ID,
        kind=DocumentKind.REVIEW_CARD,
        number=None,
        issued_on=None,
        net_amount=None,
        vat_rate=None,
        gross_amount=None,
        data=data or {},
        file_path=None,
    )


def _location(place_id: str | None) -> Location:
    return Location(
        id=UUID("00000000-0000-4000-8000-0000000000e1"),
        customer_id=CUSTOMER_ID,
        name="Hauptsitz",
        street="Hafenweg 1",
        postal_code="48155",
        city="Münster",
        phone="",
        google_place_id=place_id,
        latitude=None,
        longitude=None,
    )


@pytest.fixture
def repositories(fake_repositories: MagicMock) -> MagicMock:
    uploaded: dict[str, bytes] = {}

    def upload(bucket: str, remote_path: str, local_file: Path) -> str:
        uploaded[f"{bucket}/{remote_path}"] = local_file.read_bytes()
        return remote_path

    fake_repositories.upload.side_effect = upload
    fake_repositories.complete_document.side_effect = lambda document: document
    fake_repositories.uploaded = uploaded
    return fake_repositories


def test_the_profile_link_wins_and_becomes_a_pdf(
    repositories: MagicMock, report_settings: Settings
) -> None:
    repositories.locations.return_value = [_location("ChIJ123")]

    completed = review_card.build_review_card(
        _request({"review_url": f"  {PROFILE_LINK} "}), repositories, report_settings
    )

    assert completed.data == {"review_url": PROFILE_LINK, "source": "profile"}
    file_name = "Bewertungskarte_Dachdeckerei_Muster.pdf"
    assert completed.file_path == f"{CUSTOMER_ID}/{DOCUMENT_ID}/{file_name}"
    assert repositories.uploaded[f"documents/{completed.file_path}"].startswith(b"%PDF")
    assert repositories.new_event.call_args.args[1]["kind"] == "review_card"


def test_without_profile_link_the_place_id_builds_the_link(
    repositories: MagicMock, report_settings: Settings
) -> None:
    repositories.locations.return_value = [_location(None), _location("ChIJ a/b")]

    completed = review_card.build_review_card(_request(), repositories, report_settings)

    assert completed.data == {
        "review_url": "https://search.google.com/local/writereview?placeid=ChIJ%20a%2Fb",
        "source": "place_id",
    }


def test_without_any_link_the_request_is_refused(
    repositories: MagicMock, report_settings: Settings
) -> None:
    repositories.locations.return_value = [_location(None)]

    with pytest.raises(RenderError, match="Bewertungslink"):
        review_card.build_review_card(_request(), repositories, report_settings)


@pytest.mark.parametrize(
    "link",
    [
        "http://g.page/r/abc/review",
        "https://g.page.example.com/r/abc",
        "https://example.com/?u=https://g.page/r/abc",
        "javascript:alert(1)",
    ],
)
def test_links_not_from_google_are_refused(
    link: str, repositories: MagicMock, report_settings: Settings
) -> None:
    with pytest.raises(RenderError, match="https-Link von Google"):
        review_card.build_review_card(_request({"review_url": link}), repositories, report_settings)


@pytest.mark.parametrize(
    "link",
    [
        "https://g.page/r/abc/review",
        "https://search.google.com/local/writereview?placeid=x",
        "https://www.google.com/maps/place/x",
        "https://google.com/x",
        "https://maps.app.goo.gl/abc",
    ],
)
def test_google_links_are_accepted(link: str) -> None:
    assert review_card.review_url(_request({"review_url": link}), None) == (link, "profile")


def test_the_card_prints_name_text_and_qr_code_four_times(report_settings: Settings) -> None:
    card = review_card.ReviewCard(
        customer_name="Friseur Ahoi",
        review_url=PROFILE_LINK,
        qr_svg=review_card.qr_svg(PROFILE_LINK),
        cards=4,
    )

    html = review_card.card_html(report_settings.templates_dir, card)

    assert html.count("Friseur Ahoi</div>") == 4
    assert html.count("<svg") == 4
    assert "Waren Sie zufrieden?" in html


def test_document_requests_dispatch_review_card(
    repositories: MagicMock, report_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = MagicMock(return_value=_request())
    monkeypatch.setattr("radarauditor.documents.requests.build_review_card", build)

    fulfil_request(_request(), repositories, report_settings)

    build.assert_called_once_with(_request(), repositories, report_settings)
