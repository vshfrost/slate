"""Автододавання з листа очікування: найкраща роздача, коли активної версії ще нема."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from application.one_version import OneVersion, OneVersionUnitOfWork, StateUnknown
from application.ports.job_queue import JsonValue
from application.ports.library import LibraryUnavailable, StrmLibrary
from application.ports.searches import SearchRecord
from application.ports.torrents import Downloads, TorrentsUnavailable
from application.ports.viewing import Version
from application.ports.waitlist import Auto, Offer, WaitEntry
from application.search.replies import screen_text
from application.waitlist.choice import (
    Pick,
    release_of,
    row_on_screen,
    version_on_screen,
)
from application.waitlist.clicks import Origin, WaitClicks
from application.works.link import existing_work
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.releases.ownership import DOWNLOAD_CATEGORY
from domain.waitlist.upgrade import upgrades
from domain.waitlist.wait_picks import in_season
from domain.works.work import WorkFacts


@dataclass(frozen=True, kw_only=True)
class AutoAdd:
    viewing: Callable[[], OneVersionUnitOfWork]
    downloads: Downloads
    clicks: WaitClicks
    one_version: OneVersion | None = None
    library: StrmLibrary | None = None

    async def has_version(self, entry: WaitEntry) -> bool:
        """Чи є вже версія цього твору (для серіалу — цього сезону): стрім чи скачування, хоч би й скачується."""
        try:
            return bool(await self.versions(entry))
        except StateUnknown:
            return True  # стан невідомий: другої версії не додаємо

    async def versions(self, entry: WaitEntry) -> list[Version]:
        """Активні версії цього твору (для серіалу — цього сезону): стрім чи скачування, хоч би й скачується.

        Скачування, якого вже нема ні в qBittorrent, ні серед збережених файлів, версією не вважається.
        `StateUnknown` — qBittorrent не відповів, стан невідомий.
        """
        facts = WorkFacts(
            kind=entry.kind,
            title=entry.name,
            other_title=entry.en if entry.ua else "",
            year=entry.year,
            tmdb_id=entry.tmdb_id,
        )
        async with self.viewing() as tx:
            work = await existing_work(tx, facts)
            versions = (
                [] if work is None else await tx.viewing.versions_of_work(work.id)
            )
        versions = [
            v for v in versions if not v.series or in_season(v.title, entry.season)
        ]
        if not any(v.downloaded for v in versions):
            return versions
        try:
            present = {
                t.info_hash.lower()
                for t in await self.downloads.torrents()
                if t.category == DOWNLOAD_CATEGORY
            }
        except TorrentsUnavailable:
            raise StateUnknown from None
        return [
            v
            for v in versions
            if not v.downloaded
            or v.info_hash in present
            or (v.files_kept and bool(v.kept_path))
        ]

    def upgrade(
        self,
        entry: WaitEntry,
        record: SearchRecord,
        picks: list[Pick],
        versions: list[Version],
    ) -> Pick | None:
        """Перша з роздач (стрім раніше за скачування), яка краща за кожну активну версію; `None` — краще нема."""
        shown = [version_on_screen(v) for v in versions]
        ordered = [p for p in picks if p.stream] + [p for p in picks if not p.stream]
        for pick in ordered:
            new = row_on_screen(record.rows[pick.index], series=entry.kind == "tv")
            if all(upgrades(entry.conditions, old, new) for old in shown):
                return pick
        return None

    async def playing(self, versions: list[Version]) -> bool:
        """Чи дивляться зараз файли цих версій; `StateUnknown` — не вдалося дізнатись."""
        if self.one_version is None:
            return False
        return await self.one_version.playing(versions)

    async def start(  # noqa: PLR0913 — запис, видача, вибір, автор і що замінюємо
        self,
        entry: WaitEntry,
        record: SearchRecord,
        pick: Pick,
        user_id: UserId,
        *,
        others: int,
        replaces: list[Version] | None = None,
    ) -> Auto:
        """Ставить стрім чи скачування вибраної роздачі; повторний виклик для тієї самої перевірки нічого не додає."""
        row = record.rows[pick.index]
        auto = Auto(
            state="adding",
            method="stream" if pick.stream else "download",
            quality=screen_text(row),
            others=others,
            refused=() if entry.auto is None else entry.auto.refused,
            replaces=tuple(v.info_hash for v in replaces or ()),
        )
        release = release_of(row)
        data: dict[str, JsonValue] = {
            "method": auto.method,
            "quality": auto.quality,
            "others": others,
            # За цим скачане перевіряється ще раз, коли завершиться: умови могли змінитись.
            "release": {
                "resolution": release.resolution,
                "range": release.range,
                "source": release.source,
                "languages": list(release.languages),
            },
        }
        if auto.replaces:
            data["replaces"] = list(auto.replaces)
            data["snapshot"] = await self._snapshot(replaces or [])
        await self.clicks.order(
            Action.WAIT_STREAM if pick.stream else Action.WAIT_DOWNLOAD,
            replace(entry, offer=Offer(id=record.id, rows=(row,))),
            1,
            user_id,
            Origin(auto=data, key=f"wait_auto:{entry.id.hex}:{record.id.hex}"),
        )
        return auto

    async def _snapshot(self, versions: list[Version]) -> list[JsonValue]:
        """Вміст `.strm` замінюваних стрімів: за ним стару версію можна повернути, коли Jellyfin не побачить нову."""
        if self.library is None:
            return []
        kept: list[JsonValue] = []
        try:
            for version in versions:
                if version.downloaded:
                    continue
                paths = await self.library.entries(version.info_hash)
                for path, content in (await self.library.read(paths)).items():
                    kept.append([list(path), content])
        except LibraryUnavailable:
            return []
        return kept
