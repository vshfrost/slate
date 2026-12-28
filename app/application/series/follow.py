"""Стежити за активною роздачею сезону чи припинити: стеження одне на сезон, вимкнене лишає дані для повторного вмикання."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from application.ports.clock import Clock
from application.ports.series import SeriesUnitOfWork, SeriesWatch
from application.series.progress import MAGNET, NO_LINK, REPLACED, refusal, refused
from domain.shared.errors import NotFound


@dataclass(frozen=True, kw_only=True)
class FollowSeries:
    uow: Callable[[], SeriesUnitOfWork]
    clock: Clock

    async def enable(self, info_hash: str) -> None:
        """`NotFound` — активної роздачі нема; відмова (`WatchRefused`) каже причину. Повтор нічого не міняє."""
        wanted = info_hash.lower()
        now = self.clock.now()
        async with self.uow() as tx:
            known = [
                w for w in await tx.series.everything() if w.info_hash.lower() == wanted
            ]
            if known:
                current = known[0]
                if current.enabled:
                    return
                if current.off_reason == REPLACED and not current.torrent_url:
                    raise refused(MAGNET)
                if not current.torrent_url:
                    raise refused(NO_LINK)
                if current.have >= current.total:
                    raise refused("complete")
                # Роздача жива знову: відлік мертвої починається спочатку.
                await tx.series.update(
                    replace(
                        current,
                        enabled=True,
                        off_reason="",
                        changed_at=now,
                        dead_at=None,
                        question_id=None,
                        answered=False,
                    )
                )
                await tx.commit()
                return
            release = await tx.viewing.active_release(wanted)
            if release is None:
                raise NotFound("Роздачі нема")
            progress = release.progress
            if reason := refusal(progress):
                raise refused(reason)
            # Стрім без запису: тека `.strm` названа за роздачею, якої ми вже не знаємо.
            if progress is None or progress.total is None or not release.downloaded:
                raise refused(NO_LINK)
            work = (
                None if release.work_id is None else await tx.works.get(release.work_id)
            )
            name = work.title if work is not None else release.title
            year = None if work is None else work.year
            tmdb_id = None if work is None else work.tmdb_id
            for old in await tx.series.everything():
                same_work = (old.name, old.year) == (name, year) or (
                    tmdb_id is not None and old.tmdb_id == tmdb_id
                )
                if same_work and old.season == progress.season:
                    await tx.series.remove(old.id)
            await tx.series.add(
                SeriesWatch(
                    id=release.view_id,
                    info_hash=wanted,
                    release_title=release.release_title,
                    torrent_url=progress.update_url,
                    name=name,
                    year=year,
                    season=progress.season,
                    have=progress.have,
                    total=progress.total,
                    added_at=now,
                    changed_at=now,
                    indexer=release.tracker,
                    tmdb_id=tmdb_id,
                    downloaded=True,
                )
            )
            await tx.commit()

    async def disable(self, info_hash: str) -> None:
        """`NotFound` — за цією роздачею не стежимо. Торент, файли й `.strm` лишаються."""
        wanted = info_hash.lower()
        async with self.uow() as tx:
            found = [w for w in await tx.series.all() if w.info_hash.lower() == wanted]
            if not found:
                raise NotFound("Стеження нема")
            for watch in found:
                await tx.series.update(replace(watch, enabled=False, off_reason=""))
            await tx.commit()
