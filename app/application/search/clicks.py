"""Кнопки під результатом пошуку."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import TypeGuard
from uuid import UUID

from application.download.add import DOWNLOAD_JOB
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    SentMessage,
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
        search_id = _uuid_of(data.get("search"))
        number = data.get("page" if action is Action.PAGE else "n")
        if search_id is None or (action is not Action.WAIT and not _positive(number)):
            return False
        record = await self._fresh(search_id)
        if record is None:
            await self.messenger.send(replies.search_expired())
        elif action is Action.WAIT:
            await self.waiting.execute(record, user_id)
        elif action is Action.PAGE and _positive(number):
            await self._show(record, min(number, replies.page_count(record)))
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
        """Номер роздачі: стрім чи скачування одразу; без поради рядка — спершу питання."""
        row = await self._with_owned(record.rows[number - 1])
        if action is Action.PICK:
            await self.messenger.send(replies.question(record, number, row))
        elif row.owned:
            await self.messenger.send(replies.already_have(number, row))
        else:
            await self._start(action, record, number, user_id, channel)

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
        sent = await self.messenger.send(
            replace(adding(number), subject=Subject(SubjectKind.SEARCH, record.id.hex))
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

    async def _show(self, record: SearchRecord, page: int) -> None:
        async with self.uow() as tx:
            fresh = await tx.searches.get(record.id, for_update=True)
            if fresh is not None:
                record = replace(fresh, page=page)
                await tx.searches.save(record)
                await tx.commit()
        text, buttons = replies.results(record, page)
        await self.messenger.edit(
            SentMessage(record.message_id),
            MessageEdit(text=text, buttons=buttons, local=True),
        )


def _positive(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
