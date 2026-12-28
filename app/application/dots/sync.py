"""Крапка «нове» в Jellyfin: ставиться й знімається за тим самим правилом, що на борді.

Своєї позначки «нове» Jellyfin не має, тож крапку вписують у картинку, а оригінал лежить у базі й вертається
байт у байт. Новий тайтл — постер; серіал з новими серіями — постер і горизонтальна картинка серіалу та картинка
кожної нової серії (різні екрани застосунку показують різні). Стан звіряється щохвилини й після кожного збою знову:
задача ідемпотентна й нічого не припускає про те, що було до неї. Стан кожної картинки визначає її адреса (`tag`):
її міняє Jellyfin, коли картинку замінено, тож чужу зміну видно, а власний запис впізнаємо.
"""

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from application.board.wall import BuildWall, Entry
from application.ports.clock import Clock
from application.ports.dots import (
    PRIMARY,
    THUMB,
    DotRecord,
    DotsUnitOfWork,
    PosterDot,
    PosterImages,
)
from application.ports.job_queue import JsonValue
from application.ports.library import MediaServerUnavailable
from application.ports.playback import Playback
from application.ports.series import SeriesWatch

DOTS_JOB = "poster_dots"

type Condition = Literal["dotted", "clean", "foreign"]
type Slot = tuple[str, str]  # предмет Jellyfin і тип його картинки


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
            records = {(r.item_id, r.image): r for r in await tx.dots.all()}
            watches = {w.info_hash.lower(): w for w in await tx.series.everything()}
            await tx.commit()
        playing = await self.images.playing()
        wanted: set[Slot] = set()
        for entry in (await self.wall.gather()).entries:
            owned = sorted(entry.hashes - entry.replaced)
            fresh = [w for h in owned if (w := watches.get(h)) and w.fresh]
            new = self._is_new(entry, since)
            if not owned or not (new or fresh):
                continue
            item = await self._item(entry, owned)
            if item is None:
                continue
            if new and item in playing:
                # Почали дивитися: на борді «ще не відкрито» теж знімається.
                await self._open(entry)
            elif new:
                wanted.add((item, PRIMARY))
            if fresh:
                wanted |= await self._new_episodes(item, fresh, playing)
        slots = wanted | set(records)
        tags: dict[Slot, str | None] = {}
        for image in sorted({image for _, image in slots}):
            ids = {item for item, kind in slots if kind == image}
            for item, tag in (await self.images.tags(ids, image)).items():
                tags[(item, image)] = tag
        for slot in sorted(slots):
            await self._settle(
                slot, slot in wanted, records.get(slot), tags.get(slot), slot in tags
            )

    @staticmethod
    def _is_new(entry: Entry, since: datetime) -> bool:
        """Новий за правилом борди й доданий після ввімкнення крапок."""
        return (
            entry.unopened
            and entry.unopened_since is not None
            and entry.unopened_since >= since
        )

    async def _item(self, entry: Entry, owned: list[str]) -> str | None:
        """Предмет Jellyfin тайтла: фільм чи серіал."""
        tmdb_id = None if entry.work is None else entry.work.tmdb_id
        for info_hash in owned:
            found = await self.playback.find(tmdb_id=tmdb_id, info_hash=info_hash)
            if found is not None:
                return found.link_id
        return None

    async def _new_episodes(
        self, series: str, watches: list[SeriesWatch], playing: set[str]
    ) -> set[Slot]:
        """Картинки серіалу з новими серіями: постер, горизонтальна й картинка кожної нової серії, що ще не грає.

        Нову серію почали дивитися — вона перестає бути новою й на борді, тож крапка знімається разом зі станом.
        """
        paths = sorted({path for watch in watches for path in watch.fresh})
        ids = await self.images.episodes_of(series, paths)
        started = {path for path, episode in ids.items() if episode in playing}
        if started:
            await self._seen(watches, started)
        left = [path for path in paths if path not in started]
        if not left:
            return set()
        return {(series, PRIMARY), (series, THUMB)} | {
            (ids[path], PRIMARY) for path in left if path in ids
        }

    async def _seen(self, watches: list[SeriesWatch], started: set[str]) -> None:
        async with self.uow() as tx:
            for watch in watches:
                if started.intersection(watch.fresh):
                    fresh = tuple(path for path in watch.fresh if path not in started)
                    await tx.series.update(replace(watch, fresh=fresh))
            await tx.commit()

    async def _open(self, entry: Entry) -> None:
        async with self.uow() as tx:
            await tx.wall.open(entry.hashes)
            await tx.commit()

    async def _settle(
        self,
        slot: Slot,
        wanted: bool,
        record: DotRecord | None,
        tag: str | None,
        exists: bool,
    ) -> None:
        if not exists:
            if record is not None:
                await self._forget(slot)
            return
        if record is None:
            if wanted and tag is not None:
                await self._place(slot)
            return
        condition = await self._condition(record, tag)
        if wanted:
            if condition == "clean":
                await self._write_dot(record)
            elif condition == "foreign":
                await self._forget(slot)
                if tag is not None:
                    await self._place(slot)
            return
        if condition == "dotted":
            await self.images.write(
                record.item_id, record.original, record.original_type, record.image
            )
        await self._forget(slot)

    async def _condition(self, record: DotRecord, tag: str | None) -> Condition:
        """Картинка з нашою крапкою, оригінал (запис не дійшов) чи щось чуже."""
        if record.dotted_tag is not None:
            return "dotted" if tag == record.dotted_tag else "foreign"
        poster = await self.images.read(record.item_id, record.image)
        if poster is None:
            return "foreign"
        sha = _sha(poster.data)
        if sha == record.dotted_sha:
            await self._save(replace(record, dotted_tag=poster.tag))
            return "dotted"
        return "clean" if sha == _sha(record.original) else "foreign"

    async def _place(self, slot: Slot) -> None:
        item, image = slot
        poster = await self.images.read(item, image)
        if poster is None:
            return
        dotted, _ = self.drawer.apply(poster.data, poster.content_type)
        # Оригінал лягає в базу до запису: збій посередині не губить його.
        await self._write_dot(
            DotRecord(
                item_id=item,
                image=image,
                original=poster.data,
                original_type=poster.content_type,
                dotted_sha=_sha(dotted),
            )
        )

    async def _write_dot(self, record: DotRecord) -> None:
        dotted, kind = self.drawer.apply(record.original, record.original_type)
        record = replace(record, dotted_sha=_sha(dotted), dotted_tag=None)
        await self._save(record)
        tag = await self.images.write(record.item_id, dotted, kind, record.image)
        await self._save(replace(record, dotted_tag=tag))

    async def _save(self, record: DotRecord) -> None:
        async with self.uow() as tx:
            await tx.dots.save(record)
            await tx.commit()

    async def _forget(self, slot: Slot) -> None:
        async with self.uow() as tx:
            await tx.dots.delete(*slot)
            await tx.commit()
