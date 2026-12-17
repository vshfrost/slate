"""Текст із чату → підтвердження і задача пошуку в черзі."""

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.media import TitleCatalog
from application.ports.messenger import Messenger
from application.search import replies
from domain.identity.ids import UserId

SEARCH_JOB = "search"
MAX_QUERY = 200


class StartSearch:
    def __init__(
        self,
        *,
        catalog: TitleCatalog | None = None,  # не потрібен: TMDB питає задача
        messenger: Messenger,
        queue: JobQueue,
        ids: IdGenerator,
        clock: Clock,
    ) -> None:
        self._messenger = messenger
        self._queue = queue
        self._ids = ids
        self._clock = clock

    async def execute(self, text: str, user_id: UserId) -> None:
        query = " ".join(text.split())[:MAX_QUERY]
        await self._messenger.send(replies.accepted(query))
        await self._queue.enqueue(
            SEARCH_JOB,
            {
                "search_id": self._ids.new().hex,
                "query": query,
                "user_id": str(user_id),
            },
        )
