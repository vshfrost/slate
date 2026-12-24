"""Файл, у який перевірка завислого TorrServer (root) пише зависання, а `slate-api` їх читає."""

import json
import os
from datetime import datetime
from pathlib import Path

from application.ports.metrics import WatchFacts

RECORD_FILE = "/var/lib/slate-torrserver-watch/metrics.json"
_READABLE = 0o644


class JsonWatchRecord:
    def __init__(self, path: Path = Path(RECORD_FILE)) -> None:
        self._path = path

    def read(self) -> WatchFacts:
        try:
            raw = json.loads(self._path.read_text())
            return WatchFacts(
                hangs=int(raw.get("hangs", 0)),
                last_hang_at=_moment(raw.get("last_hang_at")),
                last_run_at=_moment(raw.get("last_run_at")),
            )
        except OSError, ValueError, TypeError, AttributeError:
            return WatchFacts()  # нема файлу чи він зіпсований: зависань ще не було

    def hung(self, at: datetime) -> None:
        facts = self.read()
        self._write(
            WatchFacts(
                hangs=facts.hangs + 1, last_hang_at=at, last_run_at=facts.last_run_at
            )
        )

    def checked(self, at: datetime) -> None:
        facts = self.read()
        self._write(
            WatchFacts(
                hangs=facts.hangs, last_hang_at=facts.last_hang_at, last_run_at=at
            )
        )

    def _write(self, facts: WatchFacts) -> None:
        data = {
            "hangs": facts.hangs,
            "last_hang_at": _text(facts.last_hang_at),
            "last_run_at": _text(facts.last_run_at),
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data))
        # Пише root, читає `slate-api` (користувач slate): файл має бути читабельним усім.
        os.chmod(temporary, _READABLE)  # noqa: PTH101
        temporary.replace(self._path)


def _moment(value: object) -> datetime | None:
    return datetime.fromisoformat(value) if isinstance(value, str) else None


def _text(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment is not None else None
