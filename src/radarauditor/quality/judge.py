import json
import logging
import shutil
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from radarauditor.config import Settings
from radarauditor.errors import AnalysisUnavailableError, ClaudeCodeError
from radarauditor.jobs.claude_code import failure_reason, run_claude_code
from radarauditor.quality.models import Judgements, PageQuality, QualityRaw

logger = logging.getLogger(__name__)

WORK_DIR = "qualitaet"
TASK_FILE = "aufgabe.json"
OUTPUT_FILE = "urteile.json"
PROMPT_TEMPLATE = "/qualitaet-auswerten {folder}"
JUDGED_CHECKS = frozenset({"q17", "q18", "q19", "q20", "s5", "t3"})
INVALID_REASON = "Claude hat ungültige Qualitäts-Urteile geschrieben"

Download = Callable[[str], bytes]
Runner = Callable[[Path, Settings], None]


def write_judgements(folder: Path, settings: Settings) -> None:
    run_claude_code(folder, settings, prompt_template=PROMPT_TEMPLATE, output_files=(OUTPUT_FILE,))


def _copy(download: Download, remote: str, folder: Path, name: str) -> str:
    (folder / name).write_bytes(download(remote))
    return name


def _page_entry(
    number: int, page: PageQuality, folder: Path, download: Download
) -> dict[str, object]:
    deep = page.deep
    if deep is None:
        return {}
    screenshots = {
        viewport: _copy(download, remote, folder, f"seite-{number:02d}-{viewport}.jpg")
        for viewport, remote in deep.screenshots.items()
    }
    images = [
        {
            "datei": _copy(download, image.file, folder, f"seite-{number:02d}-bild-{index}.jpg"),
            "bildtext": image.alt,
        }
        for index, image in enumerate(deep.images)
    ]
    walk = deep.walk
    return {
        "nummer": number,
        "adresse": page.url,
        "titel": page.title,
        "bildschirmfotos": screenshots,
        "bilder": images,
        "links": [{"text": link.text, "ziel": link.target} for link in deep.links],
        "tastaturweg": [
            {"schritt": step, "element": stop.description, "x": stop.x, "y": stop.y}
            for step, stop in enumerate(walk.stops if walk else [], start=1)
        ],
        "formulare": [form.model_dump() for form in deep.forms],
        "text": deep.text,
    }


def materialise(folder: Path, raw: QualityRaw, download: Download) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    pages = [
        entry
        for number, page in enumerate(raw.deep_pages(), start=1)
        if (entry := _page_entry(number, page, folder, download))
    ]
    task = {"startseite": raw.start_url, "seiten": pages}
    (folder / TASK_FILE).write_text(
        json.dumps(task, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def read_judgements(folder: Path) -> Judgements:
    try:
        judgements = Judgements.model_validate_json(
            (folder / OUTPUT_FILE).read_text(encoding="utf-8")
        )
    except (OSError, ValidationError) as error:
        raise AnalysisUnavailableError(INVALID_REASON) from error
    unknown = {item.check_id for item in judgements.judgements} - JUDGED_CHECKS
    if unknown:
        raise AnalysisUnavailableError(f"{INVALID_REASON}: unbekannte Prüfungen {sorted(unknown)}")
    return judgements


def judge(
    folder: Path,
    raw: QualityRaw,
    download: Download,
    settings: Settings,
    runner: Runner = write_judgements,
) -> Judgements:
    try:
        materialise(folder, raw, download)
        try:
            runner(folder, settings)
        except ClaudeCodeError as error:
            logger.warning("Claude Code gave no quality judgements for %s: %s", folder.name, error)
            raise AnalysisUnavailableError(failure_reason(error.failure)) from error
        return read_judgements(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
