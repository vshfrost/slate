"""Кнопки листа очікування: «прибрати» і відповіді на повідомлення про роздачу."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from uuid import UUID

from application.download.add import DOWNLOAD_JOB
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import TitleMatch
from application.ports.messenger import Messenger, Subject, SubjectKind
from application.ports.searches import SearchRecord, SearchUnitOfWork
from application.ports.waitlist import WaitEntry, WaitlistUnitOfWork
from application.search import replies as search_replies
from application.stream import replies as stream_replies
from application.stream.run import STREAM_JOB
from application.waitlist import replies
from application.waitlist.show import WaitList
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.shared.errors import NotFound


@dataclass(frozen=True, kw_only=True)
class WaitClicks:
    uow: Callable[[], WaitlistUnitOfWork]
    searches: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    ids: IdGenerator
    listing: WaitList

    async def execute(
        self, action: Action, data: Mapping[str, object], user_id: UserId
    ) -> bool:
        """`False` — дані кнопки хибні."""
        entry_id = _uuid_of(data.get("w"))
        if entry_id is None:
            return False
        if action is Action.UNWAIT:
            await self.listing.remove(entry_id)
            return True
        offer_id, number = _uuid_of(data.get("o")), data.get("n", 1)
        if offer_id is None or type(number) is not int or number < 1:
            return False
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None or entry.offer is None or entry.offer.id != offer_id:
            await self.messenger.send(replies.message(replies.STALE))
        elif action is Action.WAIT_KEEP:
            await self.listing.keep(entry.id)
            await self.messenger.send(replies.keeping(entry))
        elif number <= len(entry.offer.rows):
            await self.order(action, entry, number, user_id)
        else:
            return False
        return True

    async def order(
        self,
        action: Action,
        entry: WaitEntry,
        number: int,
        user_id: UserId,
        *,
        channel: Channel | None = None,
    ) -> None:
        """Ті самі задачі, що й з номера пошуку; запис прибере задача, коли вдасться."""
        if entry.offer is None:
            raise NotFound(replies.STALE)
        row = entry.offer.rows[number - 1]
        stream = action is Action.WAIT_STREAM
        adding = stream_replies.adding if stream else search_replies.downloading
        # Збій задачі стає сповіщенням, яке веде на картку знайденого.
        subject = Subject(SubjectKind.WAITLIST, entry.id.hex)
        sent = await self.messenger.send(replace(adding(number), subject=subject))
        # Задачі SL-9 і SL-10 беруть роздачу з результату пошуку, а він живе 24 год:
        # на кожне натискання кладемо свіжий з одним рядком пропозиції.
        record = SearchRecord(
            id=self.ids.new(),
            query=entry.name,
            created_at=self.clock.now(),
            message_id=sent.id,
            rows=(row,),
            match=TitleMatch(tmdb_id=entry.tmdb_id, kind=entry.kind, title=entry.name),
            user_id=user_id,
            channel=channel,
        )
        async with self.searches() as tx:
            await tx.searches.save(record)
            await tx.commit()
        payload: dict[str, JsonValue] = {
            "search_id": record.id.hex,
            "number": 1,
            "message_id": sent.id,
            "view_id": self.ids.new().hex,
            "user_id": str(user_id),
            "wait_id": entry.id.hex,
        }
        if channel is not None:
            payload["channel"] = channel.value
        await self.queue.enqueue(STREAM_JOB if stream else DOWNLOAD_JOB, payload)


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
