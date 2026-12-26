"""Хід пошуку: окреме повідомлення, яке правиться, поки нема результату чи помилки."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork

SEARCH_PROGRESS_JOB = "search_progress"


@dataclass(frozen=True, kw_only=True)
class SearchProgress:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
