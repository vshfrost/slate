"""Кнопки скачувань у `/now`: картка, питання й видалення."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta

from application.download import replies
from application.library_refresh import refresh_or_later
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import DownloadsFolder, MediaServer
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.torrents import Downloads, DownloadTorrent, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from domain.identity.access import Action
from domain.releases.ownership import DOWNLOAD_CATEGORY

DOWNLOAD_REMOVE_JOB = "download_remove"
CONFIRM_FOR = timedelta(minutes=10)  # старе «Так» не видаляє


async def mark_files(
    viewing: Callable[[], ViewingUnitOfWork] | None,
    info_hash: str,
    *,
    kept: bool,
    path: str = "",
) -> None:
    """Файли роздачі лишились у Jellyfin без торента (`kept`) чи прибрані: від цього залежить «доступно» на борді."""
    if viewing is None:
        return
    async with viewing() as tx:
        await tx.viewing.set_files_kept(info_hash, kept, path)
        await tx.commit()


@dataclass(frozen=True, kw_only=True)
class DownloadClicks:
    downloads: Downloads
    messenger: Messenger
    clock: Clock
    queue: JobQueue
    viewing: Callable[[], ViewingUnitOfWork] | None = None
    # Чи може краща версія з листа очікування замінити файл цього скачування (hash → так чи ні).
    replaceable: Callable[[str], Awaitable[bool]] | None = None

    async def execute(self, action: Action, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        info_hash, files, until = data.get("h"), data.get("files"), data.get("until")
        page = data.get("p")  # сторінка `/now`, з якої натиснули
        if page is None:  # кнопка зі списку `/downloads`, якого вже нема
            await self._say(replies.OLD_LIST)
            return True
        if not isinstance(info_hash, str) or not info_hash or not isinstance(page, int):
            return False
        if action is not Action.ITEM and (
            type(files) is not int or files not in (0, 1)
        ):
            return False
        now = int(self.clock.now().timestamp())
        if action is Action.REMOVE_YES:
            if type(until) is not int:
                return False
            if now >= until:
                await self._say(replies.STALE)
                return True
        try:
            # Категорію перевіряємо на кожному кроці: чужий торент не чіпаємо.
            torrent = next(
                (
                    t
                    for t in await self.downloads.torrents()
                    if t.info_hash == info_hash and t.category == DOWNLOAD_CATEGORY
                ),
                None,
            )
            if torrent is None:
                await self._say(replies.GONE)
            elif action is Action.ITEM:
                await self.messenger.send(replies.item(torrent, page=page))
            elif type(files) is int and action is Action.REMOVE:
                await self.messenger.send(
                    replies.confirm(
                        torrent,
                        files=files,
                        until=now + int(CONFIRM_FOR.total_seconds()),
                        page=page,
                        replaceable=files == 0
                        and self.replaceable is not None
                        and await self.replaceable(torrent.info_hash),
                    )
                )
            elif files == 1:
                # Файли видаляє worker: лише він бачить теку скачувань.
                sent = await self.messenger.send(replies.message(replies.REMOVING))
                await self.queue.enqueue(
                    DOWNLOAD_REMOVE_JOB, {"h": info_hash, "message_id": sent.id}
                )
            else:
                await self._drop_torrent(torrent)
        except TorrentsUnavailable:
            await self._say(replies.UNAVAILABLE)
        return True

    async def _drop_torrent(self, torrent: DownloadTorrent) -> None:
        """Лише торент: файли лишаються, скачане повністю тримає тайтл «доступним» на борді."""
        await self.downloads.remove(torrent.info_hash, with_files=False)
        if torrent.progress >= 1:
            await mark_files(
                self.viewing, torrent.info_hash, kept=True, path=torrent.content_path
            )
        await self._say(replies.removed(torrent.name, files=0))

    async def _say(self, text: str) -> None:
        await self.messenger.send(replies.message(text))


@dataclass(frozen=True, kw_only=True)
class RemoveDownload:
    downloads: Downloads
    folder: DownloadsFolder | None
    messenger: Messenger
    media_server: MediaServer
    queue: JobQueue
    clock: Clock
    viewing: Callable[[], ViewingUnitOfWork] | None = None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Мітка в теці → видалення з файлами → оновлення Jellyfin. Повтор безпечний."""
        info_hash = str(payload["h"])
        # Без `message_id` задачу поставила борда: повідомлення в чат нікому слати.
        sent = (
            SentMessage(str(payload["message_id"])) if "message_id" in payload else None
        )
        try:
            torrent = next(
                (
                    t
                    for t in await self.downloads.torrents()
                    if t.info_hash == info_hash and t.category == DOWNLOAD_CATEGORY
                ),
                None,
            )
            if torrent is not None:
                # До видалення: поки файли на місці, видно, що диск примонтовано.
                if self.folder is not None:
                    await self.folder.keep_scanned()
                await self.downloads.remove(info_hash, with_files=True)
        except TorrentsUnavailable:
            await self._say(sent, replies.UNAVAILABLE)
            return
        await mark_files(self.viewing, info_hash, kept=False)  # файлів уже нема
        # Торента вже нема (повтор після збою) — оновлення однаково потрібне.
        refreshed = await refresh_or_later(self.media_server, self.queue, self.clock)
        await self._say(
            sent,
            replies.GONE
            if torrent is None
            else replies.removed(torrent.name, files=1, refreshed=refreshed),
        )

    async def _say(self, sent: SentMessage | None, text: str) -> None:
        if sent is not None:
            await self.messenger.edit(sent, MessageEdit(text=text))
