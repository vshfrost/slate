"""Чим закінчилось автододавання: стрім записано, скачування дочекалось, роздача не вдалась.

Запис листа лишається: «Шукаємо краще», доки людина не припинить стеження. Скачане стає версією лише коли
Jellyfin відповідає, файли читаються і воно досі відповідає умовам запису.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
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
from application.stream.cleanup import StreamCleanup
from application.stream.jobs import STREAM_CLEANUP_JOB
from application.waitlist import replies
from domain.waitlist.choice import Release, fits

NOT_SEEN = "Jellyfin не бачить нову версію"
NO_ANSWER = "Jellyfin не відповідає: нову версію не перевірено"
VERIFY_EVERY = timedelta(minutes=1)
VERIFY_STEPS = 30  # спроб перевірити стрім, далі заміна скасовується
SEEN_STEPS = 60  # так само для скачаного
CLEANUP_RETRY = timedelta(minutes=1)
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
        """Задача `wait_verify`: чи Jellyfin бачить новий стрім; так — заміна завершується, ні — стара повертається.

        Повтор безпечний на кожному кроці: завершення й повернення довіряють лише стану запису й бази.
        """
        step = int(str(payload.get("step", 0)))
        entry = await self._entry(payload)
        if entry is not None and entry.stage not in ("adding", "better"):
            return  # заміну вже скасовано чи запис став іншим
        if entry is None or entry.stage == "better":
            await self._finish_stream(payload)
            return
        seen = await self._seen(str(payload["info_hash"]))
        if seen:
            await self._finish_stream(payload)
        elif step + 1 < VERIFY_STEPS:
            await self._ask(payload, step + 1)
        else:
            await self._rollback(
                payload, entry, NOT_SEEN if seen is False else NO_ANSWER
            )

    async def streamed(self, payload: Mapping[str, JsonValue]) -> None:
        """Стрім записано: запис шукає краще, людині — повідомлення. Заміну спершу перевіряє Jellyfin."""
        if _auto_of(payload).get("replaces"):
            await self._ask(payload, 0)
            return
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
            told = entry.auto.no_space if entry.auto is not None else ""
            await tx.waitlist.save(
                replace(
                    entry,
                    auto=_state(payload, "error", refused, error=reason, no_space=told),
                )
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
        if info.get("replaces") and (
            waiting := await self._await_jellyfin(payload, entry, torrent)
        ):
            return waiting
        # Повідомлення після запису: повтор не пише його вдруге, бо запис уже не «додається».
        moved = await self._advance(payload)
        if moved is not None and moved.auto is not None:
            await self.messenger.send(replies.auto_added(moved, moved.auto))
        return Outcome.ACTIVE

    async def _await_jellyfin(
        self,
        payload: Mapping[str, JsonValue],
        entry: WaitEntry,
        torrent: DownloadTorrent,
    ) -> Outcome | None:
        """Заміна скачаним: стара версія зникне лише коли Jellyfin побачить нову. `None` — бачить."""
        folder = torrent.content_path.rstrip("/").rsplit("/", 1)[-1] or None
        seen = await self._seen(torrent.info_hash, folder)
        if seen:
            return None
        unseen = (0 if entry.auto is None else entry.auto.unseen) + 1
        if unseen < SEEN_STEPS:
            await self._count_unseen(entry, unseen)
            return Outcome.LATER
        reason = NOT_SEEN if seen is False else NO_ANSWER
        return await self._drop(payload, torrent, reason, refuse=False)

    async def _seen(self, info_hash: str, folder: str | None = None) -> bool | None:
        """Чи Jellyfin бачить роздачу; `None` — не відповів."""
        if self.playback is None:
            return True
        try:
            # Не за TMDB id: стара версія цього ж твору вже в Jellyfin і «підтвердила» б нову.
            found = await self.playback.find(
                tmdb_id=None, info_hash=info_hash, folder=folder
            )
        except MediaServerUnavailable:
            return None
        return found is not None

    async def _count_unseen(self, entry: WaitEntry, unseen: int) -> None:
        async with self.uow() as tx:
            current = await tx.waitlist.get(entry.id, for_update=True)
            if current is not None and current.auto is not None:
                await tx.waitlist.save(
                    replace(current, auto=replace(current.auto, unseen=unseen))
                )
                await tx.commit()

    async def _ask(self, payload: Mapping[str, JsonValue], step: int) -> None:
        """Ставить перевірку Jellyfin; без черги заміна завершується одразу."""
        if self.queue is None:
            await self._finish_stream(payload)
            return
        data: dict[str, JsonValue] = {
            key: payload[key]
            for key in ("wait_id", "auto", "info_hash", "view_id", "link")
            if key in payload
        }
        data["step"] = step
        await self.queue.enqueue(
            WAIT_VERIFY_JOB,
            data,
            unique_key=f"{WAIT_VERIFY_JOB}:{payload['view_id']}:{step}",
            run_at=self.clock.now() + (VERIFY_EVERY if step else timedelta(0)),
        )

    async def _finish_stream(self, payload: Mapping[str, JsonValue]) -> None:
        """Jellyfin бачить новий стрім: запис шукає краще, стара версія прибирається, торент замінених стрімів — з TorrServer."""
        moved = await self._advance(payload)
        if moved is not None and moved.auto is not None:
            await self.messenger.send(replies.auto_added(moved, moved.auto))
        if self.one_version is not None:
            await self.one_version.after_stream(str(payload["info_hash"]))
        old = [str(h) for h in _auto_of(payload).get("replaces", ())]
        async with self.viewing() as tx:
            await tx.viewing.mark_cleanup(old)
            await tx.commit()
        await self._clean()

    async def _clean(self) -> None:
        if self.streamer is None:
            return
        cleaned = await StreamCleanup(
            viewing=self.viewing, streamer=self.streamer, library=self.library
        )()
        if not cleaned and self.queue is not None:
            await self.queue.enqueue(
                STREAM_CLEANUP_JOB,
                {},
                unique_key=f"{STREAM_CLEANUP_JOB}:{self.clock.now().isoformat()}",
                run_at=self.clock.now() + CLEANUP_RETRY,
            )

    async def _rollback(
        self, payload: Mapping[str, JsonValue], entry: WaitEntry, reason: str
    ) -> None:
        """Jellyfin нову версію не бачить: `.strm` старої повертаються, нова прибирається, запис каже чому."""
        info = _auto_of(payload)
        new = str(payload["info_hash"]).lower()
        old = [str(h) for h in info.get("replaces", ())]
        if self.library is not None:
            snapshot = [(tuple(p), str(c)) for p, c in info.get("snapshot", ())]
            if snapshot:
                folders = sorted({path[:-1] for path, _ in snapshot})
                await self.library.write(snapshot, replacing=folders)
            kept = {path for path, _ in snapshot}
            extra = [p for p in await self.library.entries(new) if p not in kept]
            if extra:
                await self.library.remove_entries(extra)
        async with self.viewing() as tx:
            await tx.viewing.restore_streams(old)
            await tx.viewing.replace_streams({new}, at=self.clock.now())
            await tx.commit()
        await self._clean()
        await self.failed(payload, reason, False)
        await self.messenger.send(replies.not_added(entry, reason))

    async def _entry(self, payload: Mapping[str, JsonValue]) -> WaitEntry | None:
        async with self.uow() as tx:
            return await tx.waitlist.get(_entry_id(payload))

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
        if refuse or reason:
            await self.failed(payload, reason, refuse)
        else:
            await self._reset(payload)
        return Outcome.DROPPED

    async def _reset(self, payload: Mapping[str, JsonValue]) -> None:
        """Запис знову просто чекає: умови, за якими додавали, змінились."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(_entry_id(payload), for_update=True)
            if entry is not None:
                refused = entry.auto.refused if entry.auto is not None else ()
                told = entry.auto.no_space if entry.auto is not None else ""
                kept = (
                    Auto(state="waiting", refused=refused, no_space=told)
                    if refused or told
                    else None
                )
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
            told = entry.auto.no_space if entry.auto is not None else ""
            moved = replace(
                entry, auto=_state(payload, "better", refused, no_space=told)
            )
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
    no_space: str = "",
) -> Auto:
    info = _auto_of(payload)
    return Auto(
        state=state,
        method=info["method"],
        quality=info["quality"],
        others=int(info["others"]),
        error=error,
        refused=refused,
        no_space=no_space,
    )


def _release(data: Mapping[str, Any]) -> Release:
    return Release(
        resolution=data["resolution"],
        range=data["range"],
        source=data["source"],
        languages=tuple(data["languages"]),
    )
