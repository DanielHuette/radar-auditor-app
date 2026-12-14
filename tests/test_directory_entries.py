from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from conftest import AUDIT_ID, CUSTOMER_ID

from radarauditor.collectors.snapshot import BusinessFacts, DirectoryHit, PlaceSnapshot, RawAudit
from radarauditor.config import Settings
from radarauditor.db.models import Audit, AuditStatus, Customer, Document, DocumentKind
from radarauditor.documents import directory_entries
from radarauditor.documents.requests import fulfil_request
from radarauditor.errors import RenderError

DOCUMENT_ID = UUID("00000000-0000-4000-8000-0000000000d9")
COLLECTED = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)
SIGNUPS = directory_entries.SignupCatalogue.model_validate(
    {
        "pruefen_ohne_messung": ["Gelbe Seiten", "Bing Places"],
        "verzeichnisse": {
            "Bing Places": {"url": "https://www.bingplaces.com", "hinweis": "Kostenlos."},
            "Gelbe Seiten": {
                "url": "https://www.gelbeseiten.de/starteintrag",
                "hinweis": "Abo-Falle",
            },
        },
    }
)


def _hit(directory: str, found: bool, **fields: object) -> DirectoryHit:
    values: dict[str, object] = {
        "directory": directory,
        "found": found,
        "listing_url": None,
        "name": None,
        "address": None,
        "phone": None,
        "delivered": 3,
        "search_text": "gesucht",
    }
    values.update(fields)
    return DirectoryHit.model_validate(values)


def _raw(hits: list[DirectoryHit]) -> RawAudit:
    place = PlaceSnapshot(
        place_id="ChIJ-own",
        name="Dachdeckerei Muster",
        formatted_address="Hiltruper Str. 210, 48165 Münster",
        phone=None,
        website=None,
        primary_type=None,
        types=[],
        rating=4.5,
        review_count=3,
        has_opening_hours=True,
        photo_count=3,
        recent_reviews=[],
        business_status="OPERATIONAL",
        description="Dächer seit 1980",
    )
    return RawAudit(
        website=None,
        pagespeed=None,
        place=place,
        competitor_places=[],
        serps=[],
        directories=hits,
        assistant_answers=[],
        collected_at=COLLECTED,
        warnings=[],
        business=BusinessFacts(
            name="Dachdeckerei Muster",
            city="Münster",
            street="Hiltruper Str. 210",
            postal_code="48165",
            phone="0251 123456",
        ),
    )


def _request(data: dict[str, object] | None = None) -> Document:
    return Document(
        id=DOCUMENT_ID,
        customer_id=CUSTOMER_ID,
        kind=DocumentKind.DIRECTORY_ENTRIES,
        number=None,
        issued_on=None,
        net_amount=None,
        vat_rate=None,
        gross_amount=None,
        data={"audit_id": str(AUDIT_ID)} if data is None else data,
        file_path=None,
    )


def test_missing_entries_come_first_with_signup_link() -> None:
    raw = _raw(
        [
            _hit("Jameda", False),
            _hit("Bing Places", False),
            _hit(
                "Apple Business Connect",
                True,
                address="Hiltruper Str. 210, 48165 Münster",
                phone="0251 999",
            ),
            _hit("Wikidata", False),
            _hit("Trustpilot", False, delivered=0),
            _hit(
                "MyHammer", True, address="Hiltruper Str. 210, 48165 Münster", phone="0251 123456"
            ),
        ]
    )

    tasks = directory_entries.tasks_from(raw, SIGNUPS)

    assert [(task.directory, task.action) for task in tasks] == [
        ("Bing Places", "eintragen"),
        ("Jameda", "eintragen"),
        ("Apple Business Connect", "korrigieren"),
    ]
    assert tasks[0].signup_url == "https://www.bingplaces.com"
    assert tasks[2].reason == "Eintrag gefunden, aber Telefonnummer weicht ab."


def test_unmeasured_directories_are_listed_unless_checked() -> None:
    unchecked = directory_entries.unchecked_from(_raw([_hit("Bing Places", True)]), SIGNUPS)

    assert [(task.directory, task.note) for task in unchecked] == [("Gelbe Seiten", "Abo-Falle")]


def test_business_data_comes_from_the_audit(sample_customer: Customer) -> None:
    business = directory_entries.business_from(_raw([]), sample_customer)

    assert (business.street, business.postal_code, business.phone, business.description) == (
        "Hiltruper Str. 210",
        "48165",
        "0251 123456",
        "Dächer seit 1980",
    )


@pytest.fixture
def repositories(fake_repositories: MagicMock, sample_audit: Audit) -> MagicMock:
    fake_repositories.audit.return_value = sample_audit.model_copy(
        update={"status": AuditStatus.REPORTED, "raw_data_path": "raw.json"}
    )
    uploaded: dict[str, bytes] = {}
    stored = {"raw": _raw([_hit("Bing Places", False)]).model_dump_json()}

    def download(bucket: str, remote_path: str, local_file: Path) -> Path:
        local_file.parent.mkdir(parents=True, exist_ok=True)
        local_file.write_text(stored[bucket], encoding="utf-8")
        return local_file

    def upload(bucket: str, remote_path: str, local_file: Path) -> str:
        uploaded[f"{bucket}/{remote_path}"] = local_file.read_bytes()
        return remote_path

    fake_repositories.download.side_effect = download
    fake_repositories.upload.side_effect = upload
    fake_repositories.complete_document.side_effect = lambda document: document
    fake_repositories.uploaded = uploaded
    fake_repositories.stored = stored
    return fake_repositories


def test_the_sheet_becomes_a_pdf_with_the_tasks(
    repositories: MagicMock, report_settings: Settings
) -> None:
    completed = directory_entries.build_directory_entries(_request(), repositories, report_settings)

    tasks = completed.data["tasks"]
    assert isinstance(tasks, list)
    assert tasks[0]["directory"] == "Bing Places"
    assert repositories.uploaded[f"documents/{completed.file_path}"].startswith(b"%PDF")
    assert repositories.new_event.call_args.args[1]["kind"] == "directory_entries"


def test_the_real_signup_catalogue_is_readable(report_settings: Settings) -> None:
    catalogue = directory_entries.load_signups(
        report_settings.catalogue_path.parent / "eintragen.yaml"
    )

    assert "Gelbe Seiten" in catalogue.pruefen_ohne_messung
    assert "Jahresabo" in catalogue.verzeichnisse["Gelbe Seiten"].hinweis


def test_an_audit_without_directories_is_refused(
    repositories: MagicMock, report_settings: Settings
) -> None:
    repositories.stored["raw"] = _raw([]).model_dump_json()

    with pytest.raises(RenderError, match="keine Verzeichnisse"):
        directory_entries.build_directory_entries(_request(), repositories, report_settings)


def test_an_unanalysed_audit_is_refused(repositories: MagicMock, report_settings: Settings) -> None:
    repositories.audit.return_value = repositories.audit.return_value.model_copy(
        update={"status": AuditStatus.COLLECTING}
    )

    with pytest.raises(RenderError, match="noch nicht ausgewertet"):
        directory_entries.build_directory_entries(_request(), repositories, report_settings)


def test_a_request_without_audit_is_refused(
    repositories: MagicMock, report_settings: Settings
) -> None:
    with pytest.raises(RenderError, match="fehlt"):
        directory_entries.build_directory_entries(_request({}), repositories, report_settings)


def test_document_requests_dispatch_directory_entries(
    repositories: MagicMock, report_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = MagicMock(return_value=_request())
    monkeypatch.setattr("radarauditor.documents.requests.build_directory_entries", build)

    fulfil_request(_request(), repositories, report_settings)

    build.assert_called_once_with(_request(), repositories, report_settings)
