"""Порт творів журналу: назва, рік, id TMDB, постер і опис."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.media import CardDetails
from application.ports.unit_of_work import UnitOfWork
from domain.works.work import Work


class WorksRepository(Protocol):
    async def get(self, work_id: UUID) -> Work | None: ...

    async def by_tmdb(self, kind: str, tmdb_id: int) -> Work | None: ...

    async def of_kind(self, kind: str) -> list[Work]: ...

    async def add(self, work: Work) -> None: ...

    async def update(self, work: Work) -> None:
        """Усе, крім копії постера."""
        ...

    async def merge(self, *, keep: UUID, drop: UUID) -> None:
        """Додавання й перегляди `drop` стають твору `keep`; `drop` зникає."""
        ...

    async def save_poster(self, work_id: UUID, full: bytes, small: bytes) -> None: ...

    async def poster(self, work_id: UUID, *, small: bool) -> bytes | None:
        """`None` — твору чи копії нема."""
        ...

    async def set_card_details(
        self, work_id: UUID, details: CardDetails, at: datetime
    ) -> None:
        """Зберегти дані картки з каталогу; порожній опис не стирає збережений.

        Жанри (`details.genres`) зводяться до точних і стають звʼязками твору: нові потрапляють у довідник, зайві
        зникають. `None` — джерело жанрів не знає: звʼязки лишаються.
        """
        ...

    async def mark_card_asked(self, work_id: UUID, at: datetime) -> None:
        """Каталог питали, а він тайтла не знає: наступного разу питатимуть не раніше ніж за добу."""
        ...

    async def without_genres(self, *, asked_before: datetime, limit: int) -> list[Work]:
        """Твори з id TMDB без жанрів, яких каталог не питали відтоді `asked_before`; не питані ніколи — першими."""
        ...

    async def listing(self) -> list[Work]: ...

    async def set_running(self, tmdb_id: int, running: bool) -> None:
        """Серіал ще виходить чи ні; твору з цим id TMDB нема — нічого."""
        ...

    async def of_view(self, view_id: UUID) -> Work | None:
        """Твір додавання; `None` — додавання без твору."""
        ...

    async def of_played(self, played_id: UUID) -> Work | None:
        """Твір запису «переглянуто»; `None` — запис без твору."""
        ...


class WorksUnitOfWork(UnitOfWork, Protocol):
    @property
    def works(self) -> WorksRepository: ...
