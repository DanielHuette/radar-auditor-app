from pathlib import Path

import pytest
import yaml

from radarauditor.errors import ScoringError
from radarauditor.quality.catalog import load_quality_catalogue, quick_disabled

CATALOGUE_FILE = Path("config/qualitaetskatalog.yaml")


def _write(tmp_path: Path, change: dict[str, object], check: int = 0, area: int = 0) -> Path:
    document = yaml.safe_load(CATALOGUE_FILE.read_text(encoding="utf-8"))
    document["areas"][area]["checks"][check].update(change)
    target = tmp_path / "katalog.yaml"
    target.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
    return target


def test_the_catalogue_loads_all_quality_areas() -> None:
    catalogue = load_quality_catalogue(CATALOGUE_FILE)
    assert [area.id for area in catalogue.areas] == [
        "barrierefreiheit",
        "pflichtangaben",
        "aufbau",
        "vertrauen",
    ]
    assert quick_disabled(catalogue) == [
        "q17",
        "q18",
        "q19",
        "q20",
        "q21",
        "q22",
        "s1",
        "s5",
        "t3",
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"id": "r9"}, "does not belong"),
        ({"measurement": "crawler"}, "unknown measurement"),
        ({"source": "http://example.org"}, "https address"),
        ({"id": "q2"}, "defined twice"),
    ],
)
def test_invalid_checks_are_refused(
    tmp_path: Path, change: dict[str, object], message: str
) -> None:
    with pytest.raises(ScoringError, match=message):
        load_quality_catalogue(_write(tmp_path, change))


def test_a_claude_check_cannot_be_part_of_the_quick_check(tmp_path: Path) -> None:
    with pytest.raises(ScoringError, match="cannot be quick"):
        load_quality_catalogue(_write(tmp_path, {"quick_check": True}, check=16))


def test_area_weights_may_not_exceed_one_hundred(tmp_path: Path) -> None:
    document = yaml.safe_load(CATALOGUE_FILE.read_text(encoding="utf-8"))
    document["areas"][0]["weight"] = "90"
    target = tmp_path / "katalog.yaml"
    target.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ScoringError, match="more than 100"):
        load_quality_catalogue(target)


def test_a_check_without_action_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ScoringError, match="needs an action"):
        load_quality_catalogue(_write(tmp_path, {"action": " "}))
