from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid5

from radarauditor.db.models import CheckOutcome, CheckResult
from radarauditor.quality.catalog import CLAUDE, DANIEL
from radarauditor.quality.models import (
    AxeRule,
    Judgement,
    Judgements,
    ManualAnswer,
    PageQuality,
    QualityRaw,
    Structure,
)
from radarauditor.scoring.catalog import Catalogue, CheckDefinition

Thresholds = dict[str, float | int | str]
Result = tuple[CheckOutcome, dict[str, object]]
Measure = Callable[[QualityRaw, Thresholds], Result]

DANIEL_REASON = "daniel_pruefung"
NOT_CHECKABLE_REASON = "nicht_pruefbar"
NO_JUDGEMENT_REASON = "claude_fehlt"
NO_PAGES_REASON = "keine_seite"
NO_DEEP_REASON = "keine_tiefe_messung"
NO_COOKIES_REASON = "keine_cookie_messung"
SKIPPED_REASON = "In den Einstellungen abgeschaltet"
REST_RULES = "rest"
WCAG_TAG_PREFIX = "wcag"
MAX_EXAMPLES = 5
WEIGHT_PLACES = Decimal("0.001")
AXE_CHECKS = ("q1", "q2", "q3", "q4", "q5", "q6", "q7")
CLAIMING_CHECKS = ("q1", "q2", "q3", "q4", "q5", "q6", "q14")
REASON_TEXTS = {
    DANIEL_REASON: "Wird von Hand geprüft; bis dahin zählt diese Prüfung nicht in die Punkte.",
    NOT_CHECKABLE_REASON: "Ließ sich auch von Hand nicht prüfen.",
    NO_JUDGEMENT_REASON: "Das Urteil fehlt; diese Prüfung zählt nicht in die Punkte.",
    NO_PAGES_REASON: "Keine Seite ließ sich messen.",
    NO_DEEP_REASON: "Keine Vertreterseite ließ sich vertieft messen.",
    NO_COOKIES_REASON: "Die Startseite ließ sich für die Cookie-Messung nicht laden.",
}
VERDICTS = {
    "bestanden": CheckOutcome.PASSED,
    "teilweise": CheckOutcome.PARTIAL,
    "nicht_bestanden": CheckOutcome.FAILED,
    "nicht_anwendbar": CheckOutcome.NOT_APPLICABLE,
}
ANSWERS = {"ja": CheckOutcome.PASSED, "nein": CheckOutcome.FAILED}


def _rules(thresholds: Thresholds) -> set[str]:
    return {rule.strip() for rule in str(thresholds.get("rules", "")).split(",") if rule.strip()}


def claimed_rules(catalogue: Catalogue) -> set[str]:
    claimed: set[str] = set()
    for area in catalogue.areas:
        for check in area.checks:
            if check.id in CLAIMING_CHECKS:
                claimed |= _rules(check.thresholds)
    return claimed


def _matches(rule: AxeRule, wanted: set[str], claimed: set[str]) -> bool:
    if REST_RULES in wanted:
        is_wcag = any(tag.startswith(WCAG_TAG_PREFIX) for tag in rule.tags)
        return is_wcag and rule.rule not in claimed
    return rule.rule in wanted


def share_outcome(affected: int, total: int, partial_share: float) -> CheckOutcome:
    if affected == 0:
        return CheckOutcome.PASSED
    if affected / total <= partial_share:
        return CheckOutcome.PARTIAL
    return CheckOutcome.FAILED


def axe_check(raw: QualityRaw, thresholds: Thresholds, claimed: set[str]) -> Result:
    if not raw.pages:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    wanted = _rules(thresholds)
    counts: dict[str, int] = {}
    examples: list[dict[str, object]] = []
    affected = 0
    for page in raw.pages:
        hits = [
            (scan.viewport, rule)
            for scan in page.scans
            for rule in scan.violations
            if _matches(rule, wanted, claimed)
        ]
        if hits:
            affected += 1
        for viewport, rule in hits:
            counts[rule.rule] = counts.get(rule.rule, 0) + rule.count
            if len(examples) < MAX_EXAMPLES and rule.nodes:
                node = rule.nodes[0]
                examples.append(
                    {
                        "seite": page.url,
                        "ansicht": viewport,
                        "regel": rule.rule,
                        "hilfe": rule.help,
                        "stelle": node.target,
                        "befund": node.summary,
                    }
                )
    outcome = share_outcome(
        affected, len(raw.pages), float(thresholds.get("partial_max_page_share", 0))
    )
    return outcome, {
        "pages": len(raw.pages),
        "affected_pages": affected,
        "rules": counts,
        "examples": examples,
    }


def _deep(raw: QualityRaw) -> list[PageQuality]:
    return raw.deep_pages()


def keyboard_reach(raw: QualityRaw, thresholds: Thresholds) -> Result:
    walks = [(page.url, page.deep.walk) for page in _deep(raw) if page.deep and page.deep.walk]
    if not walks:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    unreached = [{"seite": url, "element": item} for url, walk in walks for item in walk.unreached]
    limit = int(thresholds.get("partial_max_elements", 0))
    if not unreached:
        outcome = CheckOutcome.PASSED
    elif len(unreached) <= limit:
        outcome = CheckOutcome.PARTIAL
    else:
        outcome = CheckOutcome.FAILED
    incomplete = [url for url, walk in walks if not walk.complete and walk.trapped_at is None]
    return outcome, {
        "pages": len(walks),
        "unreached": len(unreached),
        "examples": unreached[:MAX_EXAMPLES],
        "incomplete_pages": incomplete,
    }


def keyboard_trap(raw: QualityRaw, thresholds: Thresholds) -> Result:
    walks = [(page.url, page.deep.walk) for page in _deep(raw) if page.deep and page.deep.walk]
    if not walks:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    traps = [{"seite": url, "element": walk.trapped_at} for url, walk in walks if walk.trapped_at]
    outcome = CheckOutcome.FAILED if traps else CheckOutcome.PASSED
    return outcome, {"pages": len(walks), "traps": traps}


def focus_visible(raw: QualityRaw, thresholds: Thresholds) -> Result:
    stops = [
        (page.url, stop)
        for page in _deep(raw)
        if page.deep and page.deep.walk
        for stop in page.deep.walk.stops
        if stop.visible_change is not None
    ]
    if not stops:
        if any(page.deep and page.deep.walk for page in _deep(raw)):
            return CheckOutcome.NOT_APPLICABLE, {"stops": 0}
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    hidden = [(url, stop) for url, stop in stops if not stop.visible_change]
    share = len(hidden) / len(stops)
    if share <= float(thresholds.get("passed_max_share", 0)):
        outcome = CheckOutcome.PASSED
    elif share <= float(thresholds.get("partial_max_share", 0)):
        outcome = CheckOutcome.PARTIAL
    else:
        outcome = CheckOutcome.FAILED
    return outcome, {
        "stops": len(stops),
        "without_marker": len(hidden),
        "examples": [{"seite": url, "element": stop.description} for url, stop in hidden][
            :MAX_EXAMPLES
        ],
    }


def _reflow(raw: QualityRaw, thresholds: Thresholds, zoomed: bool) -> Result:
    measured = [
        (page.url, page.deep.zoomed if zoomed else page.deep.narrow)
        for page in _deep(raw)
        if page.deep is not None
    ]
    results = [(url, item) for url, item in measured if item is not None]
    if not results:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    tolerance = int(thresholds.get("tolerance_px", 0))
    broken = [
        {
            "seite": url,
            "ueberstand_px": item.overflow_px,
            "elemente": item.offenders[:3],
            "abgeschnitten": item.clipped[:3],
        }
        for url, item in results
        if item.overflow_px > tolerance or item.offenders or (zoomed and item.clipped)
    ]
    outcome = share_outcome(
        len(broken), len(results), float(thresholds.get("partial_max_page_share", 0))
    )
    return outcome, {"pages": len(results), "broken": broken[:MAX_EXAMPLES]}


def narrow_screen(raw: QualityRaw, thresholds: Thresholds) -> Result:
    return _reflow(raw, thresholds, zoomed=False)


def zoomed_screen(raw: QualityRaw, thresholds: Thresholds) -> Result:
    return _reflow(raw, thresholds, zoomed=True)


def text_spacing(raw: QualityRaw, thresholds: Thresholds) -> Result:
    results = [(page.url, page.deep.spacing) for page in _deep(raw) if page.deep]
    measured = [(url, item) for url, item in results if item is not None]
    if not measured:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    clipped = [
        {"seite": url, "element": text} for url, item in measured for text in item.newly_clipped
    ]
    limit = int(thresholds.get("partial_max_elements", 0))
    if not clipped:
        outcome = CheckOutcome.PASSED
    elif len(clipped) <= limit:
        outcome = CheckOutcome.PARTIAL
    else:
        outcome = CheckOutcome.FAILED
    return outcome, {"pages": len(measured), "clipped": len(clipped), "examples": clipped[:5]}


def tap_targets(raw: QualityRaw, thresholds: Thresholds) -> Result:
    scans = [
        (page.url, scan) for page in raw.pages for scan in page.scans if scan.viewport == "mobil"
    ]
    if not scans:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    total = sum(scan.targets_total for _, scan in scans)
    small = sum(scan.small_count for _, scan in scans)
    if total == 0:
        return CheckOutcome.NOT_APPLICABLE, {"targets": 0}
    share = small / total
    if small == 0:
        outcome = CheckOutcome.PASSED
    elif share <= float(thresholds.get("partial_max_share", 0)):
        outcome = CheckOutcome.PARTIAL
    else:
        outcome = CheckOutcome.FAILED
    examples = [
        {"seite": url, "element": item.description, "breite": item.width, "hoehe": item.height}
        for url, scan in scans
        for item in scan.small_targets
    ]
    return outcome, {"targets": total, "too_small": small, "examples": examples[:MAX_EXAMPLES]}


def _daniel(answer: ManualAnswer | None, measured: dict[str, object]) -> Result:
    if answer is None:
        return CheckOutcome.NOT_MEASURABLE, {**measured, "reason": DANIEL_REASON}
    outcome = ANSWERS.get(answer.answer)
    note = {"daniel": answer.answer, "notiz": answer.note}
    if outcome is None:
        return CheckOutcome.NOT_MEASURABLE, {**measured, **note, "reason": NOT_CHECKABLE_REASON}
    return outcome, {**measured, **note}


def image_text_contrast(raw: QualityRaw, answer: ManualAnswer | None) -> Result:
    items = [
        (page.url, item) for page in _deep(raw) if page.deep for item in page.deep.image_contrast
    ]
    if not _deep(raw):
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    if not items:
        return CheckOutcome.NOT_APPLICABLE, {"texts": 0}
    failing = [
        {"seite": url, "text": item.text, "kontrast": item.ratio, "noetig": item.required}
        for url, item in items
        if item.certain and item.ratio is not None and item.ratio < item.required
    ]
    unsure = [{"seite": url, "text": item.text} for url, item in items if not item.certain]
    measured: dict[str, object] = {
        "texts": len(items),
        "failing": failing[:5],
        "unsure": unsure[:5],
    }
    if failing:
        return CheckOutcome.FAILED, measured
    if unsure:
        return _daniel(answer, measured)
    return CheckOutcome.PASSED, measured


def captions(raw: QualityRaw, answer: ManualAnswer | None) -> Result:
    if not _deep(raw):
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_DEEP_REASON}
    videos = [(page.url, video) for page in _deep(raw) if page.deep for video in page.deep.videos]
    if not videos:
        return CheckOutcome.NOT_APPLICABLE, {"videos": 0}
    missing = [
        {"seite": url, "video": video.source}
        for url, video in videos
        if video.kind == "eigenes" and video.captions is False
    ]
    embedded = [
        {"seite": url, "video": video.source}
        for url, video in videos
        if video.kind == "eingebettet"
    ]
    measured: dict[str, object] = {
        "videos": len(videos),
        "missing": missing[:5],
        "embedded": embedded[:5],
    }
    if missing:
        return CheckOutcome.FAILED, measured
    if embedded:
        return _daniel(answer, measured)
    return CheckOutcome.PASSED, measured


def judged(judgement: Judgement | None, answer: ManualAnswer | None) -> Result:
    if judgement is None:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_JUDGEMENT_REASON}
    measured: dict[str, object] = {
        "urteil": judgement.verdict,
        "begruendung": judgement.reason,
        "belege": [item.model_dump() for item in judgement.evidence[:MAX_EXAMPLES]],
    }
    if judgement.uncertain:
        return _daniel(answer, {**measured, "unsicher": True})
    return VERDICTS[judgement.verdict], measured


def manual(raw: QualityRaw, check_id: str, answer: ManualAnswer | None) -> Result:
    if check_id == "q21":
        forms = sum(len(page.deep.forms) for page in _deep(raw) if page.deep)
        if _deep(raw) and forms == 0:
            return CheckOutcome.NOT_APPLICABLE, {"forms": 0}
        return _daniel(answer, {"forms": forms})
    return _daniel(answer, {})


def legal_notice(raw: QualityRaw, thresholds: Thresholds) -> Result:
    if raw.legal_notice_url is None:
        return CheckOutcome.FAILED, {"found": False}
    return CheckOutcome.PASSED, {"found": True, "url": raw.legal_notice_url}


def _linked(raw: QualityRaw, target: str | None, thresholds: Thresholds, legal: bool) -> Result:
    if target is None:
        return CheckOutcome.FAILED, {"found": False}
    pages = [page for page in raw.pages if page.url.rstrip("/") != target.rstrip("/")]
    if not pages:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    missing = [
        page.url
        for page in pages
        if not (page.legal_notice_linked if legal else page.privacy_linked)
    ]
    outcome = share_outcome(
        len(missing), len(pages), float(thresholds.get("partial_max_page_share", 0))
    )
    if not legal and outcome is CheckOutcome.FAILED:
        outcome = CheckOutcome.PARTIAL
    return outcome, {
        "found": True,
        "url": target,
        "pages": len(pages),
        "without_link": missing[:10],
    }


def legal_notice_linked(raw: QualityRaw, thresholds: Thresholds) -> Result:
    return _linked(raw, raw.legal_notice_url, thresholds, legal=True)


def privacy(raw: QualityRaw, thresholds: Thresholds) -> Result:
    return _linked(raw, raw.privacy_url, thresholds, legal=False)


def cookies(raw: QualityRaw, thresholds: Thresholds) -> Result:
    if raw.cookies is None:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_COOKIES_REASON}
    unwanted = [
        cookie for cookie in raw.cookies.before_consent if cookie.tracker or cookie.third_party
    ]
    measured: dict[str, object] = {
        "cookies": len(raw.cookies.before_consent),
        "before_consent": [{"name": c.name, "domain": c.domain} for c in unwanted][:10],
        "banner": raw.cookies.banner_found,
        "rejected": raw.cookies.rejected,
    }
    return (CheckOutcome.FAILED if unwanted else CheckOutcome.PASSED), measured


def _start(raw: QualityRaw) -> PageQuality | None:
    return raw.page(raw.start_url) or (raw.pages[0] if raw.pages else None)


def _structures(page: PageQuality) -> list[tuple[str, Structure]]:
    return [(scan.viewport, scan.structure) for scan in page.scans if scan.structure]


def home_link(raw: QualityRaw, thresholds: Thresholds) -> Result:
    pages = [page for page in raw.pages if page.url != raw.start_url and _structures(page)]
    if not pages:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    missing = [
        page.url
        for page in pages
        if not any(structure.home_top_left for _, structure in _structures(page))
    ]
    outcome = share_outcome(
        len(missing), len(pages), float(thresholds.get("partial_max_page_share", 0))
    )
    return outcome, {"pages": len(pages), "without_link": missing[:10]}


def navigation(raw: QualityRaw, thresholds: Thresholds) -> Result:
    start = _start(raw)
    views = _structures(start) if start else []
    if not views:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    least = int(thresholds.get("min_top_links", 0))
    found = {
        viewport: structure.menu_button or structure.top_links >= least
        for viewport, structure in views
    }
    measured: dict[str, object] = {
        "ansichten": {
            viewport: {"links_oben": structure.top_links, "menueknopf": structure.menu_button}
            for viewport, structure in views
        },
        "ohne_menue": [viewport for viewport, ok in found.items() if not ok],
    }
    if all(found.values()):
        return CheckOutcome.PASSED, measured
    if any(found.values()):
        return CheckOutcome.PARTIAL, measured
    return CheckOutcome.FAILED, measured


def overlay(raw: QualityRaw, thresholds: Thresholds) -> Result:
    start = _start(raw)
    views = _structures(start) if start else []
    if not views:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    viewport, worst = max(views, key=lambda view: view[1].cover)
    measured: dict[str, object] = {
        "verdeckt": worst.cover,
        "ansicht": viewport,
        "element": worst.cover_what,
    }
    if worst.cover > float(thresholds.get("max_cover_share", 1)):
        return CheckOutcome.FAILED, measured
    return CheckOutcome.PASSED, measured


def autoplay(raw: QualityRaw, answer: ManualAnswer | None) -> Result:
    playing = [
        (page.url, video)
        for page in raw.pages
        for _, structure in _structures(page)[:1]
        for video in structure.autoplay
    ]
    if not playing:
        return CheckOutcome.NOT_APPLICABLE, {"videos": 0}
    videos = [
        {"seite": url, "quelle": video.source} for url, video in playing if not video.controls
    ]
    if not videos:
        return CheckOutcome.PASSED, {"ohne_steuerung": []}
    return _daniel(answer, {"ohne_steuerung": videos[:MAX_EXAMPLES]})


def secure(raw: QualityRaw, thresholds: Thresholds) -> Result:
    pages = [page for page in raw.pages if _structures(page)]
    if not pages:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    unsafe = [
        {"seite": page.url, "unsicher": structure.insecure[:3]}
        for page in pages
        for _, structure in _structures(page)[:1]
        if not structure.https or structure.insecure
    ]
    outcome = share_outcome(
        len(unsafe), len(pages), float(thresholds.get("partial_max_page_share", 0))
    )
    return outcome, {"pages": len(pages), "unsicher": unsafe[:10]}


def about(raw: QualityRaw, thresholds: Thresholds) -> Result:
    start = _start(raw)
    views = _structures(start) if start else []
    if not views:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    linked = any(structure.about_link for _, structure in views)
    return (CheckOutcome.PASSED if linked else CheckOutcome.FAILED), {"verlinkt": linked}


def current_laws(raw: QualityRaw, thresholds: Thresholds) -> Result:
    pages = [page for page in raw.pages if _structures(page)]
    if not pages:
        return CheckOutcome.NOT_MEASURABLE, {"reason": NO_PAGES_REASON}
    outdated = [
        {"seite": page.url, "fundstellen": structure.laws}
        for page in pages
        for _, structure in _structures(page)[:1]
        if structure.laws and not structure.current_law
    ]
    return (CheckOutcome.FAILED if outdated else CheckOutcome.PASSED), {
        "pages": len(pages),
        "veraltet": outdated[:10],
    }


MEASURES: dict[str, Measure] = {
    "q8": keyboard_reach,
    "q9": keyboard_trap,
    "q10": focus_visible,
    "q11": narrow_screen,
    "q12": zoomed_screen,
    "q13": text_spacing,
    "q14": tap_targets,
    "r1": legal_notice,
    "r2": legal_notice_linked,
    "r3": privacy,
    "r4": cookies,
    "r5": current_laws,
    "s1": home_link,
    "s2": navigation,
    "s3": overlay,
    "t1": secure,
    "t2": about,
}


def measure_check(
    check: CheckDefinition,
    raw: QualityRaw,
    claimed: set[str],
    judgements: Judgements | None,
    answers: dict[str, ManualAnswer],
) -> Result:
    answer = answers.get(check.id)
    if check.id in AXE_CHECKS:
        return axe_check(raw, check.thresholds, claimed)
    if check.id == "q15":
        return image_text_contrast(raw, answer)
    if check.id == "q16":
        return captions(raw, answer)
    if check.id == "s4":
        return autoplay(raw, answer)
    if check.measurement == CLAUDE:
        return judged(judgements.of(check.id) if judgements else None, answer)
    if check.measurement == DANIEL:
        return manual(raw, check.id, answer)
    return MEASURES[check.id](raw, check.thresholds)


def _weights(catalogue: Catalogue, counted: set[str]) -> dict[str, Decimal]:
    weights: dict[str, Decimal] = {}
    for area in catalogue.areas:
        members = [check for check in area.checks if check.id in counted]
        for check in members:
            weights[check.id] = (Decimal(area.weight) / len(members)).quantize(
                WEIGHT_PLACES, rounding=ROUND_HALF_UP
            )
    return weights


def _skipped() -> Result:
    return CheckOutcome.SKIPPED, {"reason": SKIPPED_REASON}


def evaluate_quality(
    audit_id: UUID,
    raw: QualityRaw,
    catalogue: Catalogue,
    judgements: Judgements | None,
    answers: dict[str, ManualAnswer],
    disabled: frozenset[str],
) -> list[CheckResult]:
    claimed = claimed_rules(catalogue)
    checks = [check for area in catalogue.areas for check in area.checks]
    weights = _weights(
        catalogue,
        {check.id for check in checks if check.id not in disabled and check.counts_in_score},
    )
    results: list[CheckResult] = []
    for check in checks:
        outcome, measured = (
            _skipped()
            if check.id in disabled
            else measure_check(check, raw, claimed, judgements, answers)
        )
        results.append(
            CheckResult(
                id=uuid5(audit_id, check.id),
                audit_id=audit_id,
                check_id=check.id,
                area=check.area,
                outcome=outcome,
                measured=measured,
                weight=weights.get(check.id, Decimal(0)),
                provider=check.provider,
            )
        )
    return results


def is_quick(catalogue: Catalogue, disabled: frozenset[str]) -> bool:
    slow = {check.id for area in catalogue.areas for check in area.checks if not check.quick_check}
    return bool(slow) and slow <= disabled
