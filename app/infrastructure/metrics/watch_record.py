"""Файл, у який перевірка завислого TorrServer (root) пише зависання, а `slate-api` їх читає."""

from datetime import datetime
from pathlib import Path

from application.ports.metrics import WatchFacts


class JsonWatchRecord:
    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> WatchFacts:
        raise NotImplementedError

    def hung(self, at: datetime) -> None:
        raise NotImplementedError

    def checked(self, at: datetime) -> None:
        raise NotImplementedError
