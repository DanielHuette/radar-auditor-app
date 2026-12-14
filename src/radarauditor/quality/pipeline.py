import asyncio
import logging
from uuid import UUID

from radarauditor.collectors import legal_notice
from radarauditor.collectors.browser import BrowserService
from radarauditor.config import Settings
from radarauditor.db.models import Audit, AuditStatus, Customer, Job, JobKind
from radarauditor.db.repositories import Repositories
from radarauditor.errors import RadarError, StorageError
from radarauditor.quality import judge
from radarauditor.quality.catalog import CLAUDE, load_quality_catalogue
from radarauditor.quality.checks import evaluate_quality, is_quick
from radarauditor.quality.collect import collect_quality, limits_from
from radarauditor.quality.models import Judgements, ManualAnswer, QualityRaw
from radarauditor.quality.report import (
    AccessibilityLaw,
    build_quality_report,
    quality_report_context,
)
from radarauditor.reporting.report import location_address
from radarauditor.scoring.evaluator import total_score_or_none

logger = logging.getLogger(__name__)

RAW_BUCKET = "raw"
REPORTS_BUCKET = "reports"
QUALITY_FILE = "qualitaet.json"
JUDGEMENTS_FILE = "qualitaet_urteile.json"
FILES_DIR = "qualitaet"
AUDIT_REPORTED_EVENT = "audit.reported"
NO_WEBSITE = "Für das Qualitäts-Audit fehlt beim Kunden die Webseite."


def _raw_path(audit_id: UUID, name: str) -> str:
    return f"{audit_id}/{name}"


def load_quality_raw(audit: Audit, repositories: Repositories) -> QualityRaw:
    if audit.raw_data_path is None:
        raise RadarError(f"audit {audit.id} has no quality data")
    content = repositories.download_bytes(RAW_BUCKET, audit.raw_data_path)
    return QualityRaw.model_validate_json(content)


def load_judgements(audit_id: UUID, repositories: Repositories) -> Judgements | None:
    try:
        content = repositories.download_bytes(RAW_BUCKET, _raw_path(audit_id, JUDGEMENTS_FILE))
    except StorageError:
        return None
    return Judgements.model_validate_json(content)


def manual_answers(audit_id: UUID, repositories: Repositories) -> dict[str, ManualAnswer]:
    return {
        str(row["check_id"]): ManualAnswer.model_validate(row)
        for row in repositories.quality_answers(audit_id)
    }


def needs_judgement(audit: Audit, settings: Settings) -> bool:
    catalogue = load_quality_catalogue(settings.quality_catalogue_path)
    return any(
        check.measurement == CLAUDE and check.id not in audit.disabled_checks
        for area in catalogue.areas
        for check in area.checks
    )


async def collect(
    audit: Audit, customer: Customer, repositories: Repositories, settings: Settings
) -> None:
    if customer.website is None:
        raise RadarError(NO_WEBSITE)
    catalogue = load_quality_catalogue(settings.quality_catalogue_path)
    repositories.set_audit_status(audit.id, AuditStatus.COLLECTING)

    async def upload(name: str, payload: bytes) -> str:
        remote = _raw_path(audit.id, f"{FILES_DIR}/{name}")
        return await asyncio.to_thread(repositories.upload_bytes, RAW_BUCKET, remote, payload)

    async with BrowserService(
        settings.browser_profile_dir, channel=settings.browser_channel
    ) as reader:
        raw = await collect_quality(
            str(customer.website),
            is_quick(catalogue, frozenset(audit.disabled_checks)),
            limits_from(catalogue),
            settings.axe_dir,
            settings.browser_channel,
            upload,
            legal_notice.BrowserReader(reader),
        )
    path = repositories.upload_bytes(
        RAW_BUCKET, _raw_path(audit.id, QUALITY_FILE), raw.model_dump_json().encode("utf-8")
    )
    repositories.update_audit(audit.id, raw_data_path=path)
    if needs_judgement(audit, settings) and raw.deep_pages():
        repositories.set_audit_status(audit.id, AuditStatus.AWAITING_ANALYSIS)
        repositories.enqueue(JobKind.ANALYSE, audit.customer_id, audit.id)
        return
    repositories.set_audit_status(audit.id, AuditStatus.COLLECTED)
    repositories.enqueue(JobKind.SCORE, audit.customer_id, audit.id)


def analyse(job: Job, audit: Audit, repositories: Repositories, settings: Settings) -> None:
    raw = load_quality_raw(audit, repositories)
    folder = settings.radar_work_dir / judge.WORK_DIR / str(job.id)
    judgements = judge.judge(
        folder, raw, lambda remote: repositories.download_bytes(RAW_BUCKET, remote), settings
    )
    repositories.upload_bytes(
        RAW_BUCKET,
        _raw_path(audit.id, JUDGEMENTS_FILE),
        judgements.model_dump_json().encode("utf-8"),
    )
    repositories.set_audit_status(audit.id, AuditStatus.ANALYSED)
    repositories.enqueue(JobKind.SCORE, audit.customer_id, audit.id)


def score(audit: Audit, repositories: Repositories, settings: Settings) -> None:
    catalogue = load_quality_catalogue(settings.quality_catalogue_path)
    raw = load_quality_raw(audit, repositories)
    results = evaluate_quality(
        audit.id,
        raw,
        catalogue,
        load_judgements(audit.id, repositories),
        manual_answers(audit.id, repositories),
        frozenset(audit.disabled_checks),
    )
    repositories.save_check_results(results)
    repositories.set_total_score(audit.id, total_score_or_none(results, catalogue))
    repositories.set_audit_status(audit.id, AuditStatus.SCORED)
    repositories.enqueue(JobKind.REPORT, audit.customer_id, audit.id)


def _law(customer: Customer, raw: QualityRaw, repositories: Repositories) -> AccessibilityLaw:
    employees: bool | None = None
    turnover: bool | None = None
    if customer.crm_customer_id is not None:
        crm = repositories.crm_customer(customer.crm_customer_id)
        employees, turnover = crm.micro_employees, crm.micro_turnover
    return AccessibilityLaw(
        shop=raw.shop_detected,
        booking=raw.booking_detected,
        micro_employees=employees,
        micro_turnover=turnover,
    )


def _address(customer: Customer, repositories: Repositories) -> str:
    locations = repositories.locations(customer.id)
    return location_address(locations[0]) if locations else customer.city


def report(audit: Audit, repositories: Repositories, settings: Settings) -> None:
    catalogue = load_quality_catalogue(settings.quality_catalogue_path)
    customer = repositories.customer(audit.customer_id)
    raw = load_quality_raw(audit, repositories)
    context = quality_report_context(
        customer,
        _address(customer, repositories),
        raw,
        repositories.check_results(audit.id),
        catalogue,
        _law(customer, raw, repositories),
    )
    pdf = build_quality_report(settings, audit.id, context)
    report_path = repositories.upload(REPORTS_BUCKET, f"{audit.id}/{pdf.name}", pdf)
    repositories.update_audit(audit.id, report_path=report_path)
    repositories.set_audit_status(audit.id, AuditStatus.REPORTED)
    repositories.new_event(
        AUDIT_REPORTED_EVENT,
        {
            "customer_id": str(audit.customer_id),
            "audit_id": str(audit.id),
            "report_path": report_path,
        },
    )
