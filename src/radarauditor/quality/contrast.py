import io
import math
import re
from dataclasses import dataclass

from PIL import Image

RGB_PATTERN = re.compile(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)")
TEXT_DISTANCE = 25.0
WORST_SHARE = 0.2
BORDERLINE = 0.5
LINEAR_THRESHOLD = 0.04045
BOLD_WEIGHT = 700


@dataclass(frozen=True)
class ContrastRules:
    normal_ratio: float
    large_ratio: float
    large_px: float
    large_bold_px: float
    min_background_share: float


@dataclass(frozen=True)
class Measured:
    ratio: float | None
    required: float
    certain: bool


def parse_rgb(value: str) -> tuple[int, int, int] | None:
    match = RGB_PATTERN.match(value.strip())
    if match is None:
        return None
    red, green, blue = (round(float(part)) for part in match.groups())
    return red, green, blue


def _channel(value: int) -> float:
    scaled = value / 255
    if scaled <= LINEAR_THRESHOLD:
        return scaled / 12.92
    return float(((scaled + 0.055) / 1.055) ** 2.4)


def luminance(colour: tuple[int, int, int]) -> float:
    red, green, blue = colour
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def ratio(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def required_ratio(size_px: float, weight: int, rules: ContrastRules) -> float:
    large = size_px >= rules.large_px or (weight >= BOLD_WEIGHT and size_px >= rules.large_bold_px)
    return rules.large_ratio if large else rules.normal_ratio


def _distance(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    return math.dist(first, second)


def measure(
    picture: bytes,
    text_colour: tuple[int, int, int],
    size_px: float,
    weight: int,
    rules: ContrastRules,
) -> Measured:
    needed = required_ratio(size_px, weight, rules)
    with Image.open(io.BytesIO(picture)) as image:
        data = image.convert("RGB").tobytes()
    pixels = list(zip(data[0::3], data[1::3], data[2::3], strict=True))
    if not pixels:
        return Measured(None, needed, False)
    background = [pixel for pixel in pixels if _distance(pixel, text_colour) > TEXT_DISTANCE]
    if len(background) < rules.min_background_share * len(pixels):
        return Measured(None, needed, False)
    ratios = sorted(ratio(pixel, text_colour) for pixel in background)
    worst = ratios[int(len(ratios) * WORST_SHARE)]
    return Measured(round(worst, 2), needed, abs(worst - needed) > BORDERLINE)
