import functools
import threading
from collections.abc import Iterator
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID

import pytest
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from radarauditor.db.models import CheckOutcome
from radarauditor.quality.catalog import load_quality_catalogue
from radarauditor.quality.checks import evaluate_quality
from radarauditor.quality.collect import collect_quality, limits_from

ROOT = Path(__file__).resolve().parents[1]
SITE = Path(__file__).resolve().parent / "fixtures" / "qualitaet"
AUDIT_ID = UUID("00000000-0000-4000-8000-0000000000e9")
CATALOGUE = load_quality_catalogue(ROOT / "config" / "qualitaetskatalog.yaml")


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        return


@pytest.fixture
def site() -> Iterator[str]:
    handler = functools.partial(_QuietHandler, directory=str(SITE))
    server = ThreadingHTTPServer(("localhost", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://localhost:{server.server_address[1]}/"
    finally:
        server.shutdown()


async def _chromium_available() -> bool:
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch()
            await browser.close()
    except PlaywrightError:
        return False
    return True


async def test_the_test_site_shows_its_barriers(site: str, tmp_path: Path) -> None:
    if not await _chromium_available():
        pytest.skip("no Chromium for Playwright installed")

    async def upload(name: str, payload: bytes) -> str:
        (tmp_path / name).write_bytes(payload)
        return name

    raw = await collect_quality(
        site, False, limits_from(CATALOGUE), ROOT / "config" / "axe", "chromium", upload
    )
    evaluated = evaluate_quality(AUDIT_ID, raw, CATALOGUE, None, {}, frozenset())
    results = {result.check_id: result for result in evaluated}

    assert [item.reason for item in raw.skipped] == ["blog"]
    assert raw.cookies is not None and raw.cookies.rejected
    assert results["r4"].outcome is CheckOutcome.FAILED
    assert results["q2"].outcome is not CheckOutcome.PASSED
    assert results["q4"].outcome is not CheckOutcome.PASSED
    assert results["q5"].outcome is not CheckOutcome.PASSED
    assert results["q8"].measured["unreached"] == 1
    assert results["q10"].outcome is not CheckOutcome.PASSED
    assert results["q11"].outcome is not CheckOutcome.PASSED
    assert results["q15"].outcome is CheckOutcome.FAILED
    assert results["q16"].outcome is CheckOutcome.FAILED
    assert results["r1"].outcome is CheckOutcome.PASSED
    assert results["r2"].outcome is CheckOutcome.FAILED
    assert results["r5"].outcome is CheckOutcome.FAILED
    assert results["s1"].outcome is not CheckOutcome.PASSED
    assert results["s2"].outcome is CheckOutcome.PASSED
    assert results["s3"].outcome is CheckOutcome.PASSED
    assert results["s4"].outcome is CheckOutcome.NOT_APPLICABLE
    assert results["t1"].outcome is CheckOutcome.FAILED
    assert results["t2"].outcome is CheckOutcome.FAILED
