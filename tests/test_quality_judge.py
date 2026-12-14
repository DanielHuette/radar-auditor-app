import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from radarauditor.config import Settings
from radarauditor.errors import AnalysisUnavailableError, ClaudeCodeError, ClaudeCodeFailure
from radarauditor.quality import judge
from radarauditor.quality.models import (
    DeepScan,
    FocusStop,
    ImageSample,
    KeyboardWalk,
    LinkSample,
    PageQuality,
    QualityRaw,
)

ANSWER = {
    "judgements": [
        {"check_id": "q17", "verdict": "bestanden", "uncertain": False, "reason": "Passt."},
        {
            "check_id": "q18",
            "verdict": "teilweise",
            "uncertain": False,
            "reason": "„hier“",
            "evidence": [{"page": "https://a.de/", "spot": "hier"}],
        },
    ]
}


def _raw() -> QualityRaw:
    deep = DeepScan(
        walk=KeyboardWalk(
            steps=2,
            stops=[FocusStop(description="a „Start“", x=1, y=2, width=3, height=4)],
            complete=True,
        ),
        images=[ImageSample(file="raw/01-bild-0.jpg", alt="Team")],
        links=[LinkSample(text="hier", target="https://a.de/kontakt")],
        screenshots={"computer": "raw/01-computer.jpg"},
    )
    return QualityRaw(
        start_url="https://a.de/",
        measured_at=datetime(2026, 11, 26, tzinfo=UTC),
        quick=False,
        pages=[
            PageQuality(url="https://a.de/", template="t", deep=deep),
            PageQuality(url="https://a.de/b", template="u"),
        ],
    )


def _download(remote: str) -> bytes:
    return remote.encode("utf-8")


def test_materialise_writes_the_task_and_copies_pictures(tmp_path: Path) -> None:
    folder = tmp_path / "auftrag"
    judge.materialise(folder, _raw(), _download)
    task = json.loads((folder / judge.TASK_FILE).read_text(encoding="utf-8"))
    page = task["seiten"][0]
    assert len(task["seiten"]) == 1
    assert page["bildschirmfotos"] == {"computer": "seite-01-computer.jpg"}
    assert page["bilder"] == [{"datei": "seite-01-bild-0.jpg", "bildtext": "Team"}]
    assert page["tastaturweg"] == [{"schritt": 1, "element": "a „Start“", "x": 1, "y": 2}]
    assert (folder / "seite-01-bild-0.jpg").read_bytes() == b"raw/01-bild-0.jpg"


def test_judge_reads_the_answer_and_removes_the_folder(tmp_path: Path, settings: Settings) -> None:
    folder = tmp_path / "auftrag"

    def runner(target: Path, _: Settings) -> None:
        (target / judge.OUTPUT_FILE).write_text(json.dumps(ANSWER), encoding="utf-8")

    judgements = judge.judge(folder, _raw(), _download, settings, runner)
    assert [item.check_id for item in judgements.judgements] == ["q17", "q18"]
    assert judgements.of("q18") is not None
    assert not folder.exists()


@pytest.mark.parametrize(
    "content",
    [
        "kein json",
        json.dumps(
            {
                "judgements": [
                    {"check_id": "a2", "verdict": "bestanden", "uncertain": False, "reason": "x"}
                ]
            }
        ),
    ],
)
def test_invalid_answers_wait_for_another_analysis(tmp_path: Path, content: str) -> None:
    (tmp_path / judge.OUTPUT_FILE).write_text(content, encoding="utf-8")
    with pytest.raises(AnalysisUnavailableError):
        judge.read_judgements(tmp_path)


def test_unavailable_claude_code_waits(tmp_path: Path, settings: Settings) -> None:
    def runner(target: Path, _: Settings) -> None:
        raise ClaudeCodeError("no credit", ClaudeCodeFailure.USAGE_LIMIT)

    with pytest.raises(AnalysisUnavailableError, match="Guthaben"):
        judge.judge(tmp_path / "auftrag", _raw(), _download, settings, runner)
