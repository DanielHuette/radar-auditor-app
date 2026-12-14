from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import ValidationError

from radarauditor.errors import ScoringError
from radarauditor.scoring.catalog import CHECK_ID_PATTERN, Catalogue, _with_area_ids

MAX_TOTAL_WEIGHT = Decimal(100)
MEASUREMENTS = frozenset({"browser", "claude", "daniel"})
AREA_LETTERS = {"barrierefreiheit": "q", "pflichtangaben": "r", "aufbau": "s", "vertrauen": "t"}
CLAUDE = "claude"
DANIEL = "daniel"


def load_quality_catalogue(path: Path) -> Catalogue:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ScoringError(f"Cannot read quality catalogue {path}: {error}") from error
    except yaml.YAMLError as error:
        raise ScoringError(f"Quality catalogue {path} is not valid YAML: {error}") from error
    if not isinstance(document, dict) or not isinstance(document.get("areas"), list):
        raise ScoringError(f"Quality catalogue {path} has no list of areas")
    try:
        catalogue = Catalogue.model_validate({"areas": _with_area_ids(document["areas"])})
    except ValidationError as error:
        raise ScoringError(f"Quality catalogue {path} is malformed: {error}") from error
    validate_quality_catalogue(catalogue)
    return catalogue


def validate_quality_catalogue(catalogue: Catalogue) -> None:
    total = sum((area.weight for area in catalogue.areas), Decimal(0))
    if total > MAX_TOTAL_WEIGHT:
        raise ScoringError(f"Quality area weights sum to {total}, more than {MAX_TOTAL_WEIGHT}")
    seen: set[str] = set()
    for area in catalogue.areas:
        letter = AREA_LETTERS.get(area.id)
        if letter is None:
            raise ScoringError(f"Quality area {area.id} is unknown")
        for check in area.checks:
            if not CHECK_ID_PATTERN.fullmatch(check.id) or not check.id.startswith(letter):
                raise ScoringError(f"Check id {check.id!r} does not belong to area {area.id}")
            if check.id in seen:
                raise ScoringError(f"Check id {check.id} is defined twice")
            if check.measurement not in MEASUREMENTS:
                raise ScoringError(
                    f"Check {check.id} has unknown measurement {check.measurement!r}"
                )
            if check.quick_check and check.measurement != "browser":
                raise ScoringError(f"Check {check.id} needs Claude or Daniel and cannot be quick")
            if not check.action.strip():
                raise ScoringError(f"Check {check.id} needs an action for the customer")
            if not check.source.startswith("https://"):
                raise ScoringError(f"Check {check.id} needs an https address as source")
            seen.add(check.id)


def quick_disabled(catalogue: Catalogue) -> list[str]:
    return [check.id for area in catalogue.areas for check in area.checks if not check.quick_check]
