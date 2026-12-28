"""Дані старого агента (torrserver-agent), прочитані з його файлів, і unit of work перенесення."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

from application.ports.library import StrmLibrary
from application.ports.notes import NotesRepository
from application.ports.played import PlayedRepository
from application.ports.series import SeriesRepository
from application.ports.settings import SettingsRepository
from application.ports.torrents import TorrentFile
from application.ports.unit_of_work import UnitOfWork
from application.ports.users import UserRepository
from application.ports.viewing import ViewingRepository
from application.ports.waitlist import WaitlistRepository
from application.ports.wall import WallRepository
from application.ports.works import WorksRepository
from domain.viewing.speed_calibration import SpeedSample

# Необовʼязковий файл відповідностей «запис історії → твір TMDB» у теці імпорту.
WORK_MAP = "work_map.json"


class LegacyDataError(Exception):
    """Дані старого агента не можна перенести; текст показується людині."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacyView:
    """Рядок `watched.md`; порожнє поле — `""`."""

    day: date
    who: str
    title: str
    year: str
    quality: str
    tracker: str
    note: str
    downloaded: bool
    size: int | None  # байт; `None` — невідомо
    seeders: int | None
    languages: tuple[str, ...]  # коди мов аудіо; порожньо — невідомо
    identity: str  # незмінні колонки рядка: нотатку стара система переписує


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacySeries:
    info_hash: str
    title: str
    torrent_url: str  # без apikey; порожньо — оновити роздачу нічим
    have: int
    total: int
    added: date
    changed: date
    checked: date | None
    dead: date | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacyWait:
    id: str
    title: str
    year: int | None
    series: bool
    season: int | None
    added: date
    notified: tuple[int, ...] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacySample:
    sample: SpeedSample
    measured_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacyMapping:
    """Запис `work_map.json`: яких записів історії він стосується і який це твір."""

    number: int  # номер запису у файлі, з 1
    title: str  # колонка «Фільм»
    year: str  # колонка «Рік»; порожньо — записи без року
    day: date | None  # None — записи будь-якого дня
    work: (
        tuple[Literal["movie", "tv"], int] | None
    )  # тип і id TMDB; None — не переносити


@dataclass(frozen=True, slots=True, kw_only=True)
class LegacyData:
    views: Sequence[LegacyView] = ()
    series: Sequence[LegacySeries] = ()
    waiting: Sequence[LegacyWait] = ()
    samples: Sequence[LegacySample] = ()
    mapping: Sequence[LegacyMapping] = ()
    missing: Sequence[str] = ()  # імена файлів, яких у теці нема


@dataclass(frozen=True, slots=True, kw_only=True)
class SavedTorrent:
    """Торент, збережений у базі TorrServer."""

    info_hash: str  # нижній регістр
    title: str
    poster: str
    size: int  # байт; 0 — невідомо
    added_at: datetime | None


class SavedTorrents(Protocol):
    """Стан старого TorrServer, перенесений у TorrServer slate; лише читання."""

    async def saved(self) -> list[SavedTorrent]: ...

    async def listed(self) -> dict[str, str]: ...

    async def files(self, info_hash: str, within: float) -> list[TorrentFile]: ...


class LegacyStrmLibrary(StrmLibrary, Protocol):
    async def linked(
        self, paths: Sequence[tuple[str, ...]]
    ) -> dict[tuple[str, ...], str]:
        """Які з цих `.strm` уже є: шлях → hash торента (порожньо — чужий файл)."""
        ...


class LegacyUnitOfWork(UnitOfWork, Protocol):
    @property
    def settings(self) -> SettingsRepository: ...

    @property
    def users(self) -> UserRepository: ...

    @property
    def viewing(self) -> ViewingRepository: ...

    @property
    def series(self) -> SeriesRepository: ...

    @property
    def waitlist(self) -> WaitlistRepository: ...

    @property
    def played(self) -> PlayedRepository: ...

    @property
    def works(self) -> WorksRepository: ...

    @property
    def wall(self) -> WallRepository: ...

    @property
    def notes(self) -> NotesRepository: ...
