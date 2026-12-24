"""Перевірка завислого TorrServer на сервері: systemd, /proc, HTTP-список роздач і файл відліку."""

import contextlib
import http.client
import json
import os
import subprocess
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from application.install.service_units import TORRSERVER, TORRSERVER_PORT
from application.ports.torrents import TorrentsUnavailable
from application.ports.torrserver_watch import ProcessState, Sample

STATE_FILE = "/var/lib/slate-torrserver-watch/state.json"
_CALL_TIMEOUT = 5.0
# Стани роздачі в TorrServer: 0 додано, 1 читає метадані, 2 прогрів, 3 віддає; 4 закрита й 5 лише в базі — неактивні.
_ACTIVE_STATES = frozenset({0, 1, 2, 3})
_STAT_CPU_FIELDS = (13, 14)  # utime, stime у /proc/<pid>/stat


def _systemctl(*arguments: str) -> str:
    return subprocess.run(  # noqa: S603 — команда складена тут
        ["systemctl", *arguments],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout


class SystemdTorrServer:
    def state(self) -> ProcessState | None:
        shown = dict(
            line.partition("=")[::2]
            for line in _systemctl(
                "show", TORRSERVER, "--property=ActiveState,MainPID"
            ).splitlines()
        )
        pid = int(shown.get("MainPID") or 0)
        if shown.get("ActiveState") != "active" or pid <= 0:
            return None
        try:
            return ProcessState(pid=pid, cpu_seconds=_cpu_seconds(pid))
        except OSError, ValueError, IndexError:
            return None  # процес щойно завершився

    def restart(self) -> None:
        # try-restart не запускає зупинену службу: ручну зупинку не скасовуємо.
        _systemctl("try-restart", TORRSERVER)


def _cpu_seconds(pid: int) -> float:
    text = Path(f"/proc/{pid}/stat").read_text()
    # Назва процесу в дужках може містити пробіли: поля рахуються після останньої «)».
    fields = text.rpartition(")")[2].split()
    # Після «)» перше поле — state (третє в файлі), тому зсув -2.
    ticks = sum(int(fields[index - 2]) for index in _STAT_CPU_FIELDS)
    return ticks / os.sysconf("SC_CLK_TCK")


class HttpActiveTorrents:
    def __init__(self, base_url: str = f"http://127.0.0.1:{TORRSERVER_PORT}") -> None:
        self._base_url = base_url

    def count(self) -> int:
        request = urllib.request.Request(  # noqa: S310 — адреса локальна
            f"{self._base_url}/torrents",
            data=json.dumps({"action": "list"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=_CALL_TIMEOUT) as response:  # noqa: S310
                answer = json.loads(response.read(20 * 1024 * 1024))
        except OSError, http.client.HTTPException, ValueError:
            raise TorrentsUnavailable("TorrServer не відповідає") from None
        if not isinstance(answer, list):
            raise TorrentsUnavailable("TorrServer відповів не списком")
        return sum(
            1
            for torrent in answer
            if isinstance(torrent, dict) and torrent.get("stat") in _ACTIVE_STATES
        )


class JsonWatchState:
    def __init__(self, path: Path = Path(STATE_FILE)) -> None:
        self._path = path

    def load(self) -> Sample | None:
        try:
            raw = json.loads(self._path.read_text())
            since = raw.get("busy_since")
            return Sample(
                at=datetime.fromisoformat(raw["at"]),
                pid=int(raw["pid"]),
                cpu_seconds=float(raw["cpu_seconds"]),
                busy_since=datetime.fromisoformat(since) if since else None,
                busy_cpu=float(raw.get("busy_cpu", 0.0)),
            )
        except OSError, ValueError, KeyError, TypeError, AttributeError:
            return None  # нема файлу чи він зіпсований: відлік починається спочатку

    def save(self, sample: Sample | None) -> None:
        if sample is None:
            with contextlib.suppress(FileNotFoundError):
                self._path.unlink()
            return
        data = {
            "at": sample.at.isoformat(),
            "pid": sample.pid,
            "cpu_seconds": sample.cpu_seconds,
            "busy_since": sample.busy_since.isoformat() if sample.busy_since else None,
            "busy_cpu": sample.busy_cpu,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data))
        temporary.replace(self._path)
