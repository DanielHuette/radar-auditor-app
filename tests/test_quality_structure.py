from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from radarauditor.db.models import CheckOutcome, CheckResult
from radarauditor.quality import checks
from radarauditor.quality.models import (
    AutoplayVideo,
    ManualAnswer,
    PageQuality,
    QualityRaw,
    Structure,
    ViewportScan,
)
from radarauditor.quality.report import OUTCOME_NAMES, finding_text

START = "https://a.de/"
AUDIT_ID = UUID("00000000-0000-4000-8000-0000000000e2")


def _page(url: str, computer: Structure, mobile: Structure | None = None) -> PageQuality:
    return PageQuality(
        url=url,
        template="t",
        scans=[
            ViewportScan(viewport="computer", structure=computer),
            ViewportScan(viewport="mobil", structure=mobile or computer),
        ],
    )


def _raw(*pages: PageQuality) -> QualityRaw:
    return QualityRaw(
        start_url=START, measured_at=datetime.now(UTC), quick=False, pages=list(pages)
    )


def _text(check_id: str, outcome: CheckOutcome, measured: dict[str, object]) -> str:
    return finding_text(
        CheckResult(
            id=AUDIT_ID,
            audit_id=AUDIT_ID,
            check_id=check_id,
            area="a",
            outcome=outcome,
            measured=measured,
            weight=Decimal(0),
            provider="website",
        )
    )


def test_pages_without_any_structure_are_not_measurable() -> None:
    raw = _raw(PageQuality(url=START, template="t", scans=[ViewportScan(viewport="computer")]))
    for measure in (checks.navigation, checks.overlay, checks.secure, checks.about):
        assert measure(raw, {})[0] is CheckOutcome.NOT_MEASURABLE
    assert checks.home_link(raw, {})[0] is CheckOutcome.NOT_MEASURABLE
    assert checks.current_laws(raw, {})[0] is CheckOutcome.NOT_MEASURABLE


def test_home_link_ignores_the_start_page() -> None:
    raw = _raw(
        _page(START, Structure()), _page(f"{START}leistungen", Structure(home_top_left=True))
    )
    outcome, measured = checks.home_link(raw, {"partial_max_page_share": 0})
    assert outcome is CheckOutcome.PASSED
    assert measured["pages"] == 1


@pytest.mark.parametrize(
    ("missing", "expected"),
    [(0, CheckOutcome.PASSED), (1, CheckOutcome.PARTIAL), (2, CheckOutcome.FAILED)],
)
def test_home_link_counts_subpages_without_link(missing: int, expected: CheckOutcome) -> None:
    subpages = [
        _page(f"{START}{index}", Structure(home_top_left=index >= missing)) for index in range(4)
    ]
    outcome, measured = checks.home_link(
        _raw(_page(START, Structure()), *subpages), {"partial_max_page_share": 0.25}
    )
    assert outcome is expected
    assert measured["without_link"] == [f"{START}{index}" for index in range(missing)]


def test_home_link_counts_the_phone_view_too() -> None:
    page = _page(f"{START}x", Structure(), Structure(home_top_left=True))
    assert checks.home_link(_raw(page), {})[0] is CheckOutcome.PASSED


@pytest.mark.parametrize(
    ("links", "button", "expected"),
    [
        (2, False, CheckOutcome.PASSED),
        (1, True, CheckOutcome.PASSED),
        (1, False, CheckOutcome.FAILED),
    ],
)
def test_navigation_needs_enough_links_or_a_menu_button(
    links: int, button: bool, expected: CheckOutcome
) -> None:
    raw = _raw(_page(START, Structure(top_links=links, menu_button=button)))
    assert checks.navigation(raw, {"min_top_links": 2})[0] is expected


def test_navigation_missing_on_one_view_is_partial_and_named() -> None:
    raw = _raw(_page(START, Structure(top_links=5), Structure(top_links=1)))
    outcome, measured = checks.navigation(raw, {"min_top_links": 2})
    assert outcome is CheckOutcome.PARTIAL
    assert measured["ohne_menue"] == ["mobil"]
    assert _text("s2", outcome, measured) == "Oben ist kein Menü zu sehen: am Handy."


def test_navigation_uses_the_start_page_not_the_first_page() -> None:
    raw = _raw(_page(f"{START}x", Structure()), _page(START, Structure(menu_button=True)))
    assert checks.navigation(raw, {"min_top_links": 2})[0] is CheckOutcome.PASSED


@pytest.mark.parametrize(
    ("cover", "expected"), [(0.5, CheckOutcome.PASSED), (0.501, CheckOutcome.FAILED)]
)
def test_overlay_fails_only_above_the_share(cover: float, expected: CheckOutcome) -> None:
    raw = _raw(_page(START, Structure(), Structure(cover=cover, cover_what="div Angebot")))
    outcome, measured = checks.overlay(raw, {"max_cover_share": 0.5})
    assert outcome is expected
    assert measured["ansicht"] == "mobil"


def test_overlay_finding_names_share_view_and_element() -> None:
    measured = {"verdeckt": 0.8, "ansicht": "mobil", "element": "div Angebot"}
    assert _text("s3", CheckOutcome.FAILED, measured) == (
        "Beim Öffnen verdeckt ein Fenster 80 Prozent des Bildschirms am Handy: div Angebot."
    )


def test_autoplay_without_videos_is_not_applicable() -> None:
    assert checks.autoplay(_raw(_page(START, Structure())), None)[0] is (
        CheckOutcome.NOT_APPLICABLE
    )


def test_autoplay_with_controls_passes() -> None:
    video = AutoplayVideo(source="a.mp4", muted=True, controls=True)
    raw = _raw(_page(START, Structure(autoplay=[video])))
    assert checks.autoplay(raw, None)[0] is CheckOutcome.PASSED


def test_autoplay_without_controls_waits_for_daniel_then_takes_his_answer() -> None:
    video = AutoplayVideo(source="a.mp4", muted=True, controls=False)
    raw = _raw(_page(START, Structure(autoplay=[video])))
    outcome, measured = checks.autoplay(raw, None)
    assert outcome is CheckOutcome.NOT_MEASURABLE
    assert measured["reason"] == checks.DANIEL_REASON
    assert measured["ohne_steuerung"] == [{"seite": START, "quelle": "a.mp4"}]
    answered = checks.autoplay(raw, ManualAnswer(check_id="s4", answer="ja"))
    assert answered[0] is CheckOutcome.PASSED


@pytest.mark.parametrize(
    ("structure", "expected"),
    [
        (Structure(https=True), CheckOutcome.PASSED),
        (Structure(https=False), CheckOutcome.FAILED),
        (Structure(https=True, insecure=["http://a.de/bild.jpg"]), CheckOutcome.FAILED),
    ],
)
def test_secure_needs_encryption_without_insecure_loads(
    structure: Structure, expected: CheckOutcome
) -> None:
    assert checks.secure(_raw(_page(START, structure)), {})[0] is expected


def test_secure_tolerates_a_small_share_of_pages() -> None:
    pages = [_page(f"{START}{index}", Structure(https=index > 0)) for index in range(5)]
    outcome, measured = checks.secure(_raw(*pages), {"partial_max_page_share": 0.2})
    assert outcome is CheckOutcome.PARTIAL
    assert measured["unsicher"] == [{"seite": f"{START}0", "unsicher": []}]


@pytest.mark.parametrize(
    ("linked", "expected"), [(True, CheckOutcome.PASSED), (False, CheckOutcome.FAILED)]
)
def test_about_needs_a_link_from_the_start_page(linked: bool, expected: CheckOutcome) -> None:
    raw = _raw(_page(START, Structure(about_link=linked)))
    assert checks.about(raw, {})[0] is expected


@pytest.mark.parametrize(
    ("laws", "current", "expected"),
    [
        ([], False, CheckOutcome.PASSED),
        (["§ 5 TMG"], False, CheckOutcome.FAILED),
        (["TTDSG"], True, CheckOutcome.PASSED),
    ],
)
def test_current_laws_flags_only_old_names_without_new_ones(
    laws: list[str], current: bool, expected: CheckOutcome
) -> None:
    raw = _raw(_page(START, Structure(laws=laws, current_law=current)))
    assert checks.current_laws(raw, {})[0] is expected


def test_current_laws_finding_names_the_old_reference() -> None:
    raw = _raw(_page(f"{START}impressum", Structure(laws=["§ 5 TMG", "TTDSG"])))
    outcome, measured = checks.current_laws(raw, {})
    assert _text("r5", outcome, measured) == (f"Nennt noch § 5 TMG, TTDSG auf {START}impressum.")


def test_every_new_check_has_its_own_finding_text() -> None:
    for check_id in ("r5", "s1", "s2", "s3", "s4", "t1", "t2"):
        passed = _text(check_id, CheckOutcome.PASSED, {"pages": 3})
        assert passed != OUTCOME_NAMES[CheckOutcome.PASSED]
