import json
import logging
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import radarauditor
from radarauditor.config import Settings
from radarauditor.db.app_settings import (
    WORKER_HEARTBEAT_KEY,
    WorkerCapabilities,
    WorkerHeartbeat,
)
from radarauditor.db.repositories import Repositories
from radarauditor.errors import ClaudeCodeError, ClaudeCodeFailure
from radarauditor.jobs.claude_code import failure_reason, ping_claude_code

logger = logging.getLogger(__name__)

CAPABILITY_REFRESH = timedelta(minutes=10)
ALIVE_MAX_AGE = timedelta(minutes=3)
WATCHDOG_INTERVAL_SECONDS = 30.0
WATCHDOG_EXIT_CODE = 70
CLAUDE_STATUS_TIMEOUT_SECONDS = 20
CHROMIUM_DIR_PREFIXES = ("chromium-", "chromium_headless_shell-")
PLAYWRIGHT_BROWSERS_ENV = "PLAYWRIGHT_BROWSERS_PATH"


def playwright_browsers_dir() -> Path:
    configured = os.environ.get(PLAYWRIGHT_BROWSERS_ENV)
    if configured and configured != "0":
        return Path(configured)
    if configured == "0":
        import playwright

        return Path(playwright.__file__).parent / "driver" / "package" / ".local-browsers"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    return Path.home() / ".cache" / "ms-playwright"


def chromium_installed(browsers_dir: Path) -> bool:
    if not browsers_dir.is_dir():
        return False
    return any(
        entry.is_dir() and entry.name.startswith(CHROMIUM_DIR_PREFIXES)
        for entry in browsers_dir.iterdir()
    )


API_KEY_LOGIN = "api_key"


def claude_login_state(command: str = "claude") -> tuple[bool, bool]:
    executable = shutil.which(command)
    if executable is None:
        return False, False
    return True, _reports_logged_in(_run_command([executable, "auth", "status"]))


def _reports_logged_in(output: str | None) -> bool:
    if not output:
        return False
    try:
        status = json.loads(output)
    except json.JSONDecodeError:
        return False
    return (
        isinstance(status, dict)
        and status.get("loggedIn") is True
        and status.get("authMethod") == API_KEY_LOGIN
    )


def _run_command(command: list[str]) -> str | None:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=CLAUDE_STATUS_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Could not run %s: %s", command[0], exc)
        return None
    return completed.stdout


def browser_profile_present(profile_dir: Path) -> bool:
    return profile_dir.is_dir() and any(profile_dir.iterdir())


def analysis_state(
    claude_cli: bool, claude_logged_in: bool, ping: Callable[[], None]
) -> tuple[bool, str | None]:
    if not claude_cli:
        return False, failure_reason(ClaudeCodeFailure.NOT_INSTALLED)
    if not claude_logged_in:
        return False, failure_reason(ClaudeCodeFailure.NOT_LOGGED_IN)
    try:
        ping()
    except ClaudeCodeError as exc:
        logger.warning("Claude Code did not answer the check: %s", exc)
        return False, failure_reason(exc.failure)
    return True, None


def detect_capabilities(
    settings: Settings, ping: Callable[[Settings], None] = ping_claude_code
) -> WorkerCapabilities:
    claude_cli, claude_logged_in = claude_login_state(settings.analysis_claude_command)
    available, reason = analysis_state(claude_cli, claude_logged_in, lambda: ping(settings))
    return WorkerCapabilities(
        chromium=chromium_installed(playwright_browsers_dir()),
        claude_cli=claude_cli,
        claude_logged_in=claude_logged_in,
        browser_profile=browser_profile_present(settings.browser_profile_dir),
        analysis_available=available,
        analysis_reason=reason,
    )


class CapabilityProbe:
    def __init__(
        self,
        detect: Callable[[], WorkerCapabilities],
        refresh: timedelta = CAPABILITY_REFRESH,
    ) -> None:
        self._detect = detect
        self._refresh = refresh
        self._cached: tuple[datetime, WorkerCapabilities] | None = None

    def current(self, now: datetime) -> WorkerCapabilities:
        if self._cached is None or now - self._cached[0] >= self._refresh:
            self._cached = (now, self._detect())
        return self._cached[1]


def build_heartbeat(now: datetime, capabilities: WorkerCapabilities) -> WorkerHeartbeat:
    return WorkerHeartbeat(at=now, version=radarauditor.__version__, capabilities=capabilities)


def write_heartbeat(repositories: Repositories, heartbeat: WorkerHeartbeat) -> None:
    repositories.set_setting(WORKER_HEARTBEAT_KEY, heartbeat.model_dump(mode="json"))


def touch_alive_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()


def alive_file_fresh(path: Path, now: datetime, max_age: timedelta = ALIVE_MAX_AGE) -> bool:
    try:
        modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:
        return False
    return now - modified <= max_age


def run_watchdog(
    path: Path,
    stop: threading.Event,
    exit_process: Callable[[int], object] = os._exit,
    interval: float = WATCHDOG_INTERVAL_SECONDS,
) -> None:
    while not stop.wait(interval):
        if not alive_file_fresh(path, datetime.now(UTC)):
            logger.critical(
                "Alive file %s is older than %s: the worker is hung, exiting for a restart",
                path,
                ALIVE_MAX_AGE,
            )
            exit_process(WATCHDOG_EXIT_CODE)
            return
