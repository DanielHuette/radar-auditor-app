import json
import os
import re
import shutil
import socket
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from uuid import UUID

BIN_DIR_VARIABLE = "RADAR_PG_BIN"
_DEBIAN_ROOT = Path("/usr/lib/postgresql")
_ERROR = re.compile(r"ERROR:\s+(.+)")
_SUPERUSER = "postgres"
_TIMEOUT_SECONDS = 120


class DatabaseError(Exception): ...


def _has_tools(directory: Path) -> bool:
    return all(shutil.which(tool, path=str(directory)) for tool in ("initdb", "pg_ctl", "psql"))


def _pgserver_bin_dir() -> Path | None:
    spec = find_spec("pgserver")
    if spec is None or spec.origin is None:
        return None
    return Path(spec.origin).parent / "pginstall" / "bin"


def _debian_bin_dirs() -> list[Path]:
    if not _DEBIAN_ROOT.is_dir():
        return []
    versions = [path for path in _DEBIAN_ROOT.iterdir() if path.name.isdigit()]
    return [
        path / "bin" for path in sorted(versions, key=lambda path: int(path.name), reverse=True)
    ]


def find_bin_dir() -> Path | None:
    configured = os.environ.get(BIN_DIR_VARIABLE)
    on_path = shutil.which("pg_ctl")
    candidates = [
        Path(configured) if configured else None,
        Path(on_path).parent if on_path else None,
        *_debian_bin_dirs(),
        _pgserver_bin_dir(),
    ]
    return next((path for path in candidates if path is not None and _has_tools(path)), None)


def runs_as_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


@dataclass(frozen=True)
class Caller:
    role: str
    user_id: UUID | None = None

    def variables(self) -> dict[str, str]:
        claims: dict[str, str] = {"role": self.role}
        if self.user_id is not None:
            claims["sub"] = str(self.user_id)
        return {"caller_role": self.role, "caller_claims": json.dumps(claims)}


_SWITCH_TO_CALLER = "set request.jwt.claims = :'caller_claims';\nset role :\"caller_role\";\n"


class PostgresCluster:
    def __init__(self, bin_dir: Path, root: Path) -> None:
        self._bin_dir = bin_dir
        self._data_dir = root / "data"
        self._log = root / "postgres.log"
        self.port = _free_port()

    def tool(self, name: str) -> str:
        path = shutil.which(name, path=str(self._bin_dir))
        if path is None:
            raise FileNotFoundError(f"{name} not found in {self._bin_dir}")
        return path

    def _call(self, arguments: list[str], stdin: str | None = None) -> str:
        completed = subprocess.run(
            arguments,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode != 0:
            found = _ERROR.search(completed.stderr)
            raise DatabaseError(found.group(1).strip() if found else completed.stderr.strip())
        return completed.stdout

    def start(self) -> None:
        self._call(
            [
                self.tool("initdb"),
                "-D",
                str(self._data_dir),
                "-U",
                _SUPERUSER,
                "-A",
                "trust",
                "-E",
                "UTF8",
                "--no-locale",
                "--no-sync",
            ]
        )
        options = (
            f"-p {self.port} -c listen_addresses=127.0.0.1 "
            "-c unix_socket_directories='' -c fsync=off"
        )
        self._call(
            [self.tool("pg_ctl"), "-D", str(self._data_dir), "-l", str(self._log), "-o", options]
            + ["-w", "start"]
        )

    def stop(self) -> None:
        self._call([self.tool("pg_ctl"), "-D", str(self._data_dir), "-m", "immediate", "stop"])

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.stop()

    def psql(
        self,
        database: str,
        script: str,
        variables: Mapping[str, str],
        *,
        single_transaction: bool = True,
    ) -> str:
        arguments = [self.tool("psql"), "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1"]
        if single_transaction:
            arguments.append("-1")
        arguments += ["-h", "127.0.0.1", "-p", str(self.port), "-U", _SUPERUSER, "-d", database]
        for name, value in variables.items():
            arguments += ["-v", f"{name}={value}"]
        return self._call([*arguments, "-f", "-"], stdin=script)

    def create_database(self, name: str, template: str | None = None) -> "Database":
        source = f' template "{template}"' if template else ""
        self.psql("postgres", f'create database "{name}"{source};', {}, single_transaction=False)
        return Database(self, name)

    def drop_database(self, name: str) -> None:
        self.psql(
            "postgres",
            f'drop database if exists "{name}" with (force);',
            {},
            single_transaction=False,
        )


@dataclass(frozen=True)
class Database:
    cluster: PostgresCluster
    name: str

    def run(self, sql: str, caller: Caller | None = None, **variables: str) -> str:
        if caller is None:
            return self.cluster.psql(self.name, sql, variables)
        return self.cluster.psql(
            self.name, _SWITCH_TO_CALLER + sql, {**variables, **caller.variables()}
        )

    def run_file(self, path: Path) -> None:
        self.run(path.read_text(encoding="utf-8"))

    def rows(self, query: str, caller: Caller | None = None, **variables: str) -> list[Any]:
        wrapped = f"select coalesce(json_agg(row_to_json(q)), '[]') from (\n{query}\n) q;"
        result: list[Any] = json.loads(self.run(wrapped, caller, **variables))
        return result

    def value(self, query: str, caller: Caller | None = None, **variables: str) -> Any:
        rows = self.rows(query, caller, **variables)
        if len(rows) != 1 or len(rows[0]) != 1:
            raise DatabaseError(f"Expected one value, got {rows}")
        return next(iter(rows[0].values()))


def pg_array(items: Iterable[str | None]) -> str:

    def element(item: str | None) -> str:
        if item is None:
            return "NULL"
        return '"' + item.replace("\\", "\\\\").replace('"', '\\"') + '"'

    return "{" + ",".join(element(item) for item in items) + "}"
