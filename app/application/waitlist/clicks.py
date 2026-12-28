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
from domain.shared.errors import Conflict, NotFound


@dataclass(frozen=True, slots=True)
class Origin:
    """Звідки замовлення: з борди (`channel`) чи автододавання (`auto` — дані для задачі, `key` не дає поставити її двічі)."""

    channel: Channel | None = None
    auto: Mapping[str, JsonValue] | None = None
    key: str = ""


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
        if action in (Action.WAIT_FOLLOW, Action.WAIT_STOP):
            await self._added(action, entry_id)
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
            try:
                await self.order(action, entry, number, user_id)
            except Conflict as busy:
                await self.messenger.send(replies.message(str(busy)))
        else:
            return False
        return True

    async def _added(self, action: Action, entry_id: UUID) -> None:
        """Відповідь на «додано»: «Стежити далі» нічого не міняє, «Припинити стеження» прибирає запис, а додана роздача лишається."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None:
            await self.messenger.send(replies.message(replies.STALE))
        elif action is Action.WAIT_STOP:
            await self.listing.remove(entry.id)
        else:
            await self.messenger.send(replies.keeping(entry))

    async def order(
        self,
        action: Action,
        entry: WaitEntry,
        number: int,
        user_id: UserId,
        origin: Origin | None = None,
    ) -> None:
        """Ті самі задачі, що й з номера пошуку; запис прибере задача, коли вдасться.

        `origin.auto` — дані автододавання: запис тоді не прибирається. Поки роздачу додають само, ручне замовлення не стартує.
        """
        origin = origin or Origin()
        if entry.offer is None:
            raise NotFound(replies.STALE)
        if origin.auto is None and await self._adding(entry.id):
            raise Conflict(replies.BUSY)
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
            channel=origin.channel,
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
            "link": row.link,
        }
        if origin.auto is not None:
            payload["auto"] = dict(origin.auto)
        if origin.channel is not None:
            payload["channel"] = origin.channel.value
        await self.queue.enqueue(
            STREAM_JOB if stream else DOWNLOAD_JOB,
            payload,
            unique_key=origin.key or None,
        )

    async def _adding(self, entry_id: UUID) -> bool:
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        return entry is not None and entry.stage == "adding"


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
