"""Текст із чату → підтвердження і задача пошуку в черзі."""

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import Messenger
from application.search import replies
from application.search.progress import Tick, schedule
from application.search.selection import Selection
from domain.identity.channel import Channel
from domain.identity.ids import UserId

SEARCH_JOB = "search"
MAX_QUERY = 200


class StartSearch:
    def __init__(
        self,
        *,
        messenger: Messenger,
        queue: JobQueue,
        ids: IdGenerator,
        clock: Clock,
    ) -> None:
        self._messenger = messenger
        self._queue = queue
        self._ids = ids
        self._clock = clock

    async def execute(
        self,
        text: str,
        user_id: UserId,
        channel: Channel | None = None,
        selection: Selection | None = None,
    ) -> None:
        query = " ".join(text.split())[:MAX_QUERY]
        search_id = self._ids.new().hex
        await self._messenger.send(replies.accepted(query, search_id))
        payload: dict[str, JsonValue] = {
            "search_id": search_id,
            "query": query,
            "user_id": str(user_id),
        }
        if channel is not None:
            payload["channel"] = channel.value
        await self._queue.enqueue(SEARCH_JOB, payload)
        # Через 10 с без результату приходить повідомлення про хід пошуку.
        await schedule(
            self._queue, self._clock, Tick(search_id, query, channel, "", "", 0)
        )
