"""Читання стіни борди на AsyncSession того ж unit of work: лише потрібні колонки, без копій постерів."""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.wall import (
    WallAddition,
    WallPlay,
    WallPlayed,
    WallPlayVersion,
    WallRelease,
    WallSeries,
    WallWork,
)
from domain.releases.file_facts import facts_from_json
from infrastructure.db.identity.tables import TelegramUserRow
from infrastructure.db.played.tables import PlayedRow, PlayedVersionRow
from infrastructure.db.series.tables import SeriesWatchRow
from infrastructure.db.viewing.progress import progress_of
from infrastructure.db.viewing.tables import ViewRow
from infrastructure.db.waitlist.tables import WaitlistAddedRow
from infrastructure.db.works.tables import GenreRow, WorkGenreRow, WorkRow


class SqlAlchemyWallRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def works(self) -> list[WallWork]:
        rows = await self._session.execute(
            select(
                WorkRow.id,
                WorkRow.title,
                WorkRow.other_title,
                WorkRow.year,
                WorkRow.poster.is_not(None),
                WorkRow.running,
                WorkRow.kind,
                WorkRow.tmdb_id,
            )
        )
        genres: dict[UUID, list[str]] = {}
        for work_id, name in await self._session.execute(
            select(WorkGenreRow.work_id, GenreRow.name)
            .join(GenreRow, GenreRow.id == WorkGenreRow.genre_id)
            .order_by(GenreRow.name)
        ):
            genres.setdefault(work_id, []).append(name)
        return [
            WallWork(
                id=row[0],
                title=row[1],
                other_title=row[2],
                year=row[3],
                has_poster=bool(row[4]),
                running=row[5],
                kind=row[6],
                tmdb_id=row[7],
                genres=tuple(genres.get(row[0], ())),
            )
            for row in rows
        ]

    async def additions(self) -> list[WallAddition]:
        rows = await self._session.execute(
            select(
                ViewRow.work_id,
                ViewRow.title,
                ViewRow.info_hash,
                ViewRow.watched_at,
                ViewRow.replaced_at.is_not(None),
                ViewRow.channel,
                ViewRow.opened_at.is_not(None),
                ViewRow.id,
            )
        )
        return [
            WallAddition(
                view_id=row[7],
                work_id=row[0],
                title=row[1],
                info_hash=row[2],
                added_at=row[3],
                replaced=bool(row[4]),
                channel=row[5],
                opened=bool(row[6]),
            )
            for row in rows
        ]

    async def from_waitlist(self) -> set[tuple[str, int]]:
        rows = await self._session.execute(
            select(WaitlistAddedRow.kind, WaitlistAddedRow.tmdb_id)
        )
        return {(row[0], row[1]) for row in rows}

    async def played(self) -> list[WallPlayed]:
        rows = await self._session.execute(
            select(
                PlayedRow.id,
                PlayedRow.work_id,
                PlayedRow.title,
                PlayedRow.year,
                PlayedRow.played_at,
                PlayedRow.season,
                PlayedRow.last_episode,
            )
        )
        return [
            WallPlayed(
                id=row[0],
                work_id=row[1],
                title=row[2],
                year=row[3],
                played_at=row[4],
                season=row[5],
                last_episode=row[6],
            )
            for row in rows
        ]

    async def plays(self, played_ids: Collection[UUID]) -> list[WallPlay]:
        if not played_ids:
            return []
        rows = (
            await self._session.execute(
                select(PlayedVersionRow, PlayedRow.season)
                .join(PlayedRow, PlayedRow.id == PlayedVersionRow.played_id)
                .where(PlayedVersionRow.played_id.in_(played_ids))
                .order_by(
                    PlayedVersionRow.played_at.desc(),
                    PlayedVersionRow.episode.desc(),
                    PlayedVersionRow.id,
                )
            )
        ).all()
        hashes = {play.info_hash for play, _ in rows if play.info_hash is not None}
        active = await self._active(hashes)
        return [
            WallPlay(
                season=season,
                episode=play.episode or None,
                at=play.played_at,
                version=None
                if play.info_hash is None
                else WallPlayVersion(
                    info_hash=play.info_hash.lower(),
                    name=play.title or "",
                    quality=play.quality or "",
                    downloaded=bool(play.downloaded),
                    replaced=(play.info_hash.lower(), bool(play.downloaded))
                    not in active,
                ),
            )
            for play, season in rows
        ]

    async def _active(self, info_hashes: Collection[str]) -> set[tuple[str, bool]]:
        """(hash, скачування), що ще на телевізорі: стрім не замінено, скачування не прибрано заміною."""
        if not info_hashes:
            return set()
        rows = await self._session.execute(
            select(func.lower(ViewRow.info_hash), ViewRow.downloaded)
            .where(
                func.lower(ViewRow.info_hash).in_([h.lower() for h in info_hashes]),
                or_(
                    and_(~ViewRow.downloaded, ViewRow.replaced_at.is_(None)),
                    and_(ViewRow.downloaded, ViewRow.retired_at.is_(None)),
                ),
            )
            .distinct()
        )
        return {(row[0], bool(row[1])) for row in rows}

    async def series(self, info_hashes: Collection[str]) -> list[WallSeries]:
        if not info_hashes:
            return []
        rows = await self._session.scalars(
            select(SeriesWatchRow).where(
                func.lower(SeriesWatchRow.info_hash).in_(info_hashes)
            )
        )
        return [
            WallSeries(
                info_hash=row.info_hash.lower(),
                season=row.season,
                have=row.have,
                total=row.total,
                new=len(row.fresh),
                stale=row.dead_at is not None,
                enabled=row.enabled,
                off_reason=row.off_reason,
                tracker=row.indexer,
                downloaded=row.downloaded,
                updatable=bool(row.torrent_url),
            )
            for row in rows
        ]

    async def with_new_episodes(self) -> set[str]:
        rows = await self._session.execute(
            select(func.lower(SeriesWatchRow.info_hash)).where(
                func.jsonb_array_length(SeriesWatchRow.fresh) > 0
            )
        )
        return {row[0] for row in rows}

    async def open(self, info_hashes: Collection[str]) -> None:
        if not info_hashes:
            return
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash).in_(info_hashes),
                ViewRow.opened_at.is_(None),
            )
            .values(opened_at=func.now())
        )

    async def kept(self) -> set[str]:
        rows = await self._session.execute(
            select(func.lower(ViewRow.info_hash)).where(ViewRow.files_kept)
        )
        return {row[0] for row in rows}

    async def releases(
        self, info_hashes: Collection[str], view_ids: Collection[UUID] = ()
    ) -> list[WallRelease]:
        if not info_hashes and not view_ids:
            return []
        rows = await self._session.execute(
            select(ViewRow, TelegramUserRow.name)
            .outerjoin(TelegramUserRow, TelegramUserRow.user_id == ViewRow.user_id)
            .where(
                or_(
                    func.lower(ViewRow.info_hash).in_(info_hashes),
                    ViewRow.id.in_(view_ids),
                )
            )
            .order_by(ViewRow.watched_at.desc(), ViewRow.id)
        )
        return [
            WallRelease(
                title=view.title,
                quality=view.quality,
                tracker=view.tracker,
                info_hash=view.info_hash.lower(),
                added_at=view.watched_at,
                downloaded=view.downloaded,
                who=name or "",
                channel=view.channel,
                original_title=view.original_title,
                release_size=view.release_size,
                seeders=view.seeders,
                leechers=view.leechers,
                advice=view.advice,
                check_verdict=view.check_verdict,
                file=None if view.file is None else facts_from_json(view.file),
                peak_mbps=view.peak_mbps,
                average_mbps=view.average_mbps,
                download_seconds=view.download_seconds,
                download_complete=view.download_complete,
                remux_result=view.remux_result,
                audio_languages=None
                if view.audio_languages is None
                else tuple(view.audio_languages),
                replaced=view.replaced_at is not None,
                progress=progress_of(view),
            )
            for view, name in rows
        ]
