"""Подія Jellyfin «додивились до кінця» → запис у спільну історію переглянутого."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from application.ports.ids import IdGenerator
from application.ports.played import Play, Played, WatchedUnitOfWork
from application.ports.viewing import PlayedVersion
from domain.shared.errors import InvalidValue
from domain.viewing.authorship import matching_addition

STOPPED = "PlaybackStop"


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaybackEvent:
    """Поля вебхука Jellyfin; чого подія не принесла — порожнє."""

    notification_type: str
    item_type: str = ""
    played_to_completion: bool = False
    name: str = ""
    year: int | None = None
    series_name: str = ""
    season: int | None = None
    episode: int | None = None
    at: datetime | None = None


@dataclass(frozen=True, kw_only=True)
class RecordPlayback:
    uow: Callable[[], WatchedUnitOfWork]
    ids: IdGenerator

    async def execute(self, event: PlaybackEvent) -> None:
        """Записує лише додивлене до кінця. Решта подій — мовчки ігнорується; неповна подія → `InvalidValue`."""
        if event.notification_type != STOPPED or not event.played_to_completion:
            return
        match event.item_type:
            case "Movie":
                await self._movie(event)
            case "Episode":
                await self._episode(event)

    async def _movie(self, event: PlaybackEvent) -> None:
        title = _required(event.name, "Name")
        at = _required_time(event)
        key = f"movie|{title}|{event.year or ''}|{at.isoformat()}"
        async with self.uow() as tx:
            if await tx.played.find(key) is None:
                added = matching_addition(
                    await tx.viewing.additions(until=at),
                    title=title,
                    year=event.year,
                    season=None,
                )
                work_id = None if added is None else added.work_id
                played = Played(
                    id=self.ids.new(),
                    key=key,
                    kind="movie",
                    title=title,
                    year=event.year,
                    season=None,
                    last_episode=None,
                    played_at=at,
                    added_by=None if added is None else added.user_id,
                    work_id=work_id,
                )
                await tx.played.add(played)
                await self._add_play(tx, played, episode=None, work_id=work_id, at=at)
                await tx.commit()

    async def _episode(self, event: PlaybackEvent) -> None:
        series = _required(event.series_name, "SeriesName")
        if event.season is None:
            raise InvalidValue("SeasonNumber", "Немає номера сезону")
        if event.episode is None:
            raise InvalidValue("EpisodeNumber", "Немає номера серії")
        at = _required_time(event)
        key = f"season|{series}|{event.season}"
        async with self.uow() as tx:
            found = await tx.played.find(key)
            added = matching_addition(
                await tx.viewing.additions(until=at),
                title=series,
                year=event.year,
                season=event.season,
            )
            added_by = None if added is None else added.user_id
            work_id = None if added is None else added.work_id
            if found is not None and await tx.played.has_play(
                found.id, episode=event.episode, at=at
            ):
                return  # повтор тієї самої події
            if found is None:
                found = Played(
                    id=self.ids.new(),
                    key=key,
                    kind="season",
                    title=series,
                    year=None,
                    season=event.season,
                    last_episode=event.episode,
                    played_at=at,
                    added_by=added_by,
                    work_id=work_id,
                )
                await tx.played.add(found)
            elif at > found.played_at:
                # Запізніла давніша подія запис сезону не відкочує, але її перегляд лишається в історії.
                found = replace(
                    found,
                    last_episode=event.episode,
                    played_at=at,
                    added_by=added_by,
                    work_id=work_id or found.work_id,
                )
                await tx.played.update(found)
            await self._add_play(
                tx,
                found,
                episode=event.episode,
                work_id=work_id or found.work_id,
                at=at,
            )
            await tx.commit()

    async def _add_play(
        self,
        tx: WatchedUnitOfWork,
        played: Played,
        *,
        episode: int | None,
        work_id: UUID | None,
        at: datetime,
    ) -> None:
        """Перегляд лишається за роздачею, активною в мить перегляду; не визначити — версія невідома."""
        version: PlayedVersion | None = None
        if work_id is not None:
            version = await tx.viewing.version_at(
                work_id=work_id, season=played.season, at=at
            )
        await tx.played.add_play(
            Play(
                id=self.ids.new(),
                played_id=played.id,
                episode=episode,
                played_at=at,
                version=version,
            )
        )


def _required(value: str, field: str) -> str:
    if not value.strip():
        raise InvalidValue(field, f"Немає поля {field}")
    return value.strip()


def _required_time(event: PlaybackEvent) -> datetime:
    if event.at is None:
        raise InvalidValue("UtcTimestamp", "Немає часу події")
    return event.at
