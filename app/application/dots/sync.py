"""Крапка «нове» на постері в Jellyfin: ставиться й знімається за тим самим правилом, що на борді."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.board.wall import BuildWall
from application.ports.clock import Clock
from application.ports.dots import DotsUnitOfWork, PosterDot, PosterImages
from application.ports.job_queue import JsonValue
from application.ports.playback import Playback

DOTS_JOB = "poster_dots"


@dataclass(frozen=True, kw_only=True)
class SyncPosterDots:
    uow: Callable[[], DotsUnitOfWork]
    wall: BuildWall
    playback: Playback
    images: PosterImages
    drawer: PosterDot
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
