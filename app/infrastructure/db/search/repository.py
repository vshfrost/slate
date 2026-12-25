"""Сховище результатів пошуку на AsyncSession того ж unit of work."""

from dataclasses import asdict
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.media import TitleMatch
from application.ports.searches import SEARCH_TTL, SearchRecord, SearchRow
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.settings.values import DEFAULT_LANGUAGES, DEFAULT_MIN_QUALITY
from infrastructure.db.search.tables import SearchResultRow


class SqlAlchemySearchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, record: SearchRecord) -> None:
        await self._session.execute(
            delete(SearchResultRow).where(
                SearchResultRow.created_at <= record.created_at - SEARCH_TTL
            )
        )
        await self._session.merge(
            SearchResultRow(
                id=record.id,
                created_at=record.created_at,
                query=record.query,
                message_id=record.message_id,
                user_id=None if record.user_id is None else record.user_id.value,
                data={
                    "rows": [asdict(row) for row in record.rows],
                    "rated": record.rated,
                    "trailers": record.trailers,
                    "dropped": record.dropped,
                    "notes": list(record.notes),
                    "title": record.title,
                    "year": record.year,
                    "original": record.original,
                    "channel": None if record.channel is None else record.channel.value,
                    "match": None if record.match is None else asdict(record.match),
                    "pending": record.pending,
                    "failure": record.failure,
                    "languages": list(record.languages),
                    "foreign": record.foreign,
                    "below": record.below,
                    "min_quality": record.min_quality,
                    "screeners": record.screeners,
                    "space_left": record.space_left,
                    "space_counted": record.space_counted,
                    "shown": record.shown,
                    "addressed": record.addressed,
                    "wait_id": None if record.wait_id is None else record.wait_id.hex,
                },
            )
        )
        await self._session.flush()

    async def get(
        self, search_id: UUID, *, for_update: bool = False
    ) -> SearchRecord | None:
        row = await self._session.get(
            SearchResultRow, search_id, with_for_update=for_update or None
        )
        if row is None:
            return None
        return SearchRecord(
            id=row.id,
            query=row.query,
            created_at=row.created_at,
            message_id=row.message_id,
            user_id=None if row.user_id is None else UserId(row.user_id),
            rows=tuple(SearchRow.restore(item) for item in row.data["rows"]),
            rated=row.data["rated"],
            trailers=row.data["trailers"],
            dropped=row.data.get("dropped", 0),
            notes=tuple(row.data["notes"]),
            title=row.data.get("title", ""),
            year=row.data.get("year"),
            original=row.data.get("original", ""),
            channel=Channel.parse(row.data.get("channel")),
            match=TitleMatch(**match) if (match := row.data.get("match")) else None,
            pending=row.data.get("pending", False),
            failure=row.data.get("failure", ""),
            languages=tuple(row.data.get("languages", DEFAULT_LANGUAGES)),
            foreign=row.data.get("foreign", 0),
            below=row.data.get("below", 0),
            min_quality=row.data.get("min_quality", DEFAULT_MIN_QUALITY),
            screeners=row.data.get("screeners", False),
            space_left=row.data.get("space_left"),
            space_counted=row.data.get("space_counted", False),
            shown=row.data.get("shown", ""),
            addressed=row.data.get("addressed", False),
            wait_id=None
            if (wait_id := row.data.get("wait_id")) is None
            else UUID(hex=wait_id),
        )
