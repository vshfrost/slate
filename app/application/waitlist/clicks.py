"""Кнопки листа очікування: «прибрати» і відповіді на повідомлення про роздачу."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from application.chat.broadcast import EVENT_ARG
from application.chat.origin import current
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
from application.waitlist.closing import Closing
from application.waitlist.now import NO_ENTRY, CheckWaitNow
from application.waitlist.show import WaitList
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.shared.errors import Conflict, NotFound

NO_ROW = "Такої роздачі нема"
NO_OFFER = "Пропозиція застаріла: знайдене змінилось"
OFFERED = frozenset({Action.WAIT_KEEP, Action.WAIT_STREAM, Action.WAIT_DOWNLOAD})
_PLACES: dict[Channel | None, str] = {
    Channel.BOARD: "на борді",
    Channel.TELEGRAM: "у Telegram",
}


@dataclass(frozen=True, slots=True)
class Press:
    """Натискання кнопки сповіщення: яка дія, для якого запису й пропозиції, звідки і з якої події."""

    action: Action
    entry_id: UUID
    user_id: UserId
    channel: Channel | None
    offer_id: UUID | None = None
    number: int = 1
    event_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Decided:
    """Чим скінчилось натискання: виконано, вже закрито, пропозиція застаріла; `text` — що вирішено."""

    status: Literal["done", "resolved", "stale"]
    text: str
    entry: WaitEntry | None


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
    closing: Closing | None = None  # без нього питання сповіщень не закриваються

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
        if action is Action.WAIT_CONDITIONS:
            await self.messenger.send(replies.message(replies.CONDITIONS))
            return True
        press = await self._pressed(action, entry_id, data, user_id)
        if press is None:
            return False
        try:
            decided = await self.decide(press)
        except Conflict as busy:
            await self.messenger.send(replies.message(str(busy)))
            return True
        await self._tell(action, decided)
        return True

    async def _pressed(
        self,
        action: Action,
        entry_id: UUID,
        data: Mapping[str, object],
        user_id: UserId,
    ) -> Press | None:
        """Натискання з даних кнопки; `None` — дані хибні."""
        offer_id, number = _uuid_of(data.get("o")), data.get("n", 1)
        if action in OFFERED:
            if offer_id is None or type(number) is not int or number < 1:
                return None
            if await self._beyond(entry_id, offer_id, action, number):
                return None
        return Press(
            action,
            entry_id,
            user_id,
            channel=current(),
            offer_id=offer_id,
            number=number if type(number) is int else 1,
            event_id=_uuid_of(data.get(EVENT_ARG)),
        )

    async def decide(
        self, press: Press, perform: Callable[[], Awaitable[None]] | None = None
    ) -> Decided:
        """Відповідь на питання сповіщення, однакова для кожного каналу.

        Пропозиція, що не остання, застаріла, і нічого не додає. Питання, яке вже закрив інший канал чи попереднє натискання,
        відповідає, що вирішено. Інакше його закрито за собою, виконано дію, а текст події показує рішення.
        `perform` — як виконати дію в цьому каналі; без нього — як у Telegram.
        """
        action, event_id = press.action, press.event_id
        entry = await self._entry(press.entry_id)
        if entry is None or (
            action in OFFERED
            and (entry.offer is None or entry.offer.id != press.offer_id)
        ):
            known = await self._claim(event_id, replies.STALE_LINE)
            if known is not None:
                return Decided("resolved", known, entry)
            await self._announce(event_id, replies.STALE_LINE)
            return Decided("stale", replies.STALE, entry)
        line = _line(action, press.channel)
        known = await self._claim(event_id, line)
        if known is not None:
            return Decided("resolved", known, entry)
        try:
            if perform is None:
                await self._perform(press, entry)
            else:
                await perform()
        except BaseException:
            if event_id is not None and self.closing is not None:
                await self.closing.release(event_id)
            raise
        await self._announce(event_id, line)
        return Decided("done", line, entry)

    async def _tell(self, action: Action, decided: Decided) -> None:
        """Відповідь у чаті: як і раніше для кнопок листа, а закрите й застаріле — коротко."""
        entry = decided.entry
        if decided.status == "resolved":
            await self.messenger.send(replies.decided(decided.text))
        elif decided.status == "stale" or entry is None:
            await self.messenger.send(replies.message(replies.STALE))
        elif action in (Action.WAIT_KEEP, Action.WAIT_FOLLOW):
            await self.messenger.send(replies.keeping(entry))
        elif action is Action.WAIT_STOP:
            await self.messenger.send(replies.removed(entry))
        elif action is Action.WAIT_RETRY:
            await self.messenger.send(replies.retrying(entry))

    async def _beyond(
        self, entry_id: UUID, offer_id: UUID, action: Action, number: int
    ) -> bool:
        """Номер більший за кількість роздач найновішої пропозиції: дані кнопки хибні."""
        entry = await self._entry(entry_id)
        if entry is None or entry.offer is None or entry.offer.id != offer_id:
            return False
        return action is not Action.WAIT_KEEP and number > len(entry.offer.rows)

    async def _perform(self, press: Press, entry: WaitEntry) -> None:
        action = press.action
        if action is Action.WAIT_KEEP:
            await self.listing.keep(entry.id)
        elif action is Action.WAIT_STOP:
            async with self.uow() as tx:
                await tx.waitlist.remove(entry.id)
                await tx.commit()
        elif action is Action.WAIT_RETRY:
            await CheckWaitNow(
                uow=self.uow, queue=self.queue, clock=self.clock
            ).execute(entry.id)
        elif action in (Action.WAIT_STREAM, Action.WAIT_DOWNLOAD):
            await self.order(
                action, entry, press.number, press.user_id, Origin(press.channel)
            )

    async def _entry(self, entry_id: UUID) -> WaitEntry | None:
        async with self.uow() as tx:
            return await tx.waitlist.get(entry_id)

    async def _claim(self, event_id: UUID | None, line: str) -> str | None:
        if event_id is None or self.closing is None:
            return None
        return await self.closing.claim(event_id, line)

    async def _announce(self, event_id: UUID | None, line: str) -> None:
        if event_id is not None and self.closing is not None:
            await self.closing.announce(event_id, line)

    async def order_listed(
        self,
        entry_id: UUID,
        number: int,
        action: Action,
        user_id: UserId,
        channel: Channel,
    ) -> None:
        """Роздача зі знайденого на борді: ті самі задачі, що й кнопки Telegram.

        Картка показує повну видачу пошуку: номер — місце роздачі в ній. Старша пропозиція — лише кнопки Telegram.
        """
        entry = await self._entry(entry_id)
        if entry is None:
            raise NotFound(NO_ENTRY)
        if entry.offer is None:
            raise Conflict(NO_OFFER)
        record = entry.offer.record
        rows = entry.offer.rows if record is None else record.rows
        if not 1 <= number <= len(rows):
            raise NotFound(NO_ROW)
        chosen = replace(entry, offer=replace(entry.offer, rows=rows))
        await self.order(action, chosen, number, user_id, Origin(channel))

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


def _line(action: Action, channel: Channel | None) -> str:
    """Що вирішено, і де: «Ще чекаємо (на борді)»."""
    what = {
        Action.WAIT_KEEP: "Ще чекаємо",
        Action.WAIT_FOLLOW: "Стежимо далі",
        Action.WAIT_STOP: "Стеження припинено",
        Action.WAIT_RETRY: "Повторюємо додавання",
        Action.WAIT_STREAM: "Додаємо ▶️ стрім",
        Action.WAIT_DOWNLOAD: "Додаємо ⬇️ скачування",
    }[action]
    where = _PLACES.get(channel)
    return what if where is None else f"{what} ({where})"


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
