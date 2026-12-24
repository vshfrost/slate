"""Читання стіни борди на AsyncSession того ж unit of work: лише потрібні колонки, без копій постерів."""

from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.wall import WallAddition, WallPlayed, WallRelease, WallWork
from domain.releases.file_facts import facts_from_json
from infrastructure.db.identity.tables import TelegramUserRow
from infrastructure.db.played.tables import PlayedRow
from infrastructure.db.viewing.tables import ViewRow
from infrastructure.db.waitlist.tables import WaitlistAddedRow
from infrastructure.db.works.tables import WorkRow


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
                WorkRow.kind,
                WorkRow.tmdb_id,
            )
        )
        return [
            WallWork(
                id=row[0],
                title=row[1],
                other_title=row[2],
                year=row[3],
                has_poster=bool(row[4]),
                kind=row[5],
                tmdb_id=row[6],
            )
            for row in rows
        ]

    async def additions(self) -> list[WallAddition]:
        rows = await self._session.execute(
            select(
                ViewRow.work_id, ViewRow.title, ViewRow.info_hash, ViewRow.watched_at
            )
        )
        return [
            WallAddition(
                work_id=row[0], title=row[1], info_hash=row[2], added_at=row[3]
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
                PlayedRow.work_id, PlayedRow.title, PlayedRow.year, PlayedRow.played_at
            )
        )
        return [
            WallPlayed(work_id=row[0], title=row[1], year=row[2], played_at=row[3])
            for row in rows
        ]

    async def kept(self) -> set[str]:
        rows = await self._session.execute(
            select(func.lower(ViewRow.info_hash)).where(ViewRow.files_kept)
        )
        return {row[0] for row in rows}

    async def releases(self, info_hashes: Collection[str]) -> list[WallRelease]:
        if not info_hashes:
            return []
        rows = await self._session.execute(
            select(ViewRow, TelegramUserRow.name)
            .outerjoin(TelegramUserRow, TelegramUserRow.user_id == ViewRow.user_id)
            .where(func.lower(ViewRow.info_hash).in_(info_hashes))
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
            )
            for view, name in rows
        ]
