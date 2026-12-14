import logging
import tempfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import yaml
from pydantic import BaseModel, Field, ValidationError

from radarauditor.collectors.snapshot import DirectoryHit, RawAudit
from radarauditor.config import Settings
from radarauditor.db.models import Audit, AuditStatus, Customer, Document, DocumentKind
from radarauditor.db.repositories import Repositories
from radarauditor.documents.builder import DOCUMENT_ISSUED_EVENT, DOCUMENTS_BUCKET
from radarauditor.errors import ConfigurationError, RenderError
from radarauditor.rendering import filename_slug, render_template, write_pdf
from radarauditor.reporting.report import REPORT_TEMPLATE_DIR
from radarauditor.scoring.checks.h_verzeichnisse import nap_mismatches

logger = logging.getLogger(__name__)

TEMPLATE = "directory_entries.html"
RAW_BUCKET = "raw"
SIGNUP_FILE = "eintragen.yaml"
SKIPPED_DIRECTORIES = frozenset({"Wikidata", "Google Unternehmensprofil"})
ANALYSED_STATUSES = frozenset({AuditStatus.ANALYSED, AuditStatus.REPORTED})
MISMATCH_LABEL = {"phone": "Telefonnummer", "address": "Adresse"}

MISSING_AUDIT = "Die Prüfung fehlt in der Anforderung."
NOT_ANALYSED = "Die Prüfung ist noch nicht ausgewertet."
OTHER_CUSTOMER = "Die Prüfung gehört zu einem anderen Kunden."
NO_RAW_DATA = "Zu dieser Prüfung gibt es keine Rohdaten."
NO_DIRECTORIES = "Diese Prüfung hat keine Verzeichnisse geprüft."


class Signup(BaseModel):
    url: str | None = None
    hinweis: str = ""


class SignupCatalogue(BaseModel):
    pruefen_ohne_messung: list[str] = Field(default_factory=list)
    verzeichnisse: dict[str, Signup] = Field(default_factory=dict)


@dataclass(frozen=True)
class EntryTask:
    directory: str
    action: str
    reason: str
    listing_url: str | None
    signup_url: str | None
    note: str


@dataclass(frozen=True)
class BusinessData:
    name: str
    street: str
    postal_code: str
    city: str
    phone: str
    website: str
    industry: str
    description: str


@dataclass(frozen=True)
class EntrySheet:
    customer_name: str
    audit_date: datetime
    business: BusinessData
    tasks: list[EntryTask]
    unchecked: list[EntryTask]
    ai_metadata: str = "Erstellt von einem Programm aus Messwerten"
    ai_footer: str = "Dieses Blatt stellt ein Programm aus den Messwerten der Prüfung zusammen."


def load_signups(path: Path) -> SignupCatalogue:
    try:
        return SignupCatalogue.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise ConfigurationError(f"signup catalogue {path} is unreadable: {error}") from error


def tasks_from(raw: RawAudit, signups: SignupCatalogue) -> list[EntryTask]:
    tasks: list[EntryTask] = []
    for hit in raw.directories:
        if hit.directory in SKIPPED_DIRECTORIES:
            continue
        task = _task(raw, hit, signups.verzeichnisse.get(hit.directory, Signup()))
        if task is not None:
            tasks.append(task)
    return sorted(tasks, key=lambda task: (task.action != "eintragen", task.directory))


def _task(raw: RawAudit, hit: DirectoryHit, signup: Signup) -> EntryTask | None:
    listing = None if hit.listing_url is None else str(hit.listing_url)
    if not hit.found:
        if hit.delivered == 0:
            return None
        return EntryTask(
            hit.directory, "eintragen", "Kein Eintrag gefunden.", None, signup.url, signup.hinweis
        )
    wrong = [MISMATCH_LABEL[field] for field in nap_mismatches(raw, hit)]
    if not wrong:
        return None
    reason = f"Eintrag gefunden, aber {' und '.join(wrong)} weicht ab."
    return EntryTask(hit.directory, "korrigieren", reason, listing, signup.url, signup.hinweis)


def unchecked_from(raw: RawAudit, signups: SignupCatalogue) -> list[EntryTask]:
    checked = {hit.directory for hit in raw.directories}
    return [
        EntryTask(
            name,
            "nachsehen",
            "Wird von der Prüfung nicht gemessen.",
            None,
            signups.verzeichnisse.get(name, Signup()).url,
            signups.verzeichnisse.get(name, Signup()).hinweis,
        )
        for name in signups.pruefen_ohne_messung
        if name not in checked
    ]


def business_from(raw: RawAudit, customer: Customer) -> BusinessData:
    facts = raw.business
    place = raw.place
    return BusinessData(
        name=(facts.name if facts and facts.name else customer.name),
        street=(facts.street or "") if facts else "",
        postal_code=(facts.postal_code or "") if facts else "",
        city=(facts.city if facts and facts.city else customer.city),
        phone=(facts.phone or "") if facts else "",
        website="" if customer.website is None else str(customer.website),
        industry=customer.industry,
        description=(place.description or "") if place else "",
    )


def sheet_html(templates_dir: Path, sheet: EntrySheet) -> str:
    return render_template(templates_dir / REPORT_TEMPLATE_DIR, TEMPLATE, {"report": sheet})


def build_directory_entries(
    document: Document, repositories: Repositories, settings: Settings
) -> Document:
    audit = _analysed_audit(document, repositories)
    customer = repositories.customer(document.customer_id)
    raw = _load_raw(audit, repositories)
    if not raw.directories:
        raise RenderError(NO_DIRECTORIES)
    signups = load_signups(settings.catalogue_path.parent / SIGNUP_FILE)
    sheet = EntrySheet(
        customer_name=customer.name,
        audit_date=audit.requested_at,
        business=business_from(raw, customer),
        tasks=tasks_from(raw, signups),
        unchecked=unchecked_from(raw, signups),
    )
    remote_path = _render_and_upload(document, customer, sheet, repositories, settings)
    completed = repositories.complete_document(
        document.model_copy(
            update={
                "issued_on": datetime.now(UTC).date(),
                "data": {
                    "audit_id": str(audit.id),
                    "tasks": [asdict(task) for task in sheet.tasks],
                },
                "file_path": remote_path,
            }
        )
    )
    repositories.new_event(
        DOCUMENT_ISSUED_EVENT,
        {
            "document_id": str(completed.id),
            "customer_id": str(customer.id),
            "kind": DocumentKind.DIRECTORY_ENTRIES.value,
            "audit_id": str(audit.id),
            "file_path": remote_path,
        },
    )
    logger.info("Issued %d directory tasks for customer %s", len(sheet.tasks), customer.id)
    return completed


def _analysed_audit(document: Document, repositories: Repositories) -> Audit:
    try:
        audit_id = UUID(str(document.data.get("audit_id")))
    except ValueError as exc:
        raise RenderError(MISSING_AUDIT) from exc
    audit = repositories.audit(audit_id)
    if audit.customer_id != document.customer_id:
        raise RenderError(OTHER_CUSTOMER)
    if audit.status not in ANALYSED_STATUSES:
        raise RenderError(NOT_ANALYSED)
    return audit


def _load_raw(audit: Audit, repositories: Repositories) -> RawAudit:
    if audit.raw_data_path is None:
        raise RenderError(NO_RAW_DATA)
    with tempfile.TemporaryDirectory(prefix="radar-entries-") as scratch:
        local = repositories.download(RAW_BUCKET, audit.raw_data_path, Path(scratch) / "raw.json")
        return RawAudit.model_validate_json(local.read_text(encoding="utf-8"))


def _render_and_upload(
    document: Document,
    customer: Customer,
    sheet: EntrySheet,
    repositories: Repositories,
    settings: Settings,
) -> str:
    file_name = (
        f"Verzeichniseintraege_{filename_slug(customer.name)}_{sheet.audit_date:%Y-%m-%d}.pdf"
    )
    with tempfile.TemporaryDirectory(prefix="radar-entries-pdf-") as scratch:
        output = write_pdf(sheet_html(settings.templates_dir, sheet), Path(scratch) / file_name)
        return repositories.upload(
            DOCUMENTS_BUCKET, f"{customer.id}/{document.id}/{file_name}", output
        )
