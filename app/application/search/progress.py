"""Хід пошуку в повідомленні «Зрозумів, шукаю …»: задача оновлює його, поки нема результату."""

from collections.abc import Callable, Mapping

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork

SEARCH_PROGRESS_JOB = "search_progress"


class SearchProgress:
    def __init__(
        self,
        *,
        uow: Callable[[], SearchUnitOfWork],
        messenger: Messenger,
        queue: JobQueue,
        clock: Clock,
    ) -> None:
        self.uow = uow
        self.messenger = messenger
        self.queue = queue
        self.clock = clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
