"""Текст із чату → «шукаю…» і задача пошуку в черзі."""

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.media import CatalogUnavailable, TitleCatalog, TitleMatch
from application.ports.messenger import Messenger
from application.search import replies
from application.search.payload import match_to_json
from domain.identity.ids import UserId
from domain.search.releases import other_language, split_year

SEARCH_JOB = "search"
MAX_QUERY = 200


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

    async def execute(self, text: str, user_id: UserId) -> None:
        query = " ".join(text.split())[:MAX_QUERY]
        title, year = split_year(query, self._clock.now().year)
        match: TitleMatch | None = None
        lookup_failed = False
        # Постер треба вже зараз: текстове повідомлення каналу не стане фото після правки.
        try:
            match = await self._catalog.find(title, year, other_language(title))
        except CatalogUnavailable:
            lookup_failed = True
        sent = await self._messenger.send(
            replies.searching(query, None if match is None else match.poster)
        )
        await self._queue.enqueue(
            SEARCH_JOB,
            {
                "search_id": self._ids.new().hex,
                "query": query,
                "message_id": sent.id,
                "match": match_to_json(match),
                "lookup_failed": lookup_failed,
                "user_id": str(user_id),
            },
        )
