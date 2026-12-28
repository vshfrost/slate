"""Порт списку неповних серіалів, які slate оновлює."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from application.ports.viewing import ViewingRepository
from application.ports.works import WorksRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class SeriesWatch:
    """Один сезон, за яким стежимо. `name` і `year` — тека `.strm`: вона не міняється при заміні роздачі."""

    id: UUID
    info_hash: str
    release_title: str
    torrent_url: str  # .torrent топіка без apikey
    name: str
    year: int | None
    season: int
    have: int
    total: int
    added_at: datetime
    changed_at: datetime  # коли роздача востаннє змінилась
    fresh: tuple[str, ...] = ()  # нові непереглянуті серії (шляхи `.strm`)
    checked_at: datetime | None = None
    dead_at: datetime | None = None  # коли поставлено ❗
    indexer: str = ""  # трекер роздачі; порожньо — записано до появи поля
    tmdb_id: int | None = None  # серіал в TMDB; `None` — невідомо
    enabled: bool = (
        True  # вимкнене стеження не перевіряється, але лишає посилання й дані
    )
    downloaded: bool = False  # скачаний сезон (qBittorrent), а не стрім
    off_reason: str = ""  # чому вимкнено без людини: `replaced`
    # Питання «що робити» про застарілу роздачу: id відкритого (чи вже закритого відповіддю «Знайти іншу
    # роздачу») питання; `None` — не питали. Нова роздача чи «Стежити далі» скидають обидва поля.
    question_id: UUID | None = None
    answered: bool = False


class SeriesRepository(Protocol):
    async def add(self, watch: SeriesWatch) -> None: ...

    async def get(self, watch_id: UUID) -> SeriesWatch | None: ...

    async def all(self) -> Sequence[SeriesWatch]:
        """Лише ввімкнені, за назвою й сезоном."""
        ...

    async def everything(self) -> Sequence[SeriesWatch]:
        """Усі, вимкнені теж."""
        ...

    async def update(self, watch: SeriesWatch) -> None:
        """Прибраний тим часом запис не повертає."""
        ...

    async def remove(self, watch_id: UUID) -> None: ...


class SeriesUnitOfWork(UnitOfWork, Protocol):
    @property
    def series(self) -> SeriesRepository: ...

    @property
    def works(self) -> WorksRepository: ...

    @property
    def viewing(self) -> ViewingRepository: ...
