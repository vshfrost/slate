"""Чим закінчилось автододавання: стрім записано, скачування дочекалось, роздача не вдалась.

Запис листа лишається: «Шукаємо краще», доки людина не припинить стеження. Скачане стає версією лише коли
Jellyfin відповідає, файли читаються і воно досі відповідає умовам запису.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any
from uuid import UUID

from application.one_version import OneVersion
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, MediaServerUnavailable, StrmLibrary
from application.ports.messenger import Messenger
from application.ports.playback import Playback
from application.ports.remux import MediaFiles, RemuxFailed
from application.ports.torrents import (
    Downloads,
    DownloadTorrent,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.viewing import ViewingUnitOfWork
from application.ports.waitlist import Auto, AutoState, WaitEntry, WaitlistUnitOfWork
from application.waitlist import replies
from domain.waitlist.choice import Release, fits

UNREADABLE = "Скачане не читається: у файлах нема відео"
LOST = "Скачування зникло з qBittorrent"
NO_FIT = "Скачане вже не відповідає умовам запису"
WAIT_VERIFY_JOB = "wait_verify"


class Outcome(Enum):
    ACTIVE = "active"  # скачане стало версією (чи запису з листа вже нема)
    LATER = "later"  # Jellyfin мовчить: перевірити пізніше, нічого не чіпаючи
    DROPPED = "dropped"  # роздачу прибрано: вона не читається чи вже не підходить


@dataclass(frozen=True, kw_only=True)
class AutoDone:
    uow: Callable[[], WaitlistUnitOfWork]
    viewing: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    clock: Clock
    downloads: Downloads
    media_server: MediaServer
    files: MediaFiles | None  # None — теки скачувань нема
    playback: Playback | None = (
        None  # без нього «Jellyfin бачить нову версію» не перевіряється
    )
    queue: JobQueue | None = None
    library: StrmLibrary | None = None
    one_version: OneVersion | None = None
    streamer: TorrentStreamer | None = (
        None  # без нього торент замінених стрімів не прибирається
    )

    async def verify(self, payload: Mapping[str, JsonValue]) -> None:
        """Задача `wait_verify`: чи Jellyfin бачить новий стрім; так — заміна завершується, ні — стара повертається."""
        raise NotImplementedError

    async def streamed(self, payload: Mapping[str, JsonValue]) -> None:
        """Стрім записано: запис шукає краще, людині — повідомлення."""
        moved = await self._advance(payload)
        if moved is not None and moved.auto is not None:
            await self.messenger.send(replies.auto_added(moved, moved.auto))

    async def failed(
        self, payload: Mapping[str, JsonValue], reason: str, refuse: bool
    ) -> None:
        """Роздачу не додано: причина в записі; `refuse` — вона не читається, її більше не беремо."""
        if not _auto_of(payload):
            return
        async with self.uow() as tx:
            entry = await tx.waitlist.get(_entry_id(payload), for_update=True)
            if entry is None:
                return
            before = entry.auto.refused if entry.auto is not None else ()
            link = str(payload.get("link", ""))
            refused = (*before, link) if refuse and link not in before else before
            await tx.waitlist.save(
                replace(entry, auto=_state(payload, "error", refused, error=reason))
            )
            await tx.commit()

    async def lost(self, payload: Mapping[str, JsonValue]) -> None:
        """Скачування, яке чекали, зникло: запис знову вільний для нової спроби."""
        if _auto_of(payload):
            await self.failed(payload, LOST, False)

    async def activate(
        self, payload: Mapping[str, JsonValue], torrent: DownloadTorrent
    ) -> Outcome:
        """Скачування завершилось: чи стане воно версією."""
        entry = await self._waiting(payload)
        if entry is None:
            return Outcome.ACTIVE
        try:
            await self.media_server.refresh()
        except MediaServerUnavailable:
            return Outcome.LATER
        if not await self._readable(torrent):
            return await self._drop(payload, torrent, UNREADABLE, refuse=True)
        info = _auto_of(payload)
        if not fits(entry.conditions, _release(info["release"])):
            return await self._drop(payload, torrent, "", refuse=False)
        # Повідомлення після запису: повтор не пише його вдруге, бо запис уже не «додається».
        moved = await self._advance(payload)
        if moved is not None and moved.auto is not None:
            await self.messenger.send(replies.auto_added(moved, moved.auto))
        return Outcome.ACTIVE

    async def _readable(self, torrent: DownloadTorrent) -> bool:
        if self.files is None:
            return True
        try:
            return bool(await self.files.videos(torrent.content_path))
        except RemuxFailed:
            return False

    async def _drop(
        self,
        payload: Mapping[str, JsonValue],
        torrent: DownloadTorrent,
        reason: str,
        *,
        refuse: bool,
    ) -> Outcome:
        """Торент прибрано з файлами, версією він не став; Jellyfin при цьому відповідав."""
        try:
            await self.downloads.remove(torrent.info_hash, with_files=True)
        except TorrentsUnavailable:
            return Outcome.LATER
        async with self.viewing() as tx:
            await tx.viewing.retire_download(torrent.info_hash, at=self.clock.now())
            await tx.commit()
        if refuse:
            await self.failed(payload, reason, True)
        else:
            await self._reset(payload)
        return Outcome.DROPPED

    async def _reset(self, payload: Mapping[str, JsonValue]) -> None:
        """Запис знову просто чекає: умови, за якими додавали, змінились."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(_entry_id(payload), for_update=True)
            if entry is not None:
                refused = entry.auto.refused if entry.auto is not None else ()
                kept = Auto(state="waiting", refused=refused) if refused else None
                await tx.waitlist.save(replace(entry, auto=kept))
                await tx.commit()

    async def _waiting(self, payload: Mapping[str, JsonValue]) -> WaitEntry | None:
        """Запис, який чекає на це скачування; `None` — скачування не з листа, запис прибрали чи він уже інший."""
        if not _auto_of(payload):
            return None
        async with self.uow() as tx:
            entry = await tx.waitlist.get(_entry_id(payload))
        return entry if entry is not None and entry.stage == "adding" else None

    async def _advance(self, payload: Mapping[str, JsonValue]) -> WaitEntry | None:
        """Запис стає «Шукаємо краще»; значок «з листа» лишається на стіні. `None` — запису нема чи він уже такий."""
        if not _auto_of(payload):
            return None
        async with self.uow() as tx:
            entry = await tx.waitlist.get(_entry_id(payload), for_update=True)
            if entry is None or (
                entry.auto is not None and entry.auto.state == "better"
            ):
                return None
            refused = entry.auto.refused if entry.auto is not None else ()
            moved = replace(entry, auto=_state(payload, "better", refused))
            await tx.waitlist.mark_added(entry)
            await tx.waitlist.save(moved)
            await tx.commit()
        return moved


def _entry_id(payload: Mapping[str, JsonValue]) -> UUID:
    return UUID(hex=str(payload["wait_id"]))


def _auto_of(payload: Mapping[str, JsonValue]) -> dict[str, Any]:
    """Дані автододавання з задачі; порожньо — задача не автоматична."""
    info = payload.get("auto")
    return dict(info) if isinstance(info, dict) else {}


def _state(
    payload: Mapping[str, JsonValue],
    state: AutoState,
    refused: tuple[str, ...],
    *,
    error: str = "",
) -> Auto:
    info = _auto_of(payload)
    return Auto(
        state=state,
        method=info["method"],
        quality=info["quality"],
        others=int(info["others"]),
        error=error,
        refused=refused,
    )


def _release(data: Mapping[str, Any]) -> Release:
    return Release(
        resolution=data["resolution"],
        range=data["range"],
        source=data["source"],
        languages=tuple(data["languages"]),
    )
