"""Крапка «нове» на постері в Jellyfin: ставиться й знімається за тим самим правилом, що на борді.

Своєї позначки «нове» Jellyfin не має, тож крапку вписують у постер, а оригінал лежить у базі й вертається
байт у байт. Стан звіряється щохвилини й після кожного збою знову: задача ідемпотентна й нічого не припускає
про те, що було до неї. Стан кожного предмета визначає адреса постера (`tag`): її міняє Jellyfin, коли
картинку замінено, тож чужу зміну видно, а власний запис впізнаємо.
"""

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from application.board.wall import BuildWall, Entry
from application.ports.clock import Clock
from application.ports.dots import (
    DotRecord,
    DotsUnitOfWork,
    PosterDot,
    PosterImages,
)
from application.ports.job_queue import JsonValue
from application.ports.library import MediaServerUnavailable
from application.ports.playback import Playback

DOTS_JOB = "poster_dots"

type Condition = Literal["dotted", "clean", "foreign"]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True, kw_only=True)
class SyncPosterDots:
    uow: Callable[[], DotsUnitOfWork]
    wall: BuildWall
    playback: Playback
    images: PosterImages
    drawer: PosterDot
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Jellyfin не відповів — не збій: наступна звірка за хвилину довершить решту."""
        try:
            await self._sync()
        except MediaServerUnavailable:
            return  # адаптер уже записав причину в лог

    async def _sync(self) -> None:
        async with self.uow() as tx:
            since = await tx.dots.start(self.clock.now())
            records = {record.item_id: record for record in await tx.dots.all()}
            await tx.commit()
        playing = await self.images.playing()
        wanted: dict[str, Entry] = {}
        for entry in (await self.wall.gather()).entries:
            item = await self._new_item(entry, since)
            if item is None:
                continue
            if item in playing:
                # Почали дивитися: на борді «ще не відкрито» теж знімається.
                await self._open(entry)
            else:
                wanted[item] = entry
        items = set(wanted) | set(records)
        tags = await self.images.tags(items)
        for item in sorted(items):
            await self._settle(
                item, item in wanted, records.get(item), tags.get(item), item in tags
            )

    async def _new_item(self, entry: Entry, since: datetime) -> str | None:
        """Предмет Jellyfin тайтла, що новий за правилом борди й доданий після ввімкнення крапок."""
        owned = sorted(entry.hashes - entry.replaced)
        if not owned or not entry.unopened:
            return None
        if entry.unopened_since is None or entry.unopened_since < since:
            return None
        for info_hash in owned:
            tmdb_id = None if entry.work is None else entry.work.tmdb_id
            found = await self.playback.find(tmdb_id=tmdb_id, info_hash=info_hash)
            if found is not None:
                return found.link_id
        return None

    async def _open(self, entry: Entry) -> None:
        async with self.uow() as tx:
            await tx.wall.open(entry.hashes)
            await tx.commit()

    async def _settle(
        self,
        item: str,
        wanted: bool,
        record: DotRecord | None,
        tag: str | None,
        exists: bool,
    ) -> None:
        if not exists:
            if record is not None:
                await self._forget(item)
            return
        if record is None:
            if wanted and tag is not None:
                await self._place(item)
            return
        condition = await self._condition(item, record, tag)
        if wanted:
            if condition == "clean":
                await self._write_dot(record)
            elif condition == "foreign":
                await self._forget(item)
                if tag is not None:
                    await self._place(item)
            return
        if condition == "dotted":
            await self.images.write(item, record.original, record.original_type)
        await self._forget(item)

    async def _condition(
        self, item: str, record: DotRecord, tag: str | None
    ) -> Condition:
        """Постер із нашою крапкою, оригінал (запис не дійшов) чи щось чуже."""
        if record.dotted_tag is not None:
            return "dotted" if tag == record.dotted_tag else "foreign"
        poster = await self.images.read(item)
        if poster is None:
            return "foreign"
        sha = _sha(poster.data)
        if sha == record.dotted_sha:
            await self._save(replace(record, dotted_tag=poster.tag))
            return "dotted"
        return "clean" if sha == _sha(record.original) else "foreign"

    async def _place(self, item: str) -> None:
        poster = await self.images.read(item)
        if poster is None:
            return
        dotted, _ = self.drawer.apply(poster.data, poster.content_type)
        # Оригінал лягає в базу до запису: збій посередині не губить його.
        await self._write_dot(
            DotRecord(
                item_id=item,
                original=poster.data,
                original_type=poster.content_type,
                dotted_sha=_sha(dotted),
            )
        )

    async def _write_dot(self, record: DotRecord) -> None:
        dotted, kind = self.drawer.apply(record.original, record.original_type)
        record = replace(record, dotted_sha=_sha(dotted), dotted_tag=None)
        await self._save(record)
        tag = await self.images.write(record.item_id, dotted, kind)
        await self._save(replace(record, dotted_tag=tag))

    async def _save(self, record: DotRecord) -> None:
        async with self.uow() as tx:
            await tx.dots.save(record)
            await tx.commit()

    async def _forget(self, item: str) -> None:
        async with self.uow() as tx:
            await tx.dots.delete(item)
            await tx.commit()
