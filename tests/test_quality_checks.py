from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest

from radarauditor.db.models import CheckOutcome
from radarauditor.quality import checks
from radarauditor.quality.catalog import load_quality_catalogue
from radarauditor.quality.models import (
    AxeNode,
    AxeRule,
    CookieCheck,
    CookieSeen,
    DeepScan,
    FocusStop,
    Form,
    FormField,
    ImageContrast,
    Judgement,
    Judgements,
    KeyboardWalk,
    ManualAnswer,
    PageQuality,
    QualityRaw,
    Reflow,
    SmallTarget,
    Spacing,
    Video,
    ViewportScan,
)
from radarauditor.scoring.evaluator import total_score_or_none

CATALOGUE = load_quality_catalogue(Path("config/qualitaetskatalog.yaml"))
AUDIT_ID = UUID("00000000-0000-4000-8000-0000000000e1")
SHARE = {"partial_max_page_share": 0.2}


def _rule(rule: str, tags: tuple[str, ...] = ("wcag2aa",)) -> AxeRule:
    return AxeRule(
        rule=rule,
        tags=list(tags),
        help="Hilfe",
        count=2,
        nodes=[AxeNode(target="p", html="<p>", summary="zu blass")],
    )


def _page(url: str, *rules: AxeRule, deep: DeepScan | None = None, **values: object) -> PageQuality:
    scans = [
        ViewportScan(viewport="computer", violations=list(rules)),
        ViewportScan(viewport="mobil"),
    ]
    return PageQuality(url=url, template="t", scans=scans, deep=deep, **values)


def _raw(*pages: PageQuality, **values: object) -> QualityRaw:
    return QualityRaw.model_validate(
        {
            "start_url": "https://a.de/",
            "measured_at": datetime.now(UTC),
            "quick": False,
            "pages": list(pages),
            **values,
        }
    )


def _walk(*stops: FocusStop, unreached: int = 0, trapped: str | None = None) -> DeepScan:
    return DeepScan(
        walk=KeyboardWalk(
            steps=len(stops),
            stops=list(stops),
            unreached=[f"div {index}" for index in range(unreached)],
            trapped_at=trapped,
            complete=trapped is None,
        )
    )


def _stop(visible: bool | None) -> FocusStop:
    return FocusStop(description="a", x=0, y=0, width=10, height=10, visible_change=visible)


@pytest.mark.parametrize(("affected", "expected"), [(0, "passed"), (2, "partial"), (3, "failed")])
def test_axe_checks_rate_the_share_of_affected_pages(affected: int, expected: str) -> None:
    pages = [
        _page(f"https://a.de/{index}", *([_rule("color-contrast")] if index < affected else []))
        for index in range(10)
    ]
    outcome, measured = checks.axe_check(_raw(*pages), {"rules": "color-contrast", **SHARE}, set())
    assert outcome.value == expected
    assert measured["affected_pages"] == affected


def test_rest_rules_skip_claimed_and_best_practice_rules() -> None:
    raw = _raw(_page("https://a.de/", _rule("color-contrast"), _rule("region", ("best-practice",))))
    outcome, _ = checks.axe_check(raw, {"rules": "rest", **SHARE}, {"color-contrast"})
    assert outcome is CheckOutcome.PASSED
    raw = _raw(_page("https://a.de/", _rule("aria-roles", ("wcag2a",))))
    outcome, measured = checks.axe_check(raw, {"rules": "rest", **SHARE}, {"color-contrast"})
    assert outcome is CheckOutcome.FAILED
    assert measured["rules"] == {"aria-roles": 2}


def test_claimed_rules_come_from_the_catalogue() -> None:
    claimed = checks.claimed_rules(CATALOGUE)
    assert {"color-contrast", "image-alt", "target-size", "heading-order"} <= claimed
    assert "rest" not in claimed


@pytest.mark.parametrize(("unreached", "expected"), [(0, "passed"), (2, "partial"), (3, "failed")])
def test_keyboard_reach_allows_two_unreached_elements_for_partial(
    unreached: int, expected: str
) -> None:
    raw = _raw(_page("https://a.de/", deep=_walk(_stop(True), unreached=unreached)))
    outcome, _ = checks.keyboard_reach(raw, {"partial_max_elements": 2})
    assert outcome.value == expected


def test_keyboard_checks_need_a_deep_page() -> None:
    raw = _raw(_page("https://a.de/"))
    assert checks.keyboard_reach(raw, {})[0] is CheckOutcome.NOT_MEASURABLE
    assert checks.keyboard_trap(raw, {})[0] is CheckOutcome.NOT_MEASURABLE


def test_a_trap_fails() -> None:
    raw = _raw(_page("https://a.de/", deep=_walk(_stop(True), trapped="iframe Karte")))
    outcome, measured = checks.keyboard_trap(raw, {})
    assert outcome is CheckOutcome.FAILED
    assert measured["traps"] == [{"seite": "https://a.de/", "element": "iframe Karte"}]


@pytest.mark.parametrize(("hidden", "expected"), [(1, "passed"), (5, "partial"), (6, "failed")])
def test_focus_marker_share(hidden: int, expected: str) -> None:
    stops = [_stop(index >= hidden) for index in range(20)] + [_stop(None)]
    raw = _raw(_page("https://a.de/", deep=_walk(*stops)))
    outcome, measured = checks.focus_visible(
        raw, {"passed_max_share": 0.05, "partial_max_share": 0.25}
    )
    assert outcome.value == expected
    assert measured["stops"] == 20


def test_reflow_counts_overflow_and_offenders() -> None:
    narrow_ok = DeepScan(narrow=Reflow(width=320, overflow_px=1))
    narrow_bad = DeepScan(narrow=Reflow(width=320, overflow_px=0, offenders=["div breit"]))
    raw = _raw(_page("https://a.de/", deep=narrow_ok), _page("https://a.de/b", deep=narrow_bad))
    outcome, measured = checks.narrow_screen(
        raw, {"tolerance_px": 1, "partial_max_page_share": 0.2}
    )
    assert outcome is CheckOutcome.FAILED
    assert measured["pages"] == 2


def test_zoomed_view_also_fails_on_clipped_text() -> None:
    raw = _raw(
        _page(
            "https://a.de/",
            deep=DeepScan(zoomed=Reflow(width=683, overflow_px=0, clipped=["p Preis"])),
        )
    )
    assert (
        checks.zoomed_screen(raw, {"tolerance_px": 1, "partial_max_page_share": 0.2})[0]
        is CheckOutcome.FAILED
    )
    raw = _raw(
        _page(
            "https://a.de/",
            deep=DeepScan(narrow=Reflow(width=320, overflow_px=0, clipped=["p Preis"])),
        )
    )
    assert (
        checks.narrow_screen(raw, {"tolerance_px": 1, "partial_max_page_share": 0.2})[0]
        is CheckOutcome.PASSED
    )


@pytest.mark.parametrize(("clipped", "expected"), [(0, "passed"), (3, "partial"), (4, "failed")])
def test_text_spacing(clipped: int, expected: str) -> None:
    deep = DeepScan(spacing=Spacing(clipped_before=0, newly_clipped=["p"] * clipped))
    outcome, _ = checks.text_spacing(
        _raw(_page("https://a.de/", deep=deep)), {"partial_max_elements": 3}
    )
    assert outcome.value == expected


@pytest.mark.parametrize(("small", "expected"), [(0, "passed"), (2, "partial"), (3, "failed")])
def test_tap_targets_on_the_phone(small: int, expected: str) -> None:
    page = PageQuality(
        url="https://a.de/",
        template="t",
        scans=[
            ViewportScan(
                viewport="mobil",
                targets_total=20,
                small_count=small,
                small_targets=[SmallTarget(description="a", width=10, height=10)] * small,
            )
        ],
    )
    outcome, _ = checks.tap_targets(_raw(page), {"partial_max_share": 0.1})
    assert outcome.value == expected


def test_image_contrast_failures_unsure_cases_and_answers() -> None:
    failing = ImageContrast(description="h2", text="Titel", ratio=1.2, required=4.5, certain=True)
    unsure = ImageContrast(description="h2", text="Titel", ratio=None, required=4.5, certain=False)
    assert (
        checks.image_text_contrast(
            _raw(_page("https://a.de/", deep=DeepScan(image_contrast=[failing, unsure]))), None
        )[0]
        is CheckOutcome.FAILED
    )
    raw = _raw(_page("https://a.de/", deep=DeepScan(image_contrast=[unsure])))
    outcome, measured = checks.image_text_contrast(raw, None)
    assert (outcome, measured["reason"]) == (CheckOutcome.NOT_MEASURABLE, checks.DANIEL_REASON)
    answer = ManualAnswer(check_id="q15", answer="ja", note="gut lesbar")
    assert checks.image_text_contrast(raw, answer)[0] is CheckOutcome.PASSED
    assert (
        checks.image_text_contrast(_raw(_page("https://a.de/", deep=DeepScan())), None)[0]
        is CheckOutcome.NOT_APPLICABLE
    )


def test_captions() -> None:
    own = Video(kind="eigenes", source="film.mp4", captions=False)
    embedded = Video(kind="eingebettet", source="https://youtube.com/x", captions=None)
    assert (
        checks.captions(_raw(_page("https://a.de/", deep=DeepScan(videos=[own, embedded]))), None)[
            0
        ]
        is CheckOutcome.FAILED
    )
    outcome, measured = checks.captions(
        _raw(_page("https://a.de/", deep=DeepScan(videos=[embedded]))), None
    )
    assert measured["reason"] == checks.DANIEL_REASON
    not_checkable = ManualAnswer(check_id="q16", answer="nicht_pruefbar")
    outcome, measured = checks.captions(
        _raw(_page("https://a.de/", deep=DeepScan(videos=[embedded]))), not_checkable
    )
    assert (outcome, measured["reason"]) == (
        CheckOutcome.NOT_MEASURABLE,
        checks.NOT_CHECKABLE_REASON,
    )


def test_judgements_map_verdicts_and_send_uncertain_ones_to_daniel() -> None:
    sure = Judgement(check_id="q18", verdict="teilweise", uncertain=False, reason="Zweimal „hier“.")
    unsure = Judgement(check_id="q18", verdict="bestanden", uncertain=True, reason="Bild unklar.")
    assert checks.judged(sure, None) == (
        CheckOutcome.PARTIAL,
        {"urteil": "teilweise", "begruendung": "Zweimal „hier“.", "belege": []},
    )
    outcome, measured = checks.judged(unsure, None)
    assert (outcome, measured["reason"], measured["unsicher"]) == (
        CheckOutcome.NOT_MEASURABLE,
        checks.DANIEL_REASON,
        True,
    )
    assert (
        checks.judged(unsure, ManualAnswer(check_id="q18", answer="nein"))[0] is CheckOutcome.FAILED
    )
    assert checks.judged(None, None)[1] == {"reason": checks.NO_JUDGEMENT_REASON}


def test_form_check_needs_forms() -> None:
    without = _raw(_page("https://a.de/", deep=DeepScan()))
    assert checks.manual(without, "q21", None)[0] is CheckOutcome.NOT_APPLICABLE
    form = Form(fields=[FormField(kind="text", label="Name")])
    with_form = _raw(_page("https://a.de/", deep=DeepScan(forms=[form])))
    assert checks.manual(with_form, "q21", None)[1] == {"forms": 1, "reason": checks.DANIEL_REASON}
    assert (
        checks.manual(with_form, "q22", ManualAnswer(check_id="q22", answer="ja"))[0]
        is CheckOutcome.PASSED
    )


def test_legal_notice_and_its_links() -> None:
    raw = _raw(
        _page("https://a.de/", legal_notice_linked=True, privacy_linked=True),
        _page("https://a.de/kontakt", legal_notice_linked=False, privacy_linked=False),
        _page("https://a.de/impressum", legal_notice_linked=False, privacy_linked=True),
        legal_notice_url="https://a.de/impressum",
        privacy_url="https://a.de/datenschutz",
    )
    assert checks.legal_notice(raw, {})[0] is CheckOutcome.PASSED
    outcome, measured = checks.legal_notice_linked(raw, {"partial_max_page_share": 0.1})
    assert (outcome, measured["pages"], measured["without_link"]) == (
        CheckOutcome.FAILED,
        2,
        ["https://a.de/kontakt"],
    )
    assert checks.privacy(raw, {"partial_max_page_share": 0.1})[0] is CheckOutcome.PARTIAL
    missing = _raw(_page("https://a.de/"))
    assert checks.legal_notice(missing, {})[0] is CheckOutcome.FAILED
    assert checks.privacy(missing, {})[0] is CheckOutcome.FAILED


def test_cookies_before_consent() -> None:
    session = CookieSeen(name="PHPSESSID", domain="a.de", third_party=False, tracker=False)
    tracker = CookieSeen(name="_ga", domain=".a.de", third_party=False, tracker=True)
    foreign = CookieSeen(name="x", domain=".ads.example", third_party=True, tracker=False)
    assert (
        checks.cookies(_raw(cookies=CookieCheck(before_consent=[session])), {})[0]
        is CheckOutcome.PASSED
    )
    outcome, measured = checks.cookies(
        _raw(cookies=CookieCheck(before_consent=[session, tracker, foreign])), {}
    )
    assert outcome is CheckOutcome.FAILED
    assert measured["before_consent"] == [
        {"name": "_ga", "domain": ".a.de"},
        {"name": "x", "domain": ".ads.example"},
    ]
    assert checks.cookies(_raw(), {})[0] is CheckOutcome.NOT_MEASURABLE


def test_evaluation_weights_only_counted_checks_and_skips_disabled_ones() -> None:
    raw = _raw(
        _page("https://a.de/", legal_notice_linked=True, privacy_linked=True),
        legal_notice_url="https://a.de/i",
    )
    disabled = frozenset({"q17", "q18", "q19", "q20", "q21", "q22", "s1", "s5", "t3"})
    results = checks.evaluate_quality(AUDIT_ID, raw, CATALOGUE, Judgements(), {}, disabled)
    by_id = {result.check_id: result for result in results}
    assert by_id["q17"].outcome is CheckOutcome.SKIPPED
    assert by_id["q17"].weight == Decimal(0)
    assert by_id["q1"].weight == Decimal("2.500")
    assert by_id["r1"].weight == Decimal("3.000")
    assert total_score_or_none(results, CATALOGUE) is not None


def test_quick_check_means_every_claude_and_daniel_check_is_off() -> None:
    slow = frozenset({"q17", "q18", "q19", "q20", "q21", "q22", "s1", "s5", "t3"})
    assert checks.is_quick(CATALOGUE, slow)
    assert not checks.is_quick(CATALOGUE, slow - {"q22"})
