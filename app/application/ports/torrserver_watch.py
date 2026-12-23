"""Порти перевірки завислого TorrServer: процес, список роздач і збережений відлік."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcessState:
    """Працюючий процес TorrServer: `cpu_seconds` — скільки процесорного часу він спалив за весь свій вік."""

    pid: int
    cpu_seconds: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Sample:
    """Знімок попередньої перевірки.

    `busy_since` — з якого моменту навантаження безперервно високе, а активних роздач нема;
    `busy_cpu` — `cpu_seconds` у цей момент.
    """

    at: datetime
    pid: int
    cpu_seconds: float
    busy_since: datetime | None = None
    busy_cpu: float = 0.0


class TorrServerProcess(Protocol):
    def state(self) -> ProcessState | None:
        """`None` — служба не працює (зупинена вручну чи впала)."""
        ...

    def restart(self) -> None:
        """Перезапускає `torrserver.service`, лише якщо він працює: зупинену службу не запускає."""
        ...


class ActiveTorrents(Protocol):
    def count(self) -> int:
        """Скільки роздач зараз активні; TorrServer не віддав список — `TorrentsUnavailable`."""
        ...


class WatchState(Protocol):
    def load(self) -> Sample | None: ...

    def save(self, sample: Sample | None) -> None:
        """`None` — стерти: відлік починається спочатку."""
        ...
