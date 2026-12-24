"""Порти `/metrics`: служби systemd, ресурси сервера, записи перевірки TorrServer, база, зв'язки й диск."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from application.ports.torrents import Downloads
from application.ports.torrserver_watch import ActiveTorrents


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


class DiskStorage(Protocol):
    def usage(self) -> DiskUsage | None:
        """Місце на диску теки; теку не прочитано — `None`."""
        ...


class SourceUnavailable(Exception):
    """Джерело (база) не відповіло; текст без адрес і паролів."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DatabaseReading:
    """Черга задач і ліміт скачувань, як їх бачить база.

    `finished` — скільки задач завершилось: (вид, `succeeded` чи `failed`) → кількість. Невдала спроба, після якої
    буде повтор, тут не `failed`: задача лишається в черзі. `oldest_due_seconds` — скільки чекає найстаріша задача,
    час якої вже настав; таких нема — 0.
    """

    queued: int
    running: int
    finished: Mapping[tuple[str, str], int]
    oldest_due_seconds: float
    download_limit_bytes: int


class DatabaseStats(Protocol):
    async def read(self, now: datetime) -> DatabaseReading:
        """Лише читання. База не відповіла → `SourceUnavailable`."""
        ...


class DependencyProbe(Protocol):
    """Апка, з якою працює slate. Її створюють лише для налаштованої."""

    app: str

    def up(self) -> bool:
        """Апка відповіла (будь-яким HTTP-кодом, окрім 5xx) — так, мовчить чи помилка сервера — ні."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ServiceSources:
    """Що `/metrics` питає в робочих сервісів; `None` — апку не налаштовано."""

    database: DatabaseStats
    dependencies: tuple[DependencyProbe, ...]
    torrents: ActiveTorrents
    downloads: Downloads | None
    storage: DiskStorage | None
