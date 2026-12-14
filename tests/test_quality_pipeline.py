import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from conftest import AUDIT_ID, CUSTOMER_ID, JobFactory, keep_files_in_memory

from radarauditor.config import Settings
from radarauditor.db.crm import CrmCustomer
from radarauditor.db.models import Audit, AuditStatus, AuditType, CheckOutcome, Customer, JobKind
from radarauditor.errors import RadarError
from radarauditor.jobs import worker
from radarauditor.quality import pipeline
from radarauditor.quality.models import DeepScan, PageQuality, QualityRaw, ViewportScan

CRM_ID = UUID("00000000-0000-4000-8000-0000000000f5")
SLOW_CHECKS = ["q17", "q18", "q19", "q20", "q21", "q22", "s1", "s5", "t3"]


def _audit(disabled: list[str] | None = None) -> Audit:
    return Audit(
        id=AUDIT_ID,
        customer_id=CUSTOMER_ID,
        kind="remote",
        status=AuditStatus.REQUESTED,
        requested_at=datetime(2026, 11, 26, tzinfo=UTC),
        finished_at=None,
        total_score=None,
        raw_data_path=f"{AUDIT_ID}/{pipeline.QUALITY_FILE}",
        report_path=None,
        disabled_checks=disabled or [],
        audit_type=AuditType.QUALITY,
    )


def _raw(deep: bool = True) -> QualityRaw:
    page = PageQuality(
        url="https://dach-muster.de/",
        template="t",
        scans=[ViewportScan(viewport="computer"), ViewportScan(viewport="mobil")],
        deep=DeepScan() if deep else None,
    )
    return QualityRaw(
        start_url="https://dach-muster.de/",
        measured_at=datetime(2026, 11, 26, tzinfo=UTC),
        quick=False,
        pages=[page],
    )


@pytest.fixture
def stored(fake_repositories: MagicMock) -> dict[tuple[str, str], bytes]:
    files = keep_files_in_memory(fake_repositories)
    files[("raw", f"{AUDIT_ID}/{pipeline.QUALITY_FILE}")] = _raw().model_dump_json().encode()
    fake_repositories.quality_answers.return_value = [
        {"check_id": "q22", "answer": "ja", "note": ""}
    ]
    return files


@pytest.mark.parametrize(
    ("disabled", "deep", "next_job"),
    [([], True, JobKind.ANALYSE), (SLOW_CHECKS, True, JobKind.SCORE), ([], False, JobKind.SCORE)],
)
async def test_collect_stores_the_scan_and_asks_claude_only_when_needed(
    fake_repositories: MagicMock,
    stored: dict[tuple[str, str], bytes],
    sample_customer: Customer,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    disabled: list[str],
    deep: bool,
    next_job: JobKind,
) -> None:
    collect = AsyncMock(return_value=_raw(deep))
    monkeypatch.setattr(pipeline, "collect_quality", collect)
    monkeypatch.setattr(pipeline, "BrowserService", MagicMock())
    await pipeline.collect(_audit(disabled), sample_customer, fake_repositories, settings)
    assert collect.call_args.args[1] is (disabled == SLOW_CHECKS)
    fake_repositories.update_audit.assert_called_once_with(
        AUDIT_ID, raw_data_path=f"{AUDIT_ID}/{pipeline.QUALITY_FILE}"
    )
    fake_repositories.enqueue.assert_called_once_with(next_job, CUSTOMER_ID, AUDIT_ID)


async def test_collect_needs_a_website(
    fake_repositories: MagicMock, sample_customer: Customer, settings: Settings
) -> None:
    with pytest.raises(RadarError, match="Webseite"):
        await pipeline.collect(
            _audit(),
            sample_customer.model_copy(update={"website": None}),
            fake_repositories,
            settings,
        )


def test_analyse_stores_judgements_and_queues_scoring(
    fake_repositories: MagicMock,
    stored: dict[tuple[str, str], bytes],
    settings: Settings,
    make_job: JobFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def claude(folder: Path, _: Settings, **__: object) -> None:
        answer = {
            "judgements": [
                {"check_id": "q18", "verdict": "bestanden", "uncertain": False, "reason": "Klar."}
            ]
        }
        (folder / "urteile.json").write_text(json.dumps(answer), encoding="utf-8")

    monkeypatch.setattr(pipeline.judge, "run_claude_code", claude)
    pipeline.analyse(make_job(JobKind.ANALYSE), _audit(), fake_repositories, settings)
    assert ("raw", f"{AUDIT_ID}/{pipeline.JUDGEMENTS_FILE}") in stored
    fake_repositories.set_audit_status.assert_called_once_with(AUDIT_ID, AuditStatus.ANALYSED)
    fake_repositories.enqueue.assert_called_once_with(JobKind.SCORE, CUSTOMER_ID, AUDIT_ID)


def test_score_uses_hand_answers_and_queues_the_report(
    fake_repositories: MagicMock, stored: dict[tuple[str, str], bytes], settings: Settings
) -> None:
    pipeline.score(_audit(), fake_repositories, settings)
    results = {
        result.check_id: result for result in fake_repositories.save_check_results.call_args.args[0]
    }
    assert results["q22"].outcome is CheckOutcome.PASSED
    assert results["q18"].measured == {"reason": "claude_fehlt"}
    fake_repositories.set_total_score.assert_called_once()
    fake_repositories.set_audit_status.assert_called_once_with(AUDIT_ID, AuditStatus.SCORED)
    fake_repositories.enqueue.assert_called_once_with(JobKind.REPORT, CUSTOMER_ID, AUDIT_ID)


def test_report_uploads_the_pdf_and_reads_the_law_fields(
    fake_repositories: MagicMock,
    stored: dict[tuple[str, str], bytes],
    sample_customer: Customer,
    settings: Settings,
    tmp_path: Path,
) -> None:
    pipeline.score(_audit(), fake_repositories, settings)
    fake_repositories.check_results.return_value = (
        fake_repositories.save_check_results.call_args.args[0]
    )
    fake_repositories.customer.return_value = sample_customer.model_copy(
        update={"crm_customer_id": CRM_ID}
    )
    fake_repositories.crm_customer.return_value = CrmCustomer(
        id=CRM_ID, name="Dach", micro_employees=True, micro_turnover=True
    )
    templates = Path(__file__).resolve().parents[1] / "templates"
    configured = settings.model_copy(
        update={"analysis_project_dir": tmp_path, "templates_dir": templates}
    )
    pipeline.report(_audit(), fake_repositories, configured)
    fake_repositories.crm_customer.assert_called_once_with(CRM_ID)
    fake_repositories.set_audit_status.assert_called_with(AUDIT_ID, AuditStatus.REPORTED)
    name = fake_repositories.upload.call_args.args[1]
    assert name.startswith(f"{AUDIT_ID}/Qualitaetsbericht_")


async def test_worker_routes_quality_jobs_to_the_quality_pipeline(
    fake_repositories: MagicMock,
    settings: Settings,
    make_job: JobFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_repositories.audit.return_value = _audit()
    score = MagicMock()
    monkeypatch.setattr(pipeline, "score", score)
    await worker.run_job(make_job(JobKind.SCORE), fake_repositories, settings)
    score.assert_called_once()
    fake_repositories.save_check_results.assert_not_called()
