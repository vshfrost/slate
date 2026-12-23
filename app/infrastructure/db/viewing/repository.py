"""Історія переглянутого й заміри швидкості на AsyncSession того ж unit of work."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.viewing import (
    JournalCard,
    JournalEntry,
    UnfinishedDownload,
    UnlinkedView,
    View,
)
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.file_facts import facts_from_json, facts_to_json
from domain.viewing.authorship import Addition
from domain.viewing.download_result import DownloadResult
from domain.viewing.speed_calibration import SpeedSample
from infrastructure.db.identity.tables import TelegramUserRow, UserRow
from infrastructure.db.viewing.tables import NotePromptRow, SpeedSampleRow, ViewRow
from infrastructure.db.works.tables import WorkRow


class SqlAlchemyViewingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_view(self, view: View) -> bool:
        added = await self._session.execute(
            insert(ViewRow)
            .values(
                id=view.id,
                user_id=view.user_id.value,
                title=view.title,
                quality=view.quality,
                tracker=view.tracker,
                info_hash=view.info_hash,
                watched_at=view.watched_at,
                downloaded=view.downloaded,
                size=view.size,
                note=view.note,
                series=view.series,
                original_title=view.original_title,
                release_size=view.release_size,
                seeders=view.seeders,
                leechers=view.leechers,
                advice=view.advice,
                check_verdict=view.check_verdict,
                file=None if view.file is None else facts_to_json(view.file),
                work_id=view.work_id,
                channel=None if view.channel is None else view.channel.value,
            )
            .on_conflict_do_nothing()
            .returning(ViewRow.id)
        )
        return added.first() is not None

    async def journal(self, *, limit: int, offset: int) -> list[JournalEntry]:
        rows = await self._session.execute(
            select(ViewRow, TelegramUserRow.name, UserRow.role)
            .outerjoin(UserRow, UserRow.id == ViewRow.user_id)
            .outerjoin(TelegramUserRow, TelegramUserRow.user_id == ViewRow.user_id)
            .order_by(ViewRow.watched_at.desc(), ViewRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [
            JournalEntry(
                id=view.id,
                title=view.title,
                quality=view.quality,
                downloaded=view.downloaded,
                watched_at=view.watched_at,
                who=name or "",
                role=role or "",
            )
            for view, name, role in rows
        ]

    async def journal_card(self, view_id: UUID) -> JournalCard | None:
        found = (
            await self._session.execute(
                select(ViewRow, TelegramUserRow.name, UserRow.role)
                .outerjoin(UserRow, UserRow.id == ViewRow.user_id)
                .outerjoin(TelegramUserRow, TelegramUserRow.user_id == ViewRow.user_id)
                .where(ViewRow.id == view_id)
            )
        ).first()
        if found is None:
            return None
        view, name, role = found
        return JournalCard(
            title=view.title,
            quality=view.quality,
            downloaded=view.downloaded,
            series=view.series,
            watched_at=view.watched_at,
            who=name or "",
            role=role or "",
            tracker=view.tracker,
            info_hash=view.info_hash,
            size=view.size,
            note=view.note,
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
            channel=None if view.channel is None else Channel(view.channel),
        )

    async def additions(self, *, until: datetime) -> list[Addition]:
        rows = await self._session.scalars(
            select(ViewRow).where(ViewRow.watched_at <= until)
        )
        return [
            Addition(
                user_id=UserId(row.user_id),
                title=row.title,
                series=row.series,
                added_at=row.watched_at,
                work_id=row.work_id,
            )
            for row in rows
        ]

    async def await_note(
        self, user_id: UserId, view_id: UUID, asked_at: datetime
    ) -> None:
        values = {"view_id": view_id, "asked_at": asked_at}
        await self._session.execute(
            insert(NotePromptRow)
            .values(user_id=user_id.value, **values)
            .on_conflict_do_update(index_elements=["user_id"], set_=values)
        )

    async def take_awaited_note(self, user_id: UserId) -> tuple[UUID, datetime] | None:
        rows = await self._session.execute(
            delete(NotePromptRow)
            .where(NotePromptRow.user_id == user_id.value)
            .returning(NotePromptRow.view_id, NotePromptRow.asked_at)
        )
        row = rows.first()
        return None if row is None else (row.view_id, row.asked_at)

    async def downloaded_sizes(self, info_hashes: Collection[str]) -> dict[str, int]:
        rows = await self._session.execute(
            select(ViewRow.info_hash, func.max(ViewRow.size).label("size"))
            .where(ViewRow.downloaded, ViewRow.info_hash.in_(info_hashes))
            .group_by(ViewRow.info_hash)
        )
        return {row.info_hash: row.size for row in rows}

    async def hashes_of_work(self, *, kind: str, tmdb_id: int) -> set[str]:
        rows = await self._session.execute(
            select(ViewRow.info_hash)
            .join(WorkRow, WorkRow.id == ViewRow.work_id)
            .where(WorkRow.kind == kind, WorkRow.tmdb_id == tmdb_id)
        )
        return {row.info_hash for row in rows}

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> bool:
        added = await self._session.execute(
            insert(SpeedSampleRow)
            .values(
                id=sample_id,
                tracker=sample.tracker,
                seeders=sample.seeders,
                leechers=sample.leechers,
                mbps=sample.mbps,
                measured_at=measured_at,
            )
            .on_conflict_do_nothing()
            .returning(SpeedSampleRow.id)
        )
        return added.first() is not None

    async def set_peak_speed(self, view_id: UUID, peak_mbps: float | None) -> None:
        await self._session.execute(
            update(ViewRow).where(ViewRow.id == view_id).values(peak_mbps=peak_mbps)
        )

    async def without_work(self) -> list[UnlinkedView]:
        rows = await self._session.execute(
            select(ViewRow.id, ViewRow.title, ViewRow.series).where(
                ViewRow.work_id.is_(None)
            )
        )
        return [
            UnlinkedView(id=id_, title=title, series=series)
            for id_, title, series in rows
        ]

    async def set_work(self, view_id: UUID, work_id: UUID) -> None:
        await self._session.execute(
            update(ViewRow).where(ViewRow.id == view_id).values(work_id=work_id)
        )

    async def unfinished_downloads(self, info_hash: str) -> list[UnfinishedDownload]:
        rows = await self._session.execute(
            select(ViewRow.id, ViewRow.watched_at, ViewRow.size).where(
                ViewRow.info_hash == info_hash,
                ViewRow.downloaded,
                ViewRow.download_complete.is_(None),
            )
        )
        return [
            UnfinishedDownload(view_id=id_, started_at=started, size=size)
            for id_, started, size in rows
        ]

    async def finish_download(self, view_id: UUID, result: DownloadResult) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(ViewRow.id == view_id)
            .values(
                download_complete=result.complete,
                download_seconds=result.seconds,
                average_mbps=result.average_mbps,
                peak_mbps=result.peak_mbps,
            )
        )

    async def set_files_kept(self, info_hash: str, kept: bool) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(func.lower(ViewRow.info_hash) == info_hash.lower())
            .values(files_kept=kept)
        )

    async def set_remux_result(self, info_hash: str, result: str) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(ViewRow.info_hash == info_hash, ViewRow.downloaded)
            .values(remux_result=result)
        )
