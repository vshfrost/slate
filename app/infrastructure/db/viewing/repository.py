"""Історія переглянутого й заміри швидкості на AsyncSession того ж unit of work."""

from collections.abc import Collection, Sequence
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.viewing import (
    ActiveRelease,
    JournalCard,
    JournalEntry,
    PlayedVersion,
    SeasonProgress,
    UnfinishedDownload,
    UnhashedView,
    UnlinkedView,
    Version,
    View,
)
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.file_facts import FileFacts, facts_from_json, facts_to_json
from domain.releases.seasons import title_episodes
from domain.viewing.authorship import Addition, names_season
from domain.viewing.download_result import DownloadResult
from domain.viewing.speed_calibration import SpeedSample
from infrastructure.db.identity.tables import TelegramUserRow, UserRow
from infrastructure.db.viewing.progress import progress_of, progress_values
from infrastructure.db.viewing.tables import SpeedSampleRow, ViewRow
from infrastructure.db.works.tables import WorkRow

# Записи, перенесені зі старого агента, hash не мають: на телевізорі їх нема, версією вони не бувають.
_HASHED = ViewRow.info_hash != ""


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
                audio_languages=_codes(view.audio_languages),
                work_id=view.work_id,
                channel=None if view.channel is None else view.channel.value,
                season=view.season,
                **progress_values(view.progress),
            )
            .on_conflict_do_nothing()
            .returning(ViewRow.id)
        )
        return added.first() is not None

    async def complete_view(self, view: View) -> None:
        known = (
            (ViewRow.original_title, view.original_title),
            (ViewRow.release_size, view.release_size),
            (ViewRow.seeders, view.seeders),
            (ViewRow.audio_languages, _codes(view.audio_languages)),
        )
        await self._session.execute(
            update(ViewRow)
            .where(ViewRow.id == view.id)
            .values(
                {
                    column: func.coalesce(column, literal(value, column.type))
                    for column, value in known
                }
            )
        )

    async def unhashed_streams(self) -> list[UnhashedView]:
        rows = await self._session.scalars(
            select(ViewRow)
            .where(ViewRow.info_hash == "", ViewRow.downloaded.is_(False))
            .order_by(ViewRow.watched_at.desc(), ViewRow.id)
        )
        return [
            UnhashedView(
                id=view.id,
                title=view.title,
                original_title=view.original_title,
                release_size=view.release_size,
                series=view.series,
                work_id=view.work_id,
            )
            for view in rows
        ]

    async def bind_stream(
        self, view_id: UUID, info_hash: str, *, series: bool, season: int | None
    ) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(ViewRow.id == view_id)
            .values(info_hash=info_hash, series=series, season=season)
        )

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
            channel=Channel.parse(view.channel),
            replaced=view.replaced_at is not None,
            cleanup_pending=view.cleanup_pending,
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

    async def set_files_kept(self, info_hash: str, kept: bool, path: str = "") -> None:
        await self._session.execute(
            update(ViewRow)
            .where(func.lower(ViewRow.info_hash) == info_hash.lower())
            .values(files_kept=kept, kept_path=path if kept else "")
        )

    async def version_of(self, info_hash: str) -> Version | None:
        row = await self._session.scalar(
            select(ViewRow)
            .where(func.lower(ViewRow.info_hash) == info_hash.lower())
            .order_by(ViewRow.watched_at.desc(), ViewRow.id)
            .limit(1)
        )
        return None if row is None else _version(row)

    async def versions_of_work(self, work_id: UUID) -> list[Version]:
        return await self._versions(ViewRow.work_id == work_id)

    async def _versions(self, scope: ColumnElement[bool]) -> list[Version]:
        """Активні стріми й скачування: найновіший запис кожної роздачі."""
        rows = await self._session.scalars(
            select(ViewRow)
            .where(
                scope,
                _HASHED,
                or_(ViewRow.downloaded, ViewRow.replaced_at.is_(None)),
            )
            .order_by(ViewRow.watched_at.desc(), ViewRow.id)
        )
        found: dict[tuple[str, bool], Version] = {}
        for row in rows:
            found.setdefault((row.info_hash.lower(), row.downloaded), _version(row))
        return list(found.values())

    async def lock_scope(self, keys: Sequence[str]) -> None:
        # У сталому порядку: дві заміни з кількома теками не чекатимуть одна одну по колу.
        for key in sorted(set(keys)):
            await self._session.execute(
                select(func.pg_advisory_xact_lock(func.hashtext(key)))
            )

    async def active_stream_hashes(
        self, *, work_id: UUID, season: int | None
    ) -> set[str]:
        rows = await self._session.scalars(
            select(func.lower(ViewRow.info_hash)).where(
                ViewRow.work_id == work_id,
                _HASHED,
                ~ViewRow.downloaded,
                ViewRow.replaced_at.is_(None),
                ViewRow.season.is_(None)
                if season is None
                else ViewRow.season == season,
            )
        )
        return set(rows)

    async def replace_streams(
        self, info_hashes: Collection[str], *, at: datetime, hold: bool = False
    ) -> None:
        if not info_hashes:
            return
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash).in_([h.lower() for h in info_hashes]),
                ~ViewRow.downloaded,
                ViewRow.replaced_at.is_(None),
            )
            .values(replaced_at=at, cleanup_pending=not hold)
        )

    async def mark_cleanup(self, info_hashes: Collection[str]) -> None:
        if not info_hashes:
            return
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash).in_([h.lower() for h in info_hashes]),
                ~ViewRow.downloaded,
                ViewRow.replaced_at.is_not(None),
            )
            .values(cleanup_pending=True)
        )

    async def restore_streams(self, info_hashes: Collection[str]) -> None:
        if not info_hashes:
            return
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash).in_([h.lower() for h in info_hashes]),
                ~ViewRow.downloaded,
                ViewRow.replaced_at.is_not(None),
            )
            .values(replaced_at=None, cleanup_pending=False)
        )

    async def switch_release(
        self,
        old_hash: str,
        new_hash: str,
        *,
        file: FileFacts | None,
        check_verdict: str | None,
        downloaded: bool = False,
    ) -> None:
        # Скачаний сезон лишає дані файлу: торент оновився, а файли ті самі.
        values: dict[str, object] = {"info_hash": new_hash}
        if not downloaded:
            values["file"] = None if file is None else facts_to_json(file)
            values["check_verdict"] = check_verdict
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash) == old_hash.lower(),
                ViewRow.downloaded == downloaded,
                ViewRow.replaced_at.is_(None),
                ViewRow.retired_at.is_(None),
            )
            .values(**values)
        )

    async def set_progress(self, info_hash: str, progress: SeasonProgress) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash) == info_hash.lower(),
                ViewRow.replaced_at.is_(None),
                ViewRow.retired_at.is_(None),
            )
            .values(**progress_values(progress))
        )

    async def active_release(self, info_hash: str) -> ActiveRelease | None:
        row = await self._session.scalar(
            select(ViewRow)
            .where(
                func.lower(ViewRow.info_hash) == info_hash.lower(),
                ViewRow.replaced_at.is_(None),
                ViewRow.retired_at.is_(None),
            )
            .order_by(ViewRow.watched_at.desc(), ViewRow.id)
        )
        if row is None:
            return None
        return ActiveRelease(
            view_id=row.id,
            title=row.title,
            release_title=row.original_title or row.title,
            tracker=row.tracker,
            downloaded=row.downloaded,
            work_id=row.work_id,
            progress=progress_of(row),
        )

    async def retire_download(self, info_hash: str, *, at: datetime) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(
                func.lower(ViewRow.info_hash) == info_hash.lower(),
                ViewRow.downloaded,
                ViewRow.retired_at.is_(None),
            )
            .values(retired_at=at)
        )

    async def version_at(
        self, *, work_id: UUID, season: int | None, at: datetime
    ) -> PlayedVersion | None:
        rows = await self._session.scalars(
            select(ViewRow).where(
                ViewRow.work_id == work_id, _HASHED, ViewRow.watched_at <= at
            )
        )
        # Найпізніший початок кожної роздачі, що вже діяла й ще не була замінена.
        active: dict[tuple[str, bool], tuple[datetime, ViewRow]] = {}
        for row in rows:
            start = _active_from(row)
            end = row.retired_at if row.downloaded else row.replaced_at
            if (
                start is None
                or start > at
                or (end is not None and end <= at)
                or not _of_season(row, season)
            ):
                continue
            key = (row.info_hash.lower(), row.downloaded)
            if key not in active or start > active[key][0]:
                active[key] = (start, row)
        if not active:
            return None
        latest = max(start for start, _ in active.values())
        newest = [row for start, row in active.values() if start == latest]
        if len(newest) != 1:
            return None  # дві версії з однаковим початком: не вгадуємо
        row = newest[0]
        return PlayedVersion(
            info_hash=row.info_hash.lower(),
            title=row.title,
            quality=row.quality,
            downloaded=row.downloaded,
        )

    async def pending_cleanup(self) -> list[str]:
        other = ViewRow.__table__.alias("other")
        rows = await self._session.scalars(
            select(func.lower(ViewRow.info_hash))
            .where(
                ViewRow.cleanup_pending,
                ~select(other.c.id)
                .where(
                    and_(
                        func.lower(other.c.info_hash) == func.lower(ViewRow.info_hash),
                        ~other.c.downloaded,
                        other.c.replaced_at.is_(None),
                    )
                )
                .exists(),
            )
            .distinct()
        )
        return sorted(rows)

    async def finish_cleanup(self, info_hash: str) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(func.lower(ViewRow.info_hash) == info_hash.lower())
            .values(cleanup_pending=False)
        )

    async def set_remux_result(self, info_hash: str, result: str) -> None:
        await self._session.execute(
            update(ViewRow)
            .where(ViewRow.info_hash == info_hash, ViewRow.downloaded)
            .values(remux_result=result)
        )


def _codes(languages: tuple[str, ...] | None) -> list[str] | None:
    return None if languages is None else list(languages)


def _active_from(row: ViewRow) -> datetime | None:
    """Коли роздача стала версією на телевізорі: стрім — від додавання, скачування — від кінця скачування."""
    if not row.downloaded:
        return row.watched_at
    if row.download_complete is False:
        return None  # скачування прибрали до кінця: версією не була
    return row.watched_at + timedelta(seconds=row.download_seconds or 0)


def _of_season(row: ViewRow, season: int | None) -> bool:
    """Фільм — роздача фільму; сезон — роздача серіалу цього сезону (чи без названого сезону)."""
    if season is None:
        return not row.series
    if not row.series:
        return False
    if row.season is not None:
        return row.season == season
    return names_season(row.title, season)


def _version(row: ViewRow) -> Version:
    return Version(
        info_hash=row.info_hash.lower(),
        title=row.title,
        downloaded=row.downloaded,
        series=row.series,
        work_id=row.work_id,
        files_kept=row.files_kept,
        kept_path=row.kept_path,
        release_title=row.original_title or "",
        file=None if row.file is None else facts_from_json(row.file),
        episodes=_episodes(row),
    )


def _episodes(row: ViewRow) -> int | None:
    """Скільки серій сезону в версії: з розбору файлів, інакше з назви роздачі; `None` — фільм чи невідомо."""
    if row.series_have is not None:
        return row.series_have
    found = title_episodes(row.original_title or row.title) if row.series else None
    return None if found is None else found[0]
