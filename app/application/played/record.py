"""Подія Jellyfin «додивились до кінця» → запис у спільну історію переглянутого."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from application.ports.ids import IdGenerator
from application.ports.played import PlayedUnitOfWork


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
    uow: Callable[[], PlayedUnitOfWork]
    ids: IdGenerator

    async def execute(self, event: PlaybackEvent) -> None:
        raise NotImplementedError
