import io

import pytest
from PIL import Image, ImageDraw

from radarauditor.quality import contrast

RULES = contrast.ContrastRules(
    normal_ratio=4.5, large_ratio=3.0, large_px=24, large_bold_px=18.66, min_background_share=0.2
)
WHITE = (255, 255, 255)


def _picture(background: tuple[int, int, int], text_share: float) -> bytes:
    image = Image.new("RGB", (100, 20), background)
    ImageDraw.Draw(image).rectangle((0, 0, int(100 * text_share) - 1, 19), fill=WHITE)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_reads_rgb_and_rgba() -> None:
    assert contrast.parse_rgb("rgb(255, 0, 10)") == (255, 0, 10)
    assert contrast.parse_rgb("rgba(1, 2, 3, 0.5)") == (1, 2, 3)
    assert contrast.parse_rgb("transparent") is None


def test_black_on_white_is_twenty_one_to_one() -> None:
    assert contrast.ratio((0, 0, 0), WHITE) == pytest.approx(21.0)


@pytest.mark.parametrize(
    ("size", "weight", "expected"),
    [(24, 400, 3.0), (23.9, 400, 4.5), (18.66, 700, 3.0), (18.66, 600, 4.5), (18.6, 700, 4.5)],
)
def test_large_text_needs_less_contrast(size: float, weight: int, expected: float) -> None:
    assert contrast.required_ratio(size, weight, RULES) == expected


def test_white_text_on_light_photo_fails_for_sure() -> None:
    measured = contrast.measure(_picture((235, 235, 235), 0.2), WHITE, 16, 400, RULES)
    assert measured.ratio is not None and measured.ratio < measured.required
    assert measured.certain


def test_white_text_on_dark_photo_passes() -> None:
    measured = contrast.measure(_picture((20, 20, 20), 0.2), WHITE, 16, 400, RULES)
    assert measured.ratio is not None and measured.ratio > measured.required
    assert measured.certain


def test_too_little_background_is_uncertain() -> None:
    measured = contrast.measure(_picture((20, 20, 20), 0.9), WHITE, 16, 400, RULES)
    assert measured.ratio is None
    assert not measured.certain


def test_ratio_close_to_the_limit_is_uncertain() -> None:
    grey = (118, 118, 118)
    measured = contrast.measure(_picture(grey, 0.2), WHITE, 16, 400, RULES)
    assert measured.ratio == pytest.approx(4.54, abs=0.05)
    assert not measured.certain
