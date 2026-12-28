"""Дані старого агента (torrserver-agent), прочитані з його файлів, і unit of work перенесення."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from application.ports.notes import NotesRepository
from application.ports.played import PlayedRepository
from application.ports.series import SeriesRepository
from application.ports.settings import SettingsRepository
from application.ports.unit_of_work import UnitOfWork
from application.ports.users import UserRepository
from application.ports.viewing import ViewingRepository
from application.ports.waitlist import WaitlistRepository
from application.ports.wall import WallRepository
from application.ports.works import WorksRepository
from domain.viewing.speed_calibration import SpeedSample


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
class LegacyData:
    views: Sequence[LegacyView] = ()
    series: Sequence[LegacySeries] = ()
    waiting: Sequence[LegacyWait] = ()
    samples: Sequence[LegacySample] = ()
    missing: Sequence[str] = ()  # імена файлів, яких у теці нема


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
