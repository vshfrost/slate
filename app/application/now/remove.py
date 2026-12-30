"""Картка стріму, «🗑 Прибрати» й питання в чаті; прибирання — задачею воркера (теку `.strm` має лише він)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta

from application.library_refresh import refresh_or_later
from application.now import replies, view
from application.now.show import NowList
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import (
    LibraryUnavailable,
    MediaServer,
    StrmLibrary,
)
from application.ports.messenger import Messenger, SentMessage
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from domain.identity.access import Action
from domain.releases.ownership import CHECK_TITLE

STREAM_REMOVE_JOB = "stream_remove"
CONFIRM_FOR = timedelta(minutes=10)  # старе «Так» не прибирає


@dataclass(frozen=True, kw_only=True)
class NowClicks:
    streamer: TorrentStreamer
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    listing: NowList

    async def execute(self, action: Action, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        if data.get("v") != view.VIEW:  # кнопка `/now` старого вигляду
            await self.messenger.send(view.message(view.STALE_BUTTON))
            return True
        page = data.get("p", 1)
        if action is Action.NOW:
            await self.listing.show(page if type(page) is int else 1)
            return True
        info_hash = data.get("h")
        if not isinstance(info_hash, str) or not info_hash or type(page) is not int:
            return False
        if action is Action.STREAM_CARD:
            await self._open(info_hash, page=page)
            return True
        now = int(self.clock.now().timestamp())
        if action is Action.DROP:
            await self._ask(
                info_hash, until=now + int(CONFIRM_FOR.total_seconds()), page=page
            )
            return True
        return await self._confirmed(info_hash, data.get("until"), now=now)

    async def _confirmed(self, info_hash: str, until: object, *, now: int) -> bool:
        """«Так»: ставить прибирання, якщо питання не застаріло."""
        if type(until) is not int:
            return False
        if now >= until:
            await self.messenger.send(view.message(replies.STALE))
            return True
        sent = await self.messenger.send(view.message(replies.REMOVING))
        await self.queue.enqueue(
            STREAM_REMOVE_JOB, {"h": info_hash, "message_id": sent.id}
        )
        return True

    async def _title(self, info_hash: str) -> str | None:
        """Назва стріму; `None` — його вже нема чи TorrServer не відповів (людині сказано)."""
        try:
            title = (await self.streamer.listed()).get(info_hash)
        except TorrentsUnavailable:
            await self.messenger.send(view.message(replies.UNAVAILABLE))
            return None
        if title is None or title == CHECK_TITLE:
            await self.messenger.send(view.message(replies.GONE))
            return None
        return title or info_hash

    async def _open(self, info_hash: str, *, page: int) -> None:
        title = await self._title(info_hash)
        if title is not None:
            await self.messenger.send(replies.stream_card(info_hash, title, page=page))

    async def _ask(self, info_hash: str, *, until: int, page: int) -> None:
        title = await self._title(info_hash)
        if title is not None:
            await self.messenger.send(
                replies.confirm(info_hash, title, until=until, page=page)
            )


@dataclass(frozen=True, kw_only=True)
class RemoveStream:
    streamer: TorrentStreamer
    library: StrmLibrary | None  # None — теку `.strm` не задано
    messenger: Messenger
    media_server: MediaServer
    queue: JobQueue
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Спершу `.strm`, потім торент: без доступу до теки торент лишається. Повтор безпечний."""
        info_hash = str(payload["h"])
        # Без `message_id` задачу поставила борда: повідомлення в чат нікому слати.
        sent = (
            SentMessage(str(payload["message_id"])) if "message_id" in payload else None
        )
        if self.library is None:
            await self._say(sent, replies.NOT_CONFIGURED)
            return
        try:
            # Спершу список: без TorrServer нічого не чіпаємо.
            title = (await self.streamer.listed()).get(info_hash)
        except TorrentsUnavailable:
            await self._say(sent, replies.UNAVAILABLE)
            return
        if title == CHECK_TITLE:
            title = None
        try:
            files = await self.library.remove(info_hash)
        except LibraryUnavailable as error:
            await self._say(sent, replies.failed(str(error)))
            return
        torrent_left = False
        if title is not None:
            try:
                await self.streamer.remove(info_hash)
            except TorrentsUnavailable:
                torrent_left = True
        if title is None and not files:
            await self._say(sent, replies.GONE)
            return
        refreshed = await refresh_or_later(self.media_server, self.queue, self.clock)
        await self._say(
            sent,
            replies.removed(
                title or info_hash, refreshed=refreshed, torrent_left=torrent_left
            ),
        )

    async def _say(self, sent: SentMessage | None, text: str) -> None:
        if sent is not None:
            await self.messenger.edit(sent, view.edit(text))
