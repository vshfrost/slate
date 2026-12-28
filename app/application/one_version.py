"""Одна версія фільму чи сезону на телевізорі: стрім і скачане не лежать у Jellyfin разом.

Нова версія замінює стару лише тоді, коли вона вже на місці: скачування завершене й читається, стрім записаний.
Стара версія зникає, лише якщо нова містить усе, що в ній було (фільм; ті самі серії того самого сезону).
Файл, який зараз дивляться, чи Jellyfin, що не відповів, відкладають видалення: задача `one_version` повторюється.
Торенти й файли поза категорією slate, інші сезони й серії, яких нова версія не має, не чіпаються.
"""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from application.library_refresh import refresh_or_later
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import (
    DownloadsFolder,
    LibraryUnavailable,
    MediaServer,
    MediaServerUnavailable,
    StrmLibrary,
)
from application.ports.media import TitleCatalog
from application.ports.remux import MediaFiles, RemuxFailed
from application.ports.searches import SearchRecord, SearchRow
from application.ports.torrents import Downloads, DownloadTorrent, TorrentsUnavailable
from application.ports.viewing import Version, ViewingUnitOfWork
from application.ports.works import WorksUnitOfWork
from application.stream.jobs import STREAM_CLEANUP_JOB
from application.stream.naming import release_work
from application.works.link import existing_work
from domain.releases.ownership import DOWNLOAD_CATEGORY
from domain.releases.seasons import season_of
from domain.releases.versions import Key, download_keys, strm_keys

ONE_VERSION_JOB = "one_version"
RETRY_AFTER = timedelta(minutes=5)
MAX_STEPS = 288  # доба повторів: далі стару версію прибирає людина


class OneVersionUnitOfWork(ViewingUnitOfWork, WorksUnitOfWork, Protocol):
    """Журнал і твори в одній транзакції."""


class StateUnknown(Exception):
    """Не вдалося дізнатись, чи файл версії зараз дивляться: Jellyfin, `.strm` чи qBittorrent мовчать."""


class _Wait(Exception):
    """Нову версію ще не можна вважати готовою чи стару зараз не можна прибрати: повторити пізніше."""


@dataclass(frozen=True, kw_only=True)
class OneVersion:
    viewing: Callable[[], OneVersionUnitOfWork]
    catalog: TitleCatalog
    downloads: Downloads
    media_server: MediaServer
    queue: JobQueue
    clock: Clock
    library: StrmLibrary | None  # None — теку `.strm` не задано
    files: MediaFiles | None  # None — теки скачувань нема
    folder: DownloadsFolder | None
    retry_after: timedelta = RETRY_AFTER

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повтор відкладеної заміни: `h` — hash нової версії, `step` — скільки разів уже відкладали."""
        await self._settle(str(payload["h"]).lower(), int(str(payload.get("step", 0))))

    async def after_download(self, info_hash: str) -> None:
        """Скачування завершене: стрім і старі скачування того самого твору, які воно покриває, прибираються."""
        await self._settle(info_hash.lower(), 0)

    async def after_stream(self, info_hash: str) -> None:
        """Стрім записаний: скачані файли, які він покриває, прибираються."""
        await self._settle(info_hash.lower(), 0)

    async def would_replace(self, record: SearchRecord, row: SearchRow) -> list[str]:
        """Назви скачаних версій, які може видалити стрім цієї роздачі; порожньо — питати нічого.

        Дивиться на той самий твір, до якого стрім потім буде прив'язаний, а не лише на вибраний у каталозі.
        """
        facts = (await release_work(self.catalog, record, row)).work
        async with self.viewing() as tx:
            work = await existing_work(tx, facts)
            versions = (
                [] if work is None else await tx.viewing.versions_of_work(work.id)
            )
        downloaded = [v for v in versions if v.downloaded]
        if not downloaded:
            return []
        try:
            torrents: dict[str, DownloadTorrent] | None = await self._slate_torrents()
        except TorrentsUnavailable:
            torrents = (
                None  # стан невідомий: питаємо, щоб не видалити без підтвердження
            )
        season = season_of(row.title) if facts.kind == "tv" else None
        titles = []
        for version in downloaded:
            if torrents is None:
                present = True
            elif (torrent := torrents.get(version.info_hash)) is not None:
                present = torrent.progress >= 1
            else:
                present = version.files_kept and bool(version.kept_path)
            other_season = (
                season is not None
                and version.series
                and season_of(version.title) != season
            )
            if present and not other_season and version.title not in titles:
                titles.append(version.title)
        return titles

    async def playing(self, versions: Collection[Version]) -> bool:
        """Чи хтось зараз дивиться файли цих версій; `StateUnknown` — відповісти не вдалося, заміну краще відкласти."""
        try:
            for version in versions:
                for name in await self._file_names(version):
                    if await self.media_server.is_playing(name):
                        return True
        except (
            _Wait,
            MediaServerUnavailable,
            LibraryUnavailable,
            TorrentsUnavailable,
        ):
            raise StateUnknown from None
        return False

    async def _file_names(self, version: Version) -> list[str]:
        if not version.downloaded:
            if self.library is None:
                return []
            return [p[-1] for p in await self.library.entries(version.info_hash)]
        torrent = (await self._torrents_or_wait()).get(version.info_hash)
        content = (
            torrent.content_path
            if torrent is not None
            else version.kept_path
            if version.files_kept
            else ""
        )
        if not content:
            return []
        return [p.rsplit("/", 1)[-1] for p, _ in await self._videos(content)]

    async def _settle(self, info_hash: str, step: int) -> None:
        async with self.viewing() as tx:
            new = await tx.viewing.version_of(info_hash)
            versions = (
                []
                if new is None or new.work_id is None
                else (await tx.viewing.versions_of_work(new.work_id))
            )
        if new is None or new.work_id is None:
            return
        try:
            keys = await self._keys_of(new)
        except _Wait:
            await self._later(info_hash, step)
            return
        if keys is None:
            return
        changed = waiting = False
        for old in versions:
            if old.info_hash == info_hash:
                continue
            try:
                drop = self._drop_download if old.downloaded else self._drop_stream
                changed = await drop(old, keys, info_hash) or changed
            except _Wait:
                waiting = True
        if changed:
            await refresh_or_later(self.media_server, self.queue, self.clock)
        if waiting:
            await self._later(info_hash, step)

    async def _keys_of(self, new: Version) -> frozenset[Key] | None:
        """Що покриває нова версія; `None` — вона ще не готова (скачування триває чи не вдалося)."""
        if not new.downloaded:
            return await self._stream_keys(new)
        torrent = (await self._torrents_or_wait()).get(new.info_hash)
        if torrent is None or torrent.progress < 1 or torrent.problem is not None:
            return None
        keys = await self._download_keys(new, torrent.content_path)
        if not keys:
            raise _Wait  # файли ще не читаються
        return keys

    async def _stream_keys(self, new: Version) -> frozenset[Key] | None:
        if self.library is None:
            return None
        try:
            return strm_keys(await self.library.entries(new.info_hash)) or None
        except LibraryUnavailable:
            raise _Wait from None

    async def _download_keys(self, version: Version, content: str) -> frozenset[Key]:
        """Що лежить у файлах скачаного; їх не прочитати — `_Wait`."""
        if self.files is None:
            raise _Wait
        try:
            videos = await self.files.videos(content)
        except RemuxFailed:
            raise _Wait from None
        return download_keys(
            [path for path, _ in videos],
            series=version.series,
            release_title=version.title,
        )

    async def _drop_stream(
        self, old: Version, keys: frozenset[Key], new_hash: str
    ) -> bool:
        if self.library is None:
            return False
        try:
            paths = await self.library.entries(old.info_hash)
            covered = [p for p in paths if strm_keys([p]) & keys]
            if not covered:
                return False
            await self._not_playing([p[-1] for p in covered])
            await self.library.remove_entries(covered)
            left = await self.library.in_use(old.info_hash)
        except LibraryUnavailable:
            raise _Wait from None
        if not left:
            # Торент прибере `stream_cleanup`, а історія й нотатки лишаються.
            async with self.viewing() as tx:
                await tx.viewing.replace_streams({old.info_hash}, at=self.clock.now())
                await tx.commit()
            await self.queue.enqueue(
                STREAM_CLEANUP_JOB,
                {},
                unique_key=f"{STREAM_CLEANUP_JOB}:{new_hash}:{old.info_hash}",
            )
        return True

    async def _drop_download(
        self, old: Version, keys: frozenset[Key], new_hash: str
    ) -> bool:
        torrent = (await self._torrents_or_wait()).get(old.info_hash)
        if torrent is not None:
            if torrent.progress < 1:
                return False  # ще качається: це ще не версія
            content = torrent.content_path
        elif old.files_kept and old.kept_path:
            content = old.kept_path
        else:
            return False
        if self.folder is None:
            return False
        try:
            old_keys = await self._download_keys(old, content)
        except _Wait:
            return False  # стара версія не читається: її не чіпаємо
        if not old_keys or not old_keys <= keys:
            return False
        names = [p.rsplit("/", 1)[-1] for p, _ in await self._videos(content)]
        await self._not_playing(names)
        try:
            await self.folder.keep_scanned()
            if torrent is not None:
                await self.downloads.remove(old.info_hash, with_files=True)
            else:
                await self.folder.remove_files(content)
        except TorrentsUnavailable, LibraryUnavailable:
            raise _Wait from None
        async with self.viewing() as tx:
            await tx.viewing.set_files_kept(old.info_hash, False)
            await tx.viewing.retire_download(old.info_hash, at=self.clock.now())
            await tx.commit()
        return True

    async def _videos(self, content: str) -> list[tuple[str, int]]:
        if self.files is None:
            raise _Wait
        try:
            return await self.files.videos(content)
        except RemuxFailed:
            raise _Wait from None

    async def _not_playing(self, names: Collection[str]) -> None:
        """Файл, який зараз дивляться, чи Jellyfin, що мовчить, відкладає видалення."""
        try:
            for name in names:
                if await self.media_server.is_playing(name):
                    raise _Wait
        except MediaServerUnavailable:
            raise _Wait from None

    async def _slate_torrents(self) -> dict[str, DownloadTorrent]:
        return {
            t.info_hash.lower(): t
            for t in await self.downloads.torrents()
            if t.category == DOWNLOAD_CATEGORY
        }

    async def _torrents_or_wait(self) -> dict[str, DownloadTorrent]:
        try:
            return await self._slate_torrents()
        except TorrentsUnavailable:
            raise _Wait from None

    async def _later(self, info_hash: str, step: int) -> None:
        if step + 1 >= MAX_STEPS:
            return
        await self.queue.enqueue(
            ONE_VERSION_JOB,
            {"h": info_hash, "step": step + 1},
            unique_key=f"{ONE_VERSION_JOB}:{info_hash}:{step + 1}",
            run_at=self.clock.now() + self.retry_after,
        )
