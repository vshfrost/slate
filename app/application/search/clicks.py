"""Кнопки під результатом пошуку."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import TypeGuard
from uuid import UUID

from application.download.add import DOWNLOAD_JOB
from application.one_version import OneVersion
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    Subject,
    SubjectKind,
)
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from application.search import replies
from application.search.owned import OwnedLookup
from application.stream import replies as stream_replies
from application.stream.run import STREAM_JOB
from application.waitlist.add import AddToWaitlist
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId

LOAD_SECONDS = 5.0  # відповідь на номер одразу: .torrent чекаємо недовго
# «Інші варіанти» з її сторінками й питання про номер лишилися лише в старих повідомленнях.
_GONE = frozenset({Action.PAGE, Action.PICK})


@dataclass(frozen=True, kw_only=True)
class SearchClicks:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    clock: Clock
    queue: JobQueue
    owned: OwnedLookup
    streamer: TorrentStreamer
    ids: IdGenerator
    waiting: AddToWaitlist
    replacing: OneVersion | None = None  # без нього про заміну скачаного не питають

    async def execute(
        self,
        action: Action,
        data: Mapping[str, object],
        user_id: UserId,
        channel: Channel | None = None,
    ) -> bool:
        """`False` — дані кнопки хибні."""
        if action in (Action.WAIT_ADD, Action.WAIT_NONE):
            return await self.waiting.answer(action, data, user_id)
        if action in _GONE:
            return False
        search_id = _uuid_of(data.get("search"))
        number = data.get("n")
        if search_id is None or (action is not Action.WAIT and not _positive(number)):
            return False
        record = await self._fresh(search_id)
        if record is None:
            await self.messenger.send(replies.search_expired())
        elif action is Action.WAIT:
            await self.waiting.execute(record, user_id)
        elif _positive(number) and number <= len(record.rows):
            await self._release(action, record, number, user_id, channel)
        else:
            return False
        return True

    async def _release(
        self,
        action: Action,
        record: SearchRecord,
        number: int,
        user_id: UserId,
        channel: Channel | None,
    ) -> None:
        """Номер роздачі: стрім чи скачування одразу; стрім поверх скачаного — після «Так»."""
        row = await self._with_owned(record.rows[number - 1])
        if row.owned:
            await self.messenger.send(replies.already_have(row))
        elif action is Action.STREAM and (titles := await self.replaced(record, row)):
            await self.messenger.send(
                stream_replies.replace_question(
                    titles, search=record.id.hex, number=number
                )
            )
        else:
            stream = Action.STREAM if action is Action.STREAM_YES else action
            await self._start(stream, record, number, user_id, channel)

    async def replaced(self, record: SearchRecord, row: SearchRow) -> list[str]:
        """Скачані версії, які видалить стрім цієї роздачі; порожньо — питати нічого."""
        if self.replacing is None:
            return []
        return await self.replacing.would_replace(record.match, row.title)

    async def add(
        self,
        action: Action,
        record: SearchRecord,
        number: int,
        user_id: UserId,
        channel: Channel | None,
    ) -> str:
        """Номер роздачі з борди: стрім чи скачування. Роздача вже є — її позначка й нічого не ставиться.

        Порожній рядок — задачу поставлено.
        """
        row = await self._with_owned(record.rows[number - 1])
        if row.owned:
            return row.owned
        await self._start(action, record, number, user_id, channel)
        return ""

    async def _start(
        self,
        action: Action,
        record: SearchRecord,
        number: int,
        user_id: UserId,
        channel: Channel | None,
    ) -> None:
        stream = action is Action.STREAM
        adding = stream_replies.adding if stream else replies.downloading
        # Номер у видачі міг зсунутися, тож відповідь називає якість роздачі, а не номер.
        sent = await self.messenger.send(
            replace(
                adding(number),
                title=replies.screen_text(record.rows[number - 1]),
                subject=Subject(SubjectKind.SEARCH, record.id.hex),
            )
        )
        job = STREAM_JOB if stream else DOWNLOAD_JOB
        # Ключ — на хвилину: подвійне натискання додає один раз, а повтор після відмови можливий.
        minute = int(self.clock.now().timestamp()) // 60
        payload: dict[str, JsonValue] = {
            "search_id": record.id.hex,
            "number": number,
            "message_id": sent.id,
            "view_id": self.ids.new().hex,
            "user_id": str(user_id),
        }
        if channel is not None:
            payload["channel"] = channel.value
        queued = await self.queue.enqueue(
            job,
            payload,
            unique_key=f"{job}:{record.id.hex}:{number}:{minute}",
        )
        if queued is None:
            await self.messenger.edit(
                sent, MessageEdit(text=replies.already_adding(number).text)
            )

    async def _with_owned(self, row: SearchRow) -> SearchRow:
        """Свіжа позначка «вже є»; hash, якого не дав індексатор, читаємо з .torrent."""
        info_hash = row.info_hash
        if not info_hash:
            try:
                source = await self.streamer.load(row.link, LOAD_SECONDS)
                info_hash = source.info_hash
            except TorrentsUnavailable:
                return row
        owned = await self.owned.snapshot()
        return replace(row, info_hash=info_hash, owned=owned.label(info_hash))

    async def _fresh(self, search_id: UUID) -> SearchRecord | None:
        async with self.uow() as tx:
            record = await tx.searches.get(search_id)
        if record is None or self.clock.now() - record.created_at >= SEARCH_TTL:
            return None
        return record


def _positive(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
