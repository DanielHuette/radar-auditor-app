from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest

from radarauditor.config import Settings
from radarauditor.db.models import CheckOutcome, CheckResult, Customer
from radarauditor.quality.catalog import load_quality_catalogue
from radarauditor.quality.checks import DANIEL_REASON, evaluate_quality
from radarauditor.quality.models import PageQuality, QualityRaw, SkippedPage, ViewportScan
from radarauditor.quality.report import (
    AccessibilityLaw,
    area_blocks,
    build_quality_report,
    finding_text,
    improvements,
    quality_report_context,
)

CATALOGUE = load_quality_catalogue(Path("config/qualitaetskatalog.yaml"))
AUDIT_ID = UUID("00000000-0000-4000-8000-0000000000e2")
CUSTOMER = Customer(
    id=UUID("00000000-0000-4000-8000-0000000000c2"),
    name="Malerbetrieb Muster",
    website="https://maler-muster.de/",
    industry="maler",
    city="Münster",
    created_at=datetime(2026, 11, 1, tzinfo=UTC),
)


def _result(check_id: str, outcome: CheckOutcome, measured: dict[str, object]) -> CheckResult:
    return CheckResult(
        id=AUDIT_ID,
        audit_id=AUDIT_ID,
        check_id=check_id,
        area="barrierefreiheit",
        outcome=outcome,
        measured=measured,
        weight=Decimal(1),
    )


def _raw(quick: bool = False) -> QualityRaw:
    page = PageQuality(
        url="https://maler-muster.de/",
        template="start",
        scans=[ViewportScan(viewport="computer"), ViewportScan(viewport="mobil", targets_total=4)],
        legal_notice_linked=True,
    )
    return QualityRaw(
        start_url="https://maler-muster.de/",
        measured_at=datetime(2026, 11, 26, tzinfo=UTC),
        quick=quick,
        pages=[page],
        skipped=[SkippedPage(url="https://maler-muster.de/blog/a", reason="blog")] * 3,
        legal_notice_url="https://maler-muster.de/impressum",
        templates={"start": 1},
    )


@pytest.mark.parametrize(
    ("result", "text"),
    [
        (
            _result(
                "q1",
                CheckOutcome.PASSED,
                {"pages": 4, "affected_pages": 0, "rules": {}, "examples": []},
            ),
            "Auf allen 4 geprüften Seiten ohne Befund.",
        ),
        (
            _result(
                "q1",
                CheckOutcome.FAILED,
                {
                    "pages": 4,
                    "affected_pages": 3,
                    "rules": {"color-contrast": 5},
                    "examples": [
                        {
                            "regel": "color-contrast",
                            "hilfe": "Elemente müssen",
                            "seite": "https://a.de/",
                        }
                    ],
                },
            ),
            "Auf 3 von 4 Seiten, insgesamt 5 Stellen. Zum Beispiel: Text hebt sich zu wenig "
            "vom Hintergrund ab (https://a.de/).",
        ),
        (
            _result(
                "q7",
                CheckOutcome.FAILED,
                {
                    "pages": 1,
                    "affected_pages": 1,
                    "rules": {"aria-allowed-attr": 1},
                    "examples": [{"regel": "aria-allowed-attr", "seite": "https://a.de/"}],
                },
            ),
            "Auf 1 von 1 Seiten, insgesamt 1 Stelle. Zum Beispiel: Ein Element ist im Seitencode "
            "so gekennzeichnet, dass Vorleseprogramme es falsch verstehen (https://a.de/).",
        ),
        (
            _result(
                "q15",
                CheckOutcome.FAILED,
                {"failing": [{"text": "Wir streichen", "kontrast": 1.19, "noetig": 3.0}]},
            ),
            "„Wir streichen“ hat einen Kontrast von 1,19 zu 1, nötig sind 3 zu 1.",
        ),
        (
            _result(
                "q8",
                CheckOutcome.PARTIAL,
                {"unreached": 1, "examples": [{"element": "Element „Angebot“", "seite": "a"}]},
            ),
            "1 Element ist nur mit der Maus erreichbar, zum Beispiel Element „Angebot“ auf a.",
        ),
        (
            _result("q22", CheckOutcome.NOT_MEASURABLE, {"reason": DANIEL_REASON}),
            "Wird von Hand geprüft; bis dahin zählt diese Prüfung nicht in die Punkte.",
        ),
        (
            _result("q22", CheckOutcome.PASSED, {"daniel": "ja", "notiz": ""}),
            "Von Hand geprüft: in Ordnung.",
        ),
        (
            _result(
                "q21", CheckOutcome.FAILED, {"daniel": "nein", "notiz": "Fehlermeldung fehlt."}
            ),
            "Fehlermeldung fehlt.",
        ),
        (
            _result(
                "q18",
                CheckOutcome.PARTIAL,
                {"urteil": "teilweise", "begruendung": "Zweimal „hier“."},
            ),
            "Zweimal „hier“.",
        ),
        (
            _result(
                "r4", CheckOutcome.FAILED, {"before_consent": [{"name": "_ga"}, {"name": "_fbp"}]}
            ),
            "Schon vor jeder Einwilligung setzt die Seite Statistik- oder Werbe-Cookies: "
            "_ga, _fbp.",
        ),
        (
            _result(
                "r2", CheckOutcome.PARTIAL, {"found": True, "pages": 10, "without_link": ["a"]}
            ),
            "Auf 1 von 10 Seiten fehlt der Link.",
        ),
        (
            _result("q14", CheckOutcome.NOT_APPLICABLE, {"targets": 0}),
            "Auf der Seite gibt es dazu nichts zu prüfen.",
        ),
    ],
)
def test_findings_are_plain_sentences(result: CheckResult, text: str) -> None:
    assert finding_text(result) == text


def test_area_blocks_hide_skipped_checks() -> None:
    results = evaluate_quality(AUDIT_ID, _raw(), CATALOGUE, None, {}, frozenset({"q17"}))
    blocks = area_blocks(results, CATALOGUE)
    assert "q17" not in [line.check_id for line in blocks[0].checks]
    assert blocks[1].name == "Pflichtangaben"


def _weighted(check_id: str, outcome: CheckOutcome, weight: str) -> CheckResult:
    return _result(check_id, outcome, {}).model_copy(update={"weight": Decimal(weight)})


def test_improvements_list_only_faults_with_the_largest_loss_first() -> None:
    results = [
        _weighted("q1", CheckOutcome.PARTIAL, "4"),
        _weighted("q2", CheckOutcome.PASSED, "9"),
        _weighted("r1", CheckOutcome.FAILED, "3"),
        _weighted("s3", CheckOutcome.NOT_MEASURABLE, "9"),
        _weighted("t2", CheckOutcome.FAILED, "1"),
    ]
    found = improvements(results, CATALOGUE)
    assert [item.name for item in found] == [
        "Ein Impressum ist vorhanden",
        "Text hebt sich genug vom Hintergrund ab",
        "Die Seite zeigt, wer dahintersteht",
    ]
    assert found[0].area == "Pflichtangaben"
    assert found[0].action == "Ein Impressum mit Name, Anschrift und Kontaktwegen anlegen."


def test_context_names_open_hand_checks_skipped_pages_and_the_law() -> None:
    results = evaluate_quality(AUDIT_ID, _raw(), CATALOGUE, None, {}, frozenset())
    law = AccessibilityLaw(shop=True, booking=False, micro_employees=True, micro_turnover=False)
    report = quality_report_context(CUSTOMER, "Münster", _raw(), results, CATALOGUE, law)
    assert "Startseite und Kontakt funktionieren mit einem Vorleseprogramm" in report.manual_open
    assert [(item.label, item.count) for item in report.skipped] == [
        ("Blogbeiträge und Neuigkeiten", 3)
    ]
    assert law.exception_known and not law.exception_applies
    assert report.ai_footer.startswith("Sechs Urteile")
    assert report.improvements


def test_quick_check_report_is_marked_without_artificial_intelligence(
    settings: Settings, tmp_path: Path
) -> None:
    raw = _raw(quick=True)
    slow = frozenset({"q17", "q18", "q19", "q20", "q21", "q22", "s1", "s5", "t3"})
    results = evaluate_quality(AUDIT_ID, raw, CATALOGUE, None, {}, slow)
    law = AccessibilityLaw(shop=False, booking=False, micro_employees=None, micro_turnover=None)
    report = quality_report_context(CUSTOMER, "Münster", raw, results, CATALOGUE, law)
    assert report.ai_metadata == "Ohne künstliche Intelligenz erstellt"
    templates = Path(__file__).resolve().parents[1] / "templates"
    output = build_quality_report(
        settings.model_copy(update={"analysis_project_dir": tmp_path, "templates_dir": templates}),
        AUDIT_ID,
        report,
    )
    assert output.name == "Qualitaetsbericht_maler-muster.de.pdf"
    assert output.read_bytes().startswith(b"%PDF")
