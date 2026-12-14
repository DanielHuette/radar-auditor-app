from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from radarauditor.config import Settings
from radarauditor.db.models import CheckOutcome, CheckResult, Customer
from radarauditor.quality.checks import DANIEL_REASON, REASON_TEXTS
from radarauditor.quality.models import QualityRaw
from radarauditor.reporting.report import deliverable_path, render_report, site_name
from radarauditor.scoring.catalog import Catalogue
from radarauditor.scoring.evaluator import POINTS, total_score_or_none

QUALITY_TEMPLATE = "quality.html"
QUALITY_FILE_PREFIX = "Qualitaetsbericht"
OUTCOME_NAMES = {
    CheckOutcome.PASSED: "erfüllt",
    CheckOutcome.PARTIAL: "teilweise",
    CheckOutcome.FAILED: "nicht erfüllt",
    CheckOutcome.NOT_MEASURABLE: "nicht gemessen",
    CheckOutcome.SKIPPED: "nicht geprüft",
    CheckOutcome.NOT_APPLICABLE: "trifft nicht zu",
}
OUTCOME_LEVELS: dict[CheckOutcome, Literal["ok", "warn", "bad", "none"]] = {
    CheckOutcome.PASSED: "ok",
    CheckOutcome.PARTIAL: "warn",
    CheckOutcome.FAILED: "bad",
}
SKIP_NAMES = {
    "blog": "Blogbeiträge und Neuigkeiten",
    "produkt_stichprobe": "weitere Produktseiten derselben Vorlage",
    "zeit": "nach Ablauf der Prüfzeit von 90 Minuten nicht mehr erreicht",
    "fehler": "nicht ladbar",
    "fremde_seite": "auf eine andere Webseite weitergeleitet",
    "doppelt": "doppelte Adresse derselben Seite",
}
IMPROVABLE = frozenset({CheckOutcome.FAILED, CheckOutcome.PARTIAL})
HAND_OK = "Von Hand geprüft: in Ordnung."
HAND_FAULT = "Von Hand geprüft: Mängel gefunden."
RULE_TEXTS = {
    "color-contrast": "Text hebt sich zu wenig vom Hintergrund ab",
    "image-alt": "Ein Bild hat keinen beschreibenden Text",
    "input-image-alt": "Eine Schaltfläche aus einem Bild hat keinen beschreibenden Text",
    "role-img-alt": "Eine Grafik hat keinen beschreibenden Text",
    "svg-img-alt": "Ein Symbol hat keinen beschreibenden Text",
    "area-alt": "Ein klickbarer Teil eines Bildes hat keinen beschreibenden Text",
    "object-alt": "Ein eingebettetes Element hat keinen beschreibenden Text",
    "label": "Ein Eingabefeld hat keine Beschriftung",
    "select-name": "Eine Auswahlliste hat keine Beschriftung",
    "input-button-name": "Eine Schaltfläche hat keine Aufschrift",
    "label-title-only": "Ein Eingabefeld ist nur durch einen Hinweis beim Zeigen beschriftet",
    "aria-input-field-name": "Ein Eingabefeld hat keine Beschriftung für Vorleseprogramme",
    "aria-toggle-field-name": "Ein Schalter hat keine Beschriftung für Vorleseprogramme",
    "html-has-lang": "Die Seite gibt nicht an, in welcher Sprache sie geschrieben ist",
    "html-lang-valid": "Die angegebene Sprache der Seite ist ungültig",
    "valid-lang": "Für einen Textabschnitt ist eine ungültige Sprache angegeben",
    "html-xml-lang-mismatch": "Die Seite gibt ihre Sprache widersprüchlich an",
    "heading-order": "Überschriften überspringen eine Gliederungsebene",
    "page-has-heading-one": "Die Seite hat keine Hauptüberschrift",
    "empty-heading": "Eine Überschrift ist leer",
    "link-name": "Ein Link hat keinen Namen, etwa ein Symbol ohne Text",
    "button-name": "Eine Schaltfläche hat keinen Namen, etwa ein Symbol ohne Text",
    "frame-title": "Ein eingebetteter Bereich, etwa eine Karte oder ein Video, hat keinen Titel",
}
OTHER_RULE_TEXT = (
    "Ein Element ist im Seitencode so gekennzeichnet, dass Vorleseprogramme es falsch verstehen"
)
VIEW_NAMES = {"computer": "am Computer", "mobil": "am Handy"}
DEFAULT_UNMEASURED = "Ließ sich nicht messen; diese Prüfung zählt nicht in die Punkte."


class CheckLine(BaseModel):
    check_id: str
    name: str
    outcome: str
    level: str
    finding: str
    why: str
    impact: str


class AreaBlock(BaseModel):
    name: str
    checks: list[CheckLine]


class Improvement(BaseModel):
    name: str
    area: str
    finding: str
    impact: str
    action: str


class PageCount(BaseModel):
    label: str
    count: int


class AccessibilityLaw(BaseModel):
    shop: bool
    booking: bool
    micro_employees: bool | None
    micro_turnover: bool | None

    @property
    def offer_found(self) -> bool:
        return self.shop or self.booking

    @property
    def exception_known(self) -> bool:
        return self.micro_employees is not None and self.micro_turnover is not None

    @property
    def exception_applies(self) -> bool:
        return bool(self.micro_employees) and bool(self.micro_turnover)


class QualityReport(BaseModel):
    customer_name: str
    customer_address: str
    report_date: date
    site: str
    start_url: str
    quick: bool
    total_score: Decimal | None
    improvements: list[Improvement]
    areas: list[AreaBlock]
    pages_measured: int
    templates: int
    deep_pages: int
    skipped: list[PageCount]
    law: AccessibilityLaw
    manual_open: list[str]
    ai_metadata: str
    ai_footer: str


def _first(measured: dict[str, object], key: str) -> dict[str, object]:
    items = measured.get(key)
    if isinstance(items, list) and items and isinstance(items[0], dict):
        return items[0]
    return {}


def finding_text(result: CheckResult) -> str:
    measured = result.measured
    if result.outcome is CheckOutcome.NOT_MEASURABLE:
        reason = str(measured.get("reason", ""))
        return REASON_TEXTS.get(reason, DEFAULT_UNMEASURED)
    if result.outcome is CheckOutcome.SKIPPED:
        return "Gehört nicht zum Umfang dieses Checks."
    if "begruendung" in measured:
        return str(measured["begruendung"])
    if "daniel" in measured:
        note = str(measured.get("notiz", "")).strip()
        return note or (
            "Von Hand geprüft: in Ordnung."
            if measured["daniel"] == "ja"
            else "Von Hand geprüft: Mängel gefunden."
        )
    if result.outcome is CheckOutcome.NOT_APPLICABLE:
        return "Auf der Seite gibt es dazu nichts zu prüfen."
    return _measured_text(result.check_id, result.outcome, measured)


def _count(measured: dict[str, object], key: str) -> int:
    value = measured.get(key)
    if isinstance(value, list | dict):
        return len(value)
    return int(str(value)) if value is not None else 0


def _spots(measured: dict[str, object]) -> int:
    rules = measured.get("rules")
    return sum(int(str(value)) for value in rules.values()) if isinstance(rules, dict) else 0


def _axe_text(passed: bool, measured: dict[str, object], example: dict[str, object]) -> str:
    if passed:
        return f"Auf allen {measured['pages']} geprüften Seiten ohne Befund."
    return (
        f"Auf {measured['affected_pages']} von {measured['pages']} Seiten, "
        f"insgesamt {_spots(measured)} {'Stelle' if _spots(measured) == 1 else 'Stellen'}. "
        "Zum Beispiel: "
        f"{RULE_TEXTS.get(str(example.get('regel', '')), OTHER_RULE_TEXT)} "
        f"({example.get('seite', '')})."
    )


def _measured_text(check_id: str, outcome: CheckOutcome, measured: dict[str, object]) -> str:
    passed = outcome is CheckOutcome.PASSED
    example = _first(measured, "examples")
    if "affected_pages" in measured:
        return _axe_text(passed, measured, example)
    element = example.get("element")
    page = example.get("seite")
    texts: dict[str, tuple[str, str]] = {
        "q8": (
            "Alles ist mit der Tastatur erreichbar.",
            f"{_elements(measured.get('unreached'))} nur mit der Maus erreichbar, "
            f"zum Beispiel {element} auf {page}.",
        ),
        "q9": (
            "Die Tastatur bleibt nirgends hängen.",
            f"Die Tastatur bleibt hängen bei {_first(measured, 'traps').get('element')} "
            f"auf {_first(measured, 'traps').get('seite')}.",
        ),
        "q10": (
            "Die Auswahl mit der Tastatur ist überall sichtbar markiert.",
            f"Bei {measured.get('without_marker')} von {measured.get('stops')} Elementen "
            f"sieht man nicht, dass sie ausgewählt sind, zum Beispiel {element}.",
        ),
        "q11": (
            "Auf allen geprüften Seiten passt alles auf 320 Bildpunkte Breite.",
            f"Auf {_first(measured, 'broken').get('seite')} muss man seitlich schieben.",
        ),
        "q12": (
            "Bei doppelter Vergrößerung bleibt alles vollständig.",
            f"Auf {_first(measured, 'broken').get('seite')} muss man seitlich schieben "
            "oder Inhalte werden abgeschnitten.",
        ),
        "q13": (
            "Mit größeren Abständen bleibt jeder Text vollständig.",
            f"{measured.get('clipped')} Textstellen werden abgeschnitten, zum Beispiel {element}.",
        ),
        "q14": (
            f"Alle {measured.get('targets')} Ziele am Handy sind groß genug.",
            f"{measured.get('too_small')} von {measured.get('targets')} Zielen am Handy sind "
            "zu klein oder liegen zu dicht beieinander.",
        ),
        "q15": (
            "Texte auf Bildern heben sich genug ab.",
            f"„{_first(measured, 'failing').get('text')}“ hat einen Kontrast von "
            f"{_decimal(_first(measured, 'failing').get('kontrast'))} zu 1, nötig sind "
            f"{_decimal(_first(measured, 'failing').get('noetig'))} zu 1.",
        ),
        "q16": (
            "Alle eigenen Videos haben Untertitel.",
            f"Video ohne Untertitel auf {_first(measured, 'missing').get('seite')}.",
        ),
        "r1": ("Ein Impressum ist vorhanden.", "Es wurde kein Impressum gefunden."),
        "r2": (
            "Von jeder geprüften Seite aus verlinkt.",
            _link_gap(measured),
        ),
        "r3": (
            "Von jeder geprüften Seite aus verlinkt.",
            _link_gap(measured),
        ),
        "r4": (
            "Beim ersten Aufruf wurden keine Statistik- oder Werbe-Cookies gesetzt.",
            "Schon vor jeder Einwilligung setzt die Seite Statistik- oder Werbe-Cookies: "
            f"{_cookie_names(measured)}.",
        ),
        "r5": (
            "Keine Seite nennt nur noch die alten Gesetzesnamen.",
            f"Nennt noch {', '.join(_strings(_first(measured, 'veraltet').get('fundstellen')))} "
            f"auf {_first(measured, 'veraltet').get('seite')}.",
        ),
        "s1": (
            f"Auf allen {measured.get('pages')} Unterseiten führt das Logo zur Startseite.",
            f"Auf {_count(measured, 'without_link')} von {measured.get('pages')} Unterseiten "
            "liegt oben links kein Link zur Startseite, zum Beispiel "
            f"{_text(measured, 'without_link')}.",
        ),
        "s2": (
            "Das Menü ist am Computer und am Handy oben zu sehen.",
            f"Oben ist kein Menü zu sehen: {_views(measured.get('ohne_menue'))}.",
        ),
        "s3": (
            "Beim Öffnen verdeckt kein Fenster den Inhalt.",
            f"Beim Öffnen verdeckt ein Fenster {_percent(measured.get('verdeckt'))} "
            f"des Bildschirms {_views([measured.get('ansicht')])}: {measured.get('element')}.",
        ),
        "s4": (
            "Jedes Video, das von selbst startet, hat eine Steuerung zum Anhalten.",
            f"Video ohne Steuerung auf {_first(measured, 'ohne_steuerung').get('seite')}.",
        ),
        "t1": (
            f"Alle {measured.get('pages')} geprüften Seiten sind verschlüsselt.",
            f"Auf {_count(measured, 'unsicher')} von {measured.get('pages')} Seiten fehlt die "
            "Verschlüsselung oder Inhalte werden unverschlüsselt nachgeladen, zum Beispiel "
            f"{_first(measured, 'unsicher').get('seite')}.",
        ),
        "t2": (
            "Die Startseite verlinkt auf eine Seite über den Betrieb.",
            "Die Startseite verlinkt auf keine Seite über den Betrieb oder das Team.",
        ),
    }
    good, bad = texts.get(check_id, (OUTCOME_NAMES[outcome], OUTCOME_NAMES[outcome]))
    return good if passed else bad


def _decimal(value: object) -> str:
    if value is None:
        return ""
    return f"{float(str(value)):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _elements(value: object) -> str:
    return "1 Element ist" if str(value) == "1" else f"{value} Elemente sind"


def _strings(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _text(measured: dict[str, object], key: str) -> str:
    items = _strings(measured.get(key))
    return items[0] if items else ""


def _views(value: object) -> str:
    return " und ".join(VIEW_NAMES.get(item, item) for item in _strings(value))


def _percent(value: object) -> str:
    return f"{float(str(value)) * 100:.0f} Prozent" if value is not None else ""


def _link_gap(measured: dict[str, object]) -> str:
    if not measured.get("found"):
        return "Die Seite wurde nicht gefunden."
    return (
        f"Auf {_count(measured, 'without_link')} von {measured.get('pages')} Seiten fehlt der Link."
    )


def _cookie_names(measured: dict[str, object]) -> str:
    items = measured.get("before_consent")
    if not isinstance(items, list):
        return ""
    return ", ".join(str(item.get("name")) for item in items if isinstance(item, dict))


def improvements(results: list[CheckResult], catalogue: Catalogue) -> list[Improvement]:
    by_id = {result.check_id: result for result in results}
    found: list[tuple[Decimal, Improvement]] = []
    for area in catalogue.areas:
        for check in area.checks:
            result = by_id.get(check.id)
            if result is None or result.outcome not in IMPROVABLE:
                continue
            lost = result.weight * (1 - POINTS[result.outcome])
            found.append(
                (
                    lost,
                    Improvement(
                        name=check.name,
                        area=area.name,
                        finding=finding_text(result),
                        impact=check.customer_impact,
                        action=check.action,
                    ),
                )
            )
    found.sort(key=lambda item: item[0], reverse=True)
    return [improvement for _, improvement in found]


def area_blocks(results: list[CheckResult], catalogue: Catalogue) -> list[AreaBlock]:
    by_id = {result.check_id: result for result in results}
    blocks: list[AreaBlock] = []
    for area in catalogue.areas:
        lines: list[CheckLine] = []
        for check in area.checks:
            result = by_id.get(check.id)
            if result is None or result.outcome is CheckOutcome.SKIPPED:
                continue
            lines.append(
                CheckLine(
                    check_id=check.id,
                    name=check.name,
                    outcome=OUTCOME_NAMES[result.outcome],
                    level=OUTCOME_LEVELS.get(result.outcome, "none"),
                    finding=finding_text(result),
                    why=check.why,
                    impact=check.customer_impact,
                )
            )
        blocks.append(AreaBlock(name=area.name, checks=lines))
    return blocks


def quality_report_context(
    customer: Customer,
    address: str,
    raw: QualityRaw,
    results: list[CheckResult],
    catalogue: Catalogue,
    law: AccessibilityLaw,
) -> QualityReport:
    skipped = Counter(item.reason for item in raw.skipped)
    names = {check.id: check.name for area in catalogue.areas for check in area.checks}
    manual_open = [
        names[result.check_id]
        for result in results
        if result.outcome is CheckOutcome.NOT_MEASURABLE
        and result.measured.get("reason") == DANIEL_REASON
    ]
    judged = not raw.quick
    return QualityReport(
        customer_name=customer.name,
        customer_address=address,
        report_date=datetime.now(UTC).date(),
        site=site_name(customer.website, customer.name),
        start_url=raw.start_url,
        quick=raw.quick,
        total_score=total_score_or_none(results, catalogue),
        improvements=improvements(results, catalogue),
        areas=area_blocks(results, catalogue),
        pages_measured=len(raw.pages),
        templates=len(raw.templates),
        deep_pages=len(raw.deep_pages()),
        skipped=[
            PageCount(label=SKIP_NAMES[reason], count=count) for reason, count in skipped.items()
        ],
        law=law,
        manual_open=manual_open,
        ai_metadata="Teilweise mit künstlicher Intelligenz erstellt"
        if judged
        else "Ohne künstliche Intelligenz erstellt",
        ai_footer=(
            "Sechs Urteile dieses Berichts wurden mit künstlicher Intelligenz erstellt."
            if judged
            else "Dieser Bericht wurde ohne künstliche Intelligenz erstellt."
        ),
    )


def build_quality_report(settings: Settings, audit_id: UUID, report: QualityReport) -> Path:
    output = deliverable_path(settings, audit_id, QUALITY_FILE_PREFIX, report.site)
    return render_report(settings, QUALITY_TEMPLATE, report, output)
