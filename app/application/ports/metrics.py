"""Порти `/metrics`: служби systemd, ресурси сервера й записи перевірки TorrServer."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True, kw_only=True)
class AppReading:
    """Одна апка: `up` — служба працює; значення `None` — systemd їх не віддав (служба стоїть).

    `crashes` — скільки разів systemd сам піднімав службу після падіння (без перезапусків від slate).
    Диск і мережа — лічильники з початку обліку systemd; `None`, коли облік для служби не ввімкнено.
    Мережа охоплює весь IP-трафік служби, зокрема обмін з іншими апками всередині сервера.
    """

    app: str
    up: bool
    cpu_seconds: float | None = None
    anon_bytes: int | None = None
    file_bytes: int | None = None
    crashes: int = 0
    disk_read_bytes: int | None = None
    disk_written_bytes: int | None = None
    network_receive_bytes: int | None = None
    network_transmit_bytes: int | None = None


class AppsUnavailable(Exception):
    """systemd є, але дані про служби зібрати не вдалося."""


class SystemApps(Protocol):
    def read(self) -> tuple[AppReading, ...] | None:
        """Лише увімкнені служби, що існують. `None` — systemd нема (контейнер); збій — `AppsUnavailable`."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ServerReading:
    cpu_cores: int
    memory_total_bytes: int
    memory_available_bytes: int


class ServerResources(Protocol):
    def read(self) -> ServerReading: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchFacts:
    """Що перевірка завислого TorrServer записала: зависання (кількість і останній час) і останній завершений запуск."""

    hangs: int = 0
    last_hang_at: datetime | None = None
    last_run_at: datetime | None = None


class WatchRecord(Protocol):
    """Файл, який пише перевірка (від root) і читає `slate-api`."""

    def read(self) -> WatchFacts: ...

    def hung(self, at: datetime) -> None:
        """Slate перезапустив завислий TorrServer."""
        ...

    def checked(self, at: datetime) -> None:
        """Перевірка завершилася (з перезапуском чи без)."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class MetricsSources:
    apps: SystemApps
    server: ServerResources
    watch: WatchRecord


@dataclass(frozen=True, slots=True, kw_only=True)
class DiskUsage:
    size_bytes: int
    free_bytes: int
