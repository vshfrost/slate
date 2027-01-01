"""Твори журналу на AsyncSession того ж unit of work."""

import logging
from collections.abc import Iterable
from datetime import datetime
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import Select, delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.media import CardDetails
from domain.viewing.authorship import plain_name
from domain.works.genres import exact_genre, main_genres
from domain.works.work import Work
from infrastructure.db.notes.repository import SqlAlchemyNotesRepository
from infrastructure.db.played.tables import PlayedRow
from infrastructure.db.viewing.tables import ViewRow
from infrastructure.db.works.tables import GenreRow, WorkGenreRow, WorkRow

logger = logging.getLogger(__name__)


def _select() -> Select[tuple[Any, ...]]:
    """Усе, крім самих копій постера: вони великі, а списку потрібне лише `є копія`."""
    columns = select(
        WorkRow.id,
        WorkRow.kind,
        WorkRow.title,
        WorkRow.other_title,
        WorkRow.year,
        WorkRow.tmdb_id,
        WorkRow.imdb_id,
        WorkRow.overview,
        WorkRow.poster_url,
        WorkRow.poster.is_not(None),
        WorkRow.genres,
        WorkRow.runtime_min,
        WorkRow.seasons,
        WorkRow.card_details_at,
    )
    return cast("Select[tuple[Any, ...]]", columns)


def _work(row: tuple[object, ...]) -> Work:
    return Work(
        id=cast(UUID, row[0]),
        kind=cast(Literal["movie", "tv"], row[1]),
        title=cast(str, row[2]),
        other_title=cast(str, row[3]),
        year=cast(int | None, row[4]),
        tmdb_id=cast(int | None, row[5]),
        imdb_id=cast(str | None, row[6]),
        overview=cast(str, row[7]),
        poster_url=cast(str | None, row[8]),
        has_poster=cast(bool, row[9]),
        genres=None if row[10] is None else tuple(cast(list[str], row[10])),
        runtime_min=cast(int | None, row[11]),
        seasons=cast(int | None, row[12]),
        card_details_at=cast(datetime | None, row[13]),
    )


class SqlAlchemyWorksRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, work_id: UUID) -> Work | None:
        row = (
            await self._session.execute(_select().where(WorkRow.id == work_id))
        ).first()
        return None if row is None else _work(tuple(row))

    async def by_tmdb(self, kind: str, tmdb_id: int) -> Work | None:
        row = (
            await self._session.execute(
                _select().where(WorkRow.kind == kind, WorkRow.tmdb_id == tmdb_id)
            )
        ).first()
        return None if row is None else _work(tuple(row))

    async def of_kind(self, kind: str) -> list[Work]:
        rows = await self._session.execute(_select().where(WorkRow.kind == kind))
        return [_work(tuple(row)) for row in rows]

    async def add(self, work: Work) -> None:
        self._session.add(WorkRow(**_values(work)))
        await self._session.flush()
        await self._adopt_notes(work)

    async def update(self, work: Work) -> None:
        await self._session.execute(
            update(WorkRow).where(WorkRow.id == work.id).values(**_values(work))
        )
        await self._adopt_notes(work)

    async def _adopt_notes(self, work: Work) -> None:
        """Тайтл, що мав лише назву, став твором: його нотатка (`name:<назва>`) переходить до твору."""
        names = [plain_name(n) for n in (work.title, work.other_title)]
        keys = [f"name:{name}" for name in names if name]
        await SqlAlchemyNotesRepository(self._session).fold(keys, f"work:{work.id}")

    async def merge(self, *, keep: UUID, drop: UUID) -> None:
        for table in (ViewRow, PlayedRow):
            await self._session.execute(
                update(table).where(table.work_id == drop).values(work_id=keep)
            )
        await SqlAlchemyNotesRepository(self._session).fold(
            [f"work:{drop}"], f"work:{keep}"
        )
        await self._session.execute(delete(WorkRow).where(WorkRow.id == drop))

    async def save_poster(self, work_id: UUID, full: bytes, small: bytes) -> None:
        await self._session.execute(
            update(WorkRow)
            .where(WorkRow.id == work_id)
            .values(poster=full, poster_small=small)
        )

    async def poster(self, work_id: UUID, *, small: bool) -> bytes | None:
        column = WorkRow.poster_small if small else WorkRow.poster
        return await self._session.scalar(select(column).where(WorkRow.id == work_id))

    async def set_running(self, tmdb_id: int, running: bool) -> None:
        await self._session.execute(
            update(WorkRow)
            .where(WorkRow.kind == "tv", WorkRow.tmdb_id == tmdb_id)
            .values(running=running)
        )

    async def set_card_details(
        self, work_id: UUID, details: CardDetails, at: datetime
    ) -> None:
        values: dict[str, object] = {
            "genres": details.genres,
            "runtime_min": details.runtime_min,
            "seasons": details.seasons,
            "card_details_at": at,
        }
        if details.overview:
            values["overview"] = details.overview
        await self._session.execute(
            update(WorkRow).where(WorkRow.id == work_id).values(**values)
        )
        # Джерело не знає жанрів (`None`) — наявні звʼязки лишаються.
        if details.genres is not None:
            await self._link_genres(work_id, details.genres)

    async def _link_genres(self, work_id: UUID, names: Iterable[str]) -> None:
        """Звʼязки твору стають рівно жанрами джерела; нові жанри потрапляють у довідник."""
        exact: dict[str, str] = {}
        for raw in names:
            name = exact_genre(raw)
            if name is not None:
                exact.setdefault(name.lower(), name)
        ids: dict[int, str] = {}
        # Однаковий порядок у всіх записів, щоб одночасні не чекали одне одного по колу.
        for key in sorted(exact):
            await self._session.execute(
                insert(GenreRow)
                .values(name=exact[key])
                .on_conflict_do_nothing(index_elements=[func.lower(GenreRow.name)])
            )
            genre_id = await self._session.scalar(
                select(GenreRow.id).where(func.lower(GenreRow.name) == key)
            )
            ids[cast(int, genre_id)] = exact[key]
        linked = set(
            await self._session.scalars(
                select(WorkGenreRow.genre_id).where(WorkGenreRow.work_id == work_id)
            )
        )
        await self._session.execute(
            delete(WorkGenreRow).where(
                WorkGenreRow.work_id == work_id,
                WorkGenreRow.genre_id.not_in(list(ids)),
            )
        )
        for genre_id, name in ids.items():
            if genre_id in linked:
                continue
            await self._session.execute(
                insert(WorkGenreRow)
                .values(work_id=work_id, genre_id=genre_id)
                .on_conflict_do_nothing()
            )
            if not main_genres(name):
                # Без назви тайтла: у журнал потрапляє лише жанр.
                logger.warning("Жанр без основного: %s", name)

    async def mark_card_asked(self, work_id: UUID, at: datetime) -> None:
        await self._session.execute(
            update(WorkRow).where(WorkRow.id == work_id).values(card_details_at=at)
        )

    async def without_genres(self, *, asked_before: datetime, limit: int) -> list[Work]:
        linked = exists().where(WorkGenreRow.work_id == WorkRow.id)
        rows = await self._session.execute(
            _select()
            .where(
                WorkRow.tmdb_id.is_not(None),
                ~linked,
                or_(
                    WorkRow.card_details_at.is_(None),
                    WorkRow.card_details_at < asked_before,
                ),
            )
            .order_by(WorkRow.card_details_at.asc().nulls_first(), WorkRow.id)
            .limit(limit)
        )
        return [_work(tuple(row)) for row in rows]

    async def listing(self) -> list[Work]:
        rows = await self._session.execute(_select().order_by(WorkRow.title))
        return [_work(tuple(row)) for row in rows]

    async def of_view(self, view_id: UUID) -> Work | None:
        row = (
            await self._session.execute(
                _select()
                .join(ViewRow, ViewRow.work_id == WorkRow.id)
                .where(ViewRow.id == view_id)
            )
        ).first()
        return None if row is None else _work(tuple(row))

    async def of_played(self, played_id: UUID) -> Work | None:
        row = (
            await self._session.execute(
                _select()
                .join(PlayedRow, PlayedRow.work_id == WorkRow.id)
                .where(PlayedRow.id == played_id)
            )
        ).first()
        return None if row is None else _work(tuple(row))


def _values(work: Work) -> dict[str, object]:
    return {
        "id": work.id,
        "kind": work.kind,
        "title": work.title,
        "other_title": work.other_title,
        "year": work.year,
        "tmdb_id": work.tmdb_id,
        "imdb_id": work.imdb_id,
        "overview": work.overview,
        "poster_url": work.poster_url,
    }
