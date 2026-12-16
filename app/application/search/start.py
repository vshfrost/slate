"""Текст із чату → «шукаю…» і задача пошуку в черзі."""

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.media import TitleCatalog
from application.ports.messenger import Messenger

SEARCH_JOB = "search"


class StartSearch:
    def __init__(
        self,
        *,
        catalog: TitleCatalog,
        messenger: Messenger,
        queue: JobQueue,
        ids: IdGenerator,
        clock: Clock,
    ) -> None:
        self._catalog = catalog
        self._messenger = messenger
        self._queue = queue
        self._ids = ids
        self._clock = clock

    async def execute(self, text: str) -> None:
        return None
